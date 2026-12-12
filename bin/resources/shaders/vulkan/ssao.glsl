// SPDX-License-Identifier: GPL-3.0-or-later

layout(set = 0, binding = 0) uniform sampler2D s_color;
layout(set = 0, binding = 1) uniform sampler2D s_depth;
layout(set = 0, binding = 2) uniform sampler2D s_scene_color;
layout(location = 0) out vec4 o_color;

layout(push_constant) uniform Constants
{
	ivec4 valid_rect;
	vec4 params; // upscale X, upscale Y, GS depth scale, quality index
	vec4 controls; // fade-in weight, overlay comparison enabled, reserved, reserved
};

const ivec2 directions[] = ivec2[](
	ivec2(1, 0), ivec2(1, 1), ivec2(0, 1), ivec2(-1, 1),
	ivec2(-1, 0), ivec2(-1, -1), ivec2(0, -1), ivec2(1, -1));

bool IsValid(ivec2 pixel, ivec2 lo, ivec2 hi)
{
	return all(greaterThanEqual(pixel, lo)) && all(lessThan(pixel, hi));
}

float ReadDepth(ivec2 pixel)
{
	return texelFetch(s_depth, pixel, 0).r * params.z;
}

float LocalSlope(float center, float negative, float positive, float slope_limit)
{
	float a = negative > 0.0 ? center - negative : 1.0;
	float b = positive > 0.0 ? positive - center : 1.0;
	float slope = abs(a) < abs(b) ? a : b;
	// A large change on both sides is an edge, not a reliable surface direction.
	return abs(slope) <= slope_limit ? slope : 0.0;
}

void main()
{
	ivec2 pixel = ivec2(gl_FragCoord.xy);
	o_color = texelFetch(s_color, pixel, 0);
	ivec2 lo = max(valid_rect.xy, ivec2(0));
	ivec2 hi = min(valid_rect.zw, textureSize(s_depth, 0));
	if (!IsValid(pixel, lo, hi))
		return;

	if (controls.y > 0.0)
	{
		if (any(greaterThanEqual(pixel, textureSize(s_scene_color, 0))))
			return;
		const vec3 original = texelFetch(s_scene_color, pixel, 0).rgb;
		if (any(greaterThan(abs(o_color.rgb - original), vec3(0.5 / 255.0))))
			return;
	}

	// GS depth is reversed (larger Z is closer) and has no known projection.
	// Restrict the effect to nearby depth values and ignore zero (the usual far clear).
	float z = ReadDepth(pixel);
	if (z <= 0.0)
		return;

	ivec2 step_size = max(ivec2(round(params.xy)), ivec2(1));
	ivec2 dx = ivec2(step_size.x, 0);
	ivec2 dy = ivec2(0, step_size.y);
	// Distinguish small reversed-Z differences from quantization noise. Use
	// a separate depth band for silhouette rejection so the smaller bias
	// does not also discard valid occluders at moderate separation.
	float bias = max(z * 0.00025, 2.0 * params.z * exp2(-32.0));
	// Compensate for the local plane so an uninterrupted sloped surface does not self-shadow.
	vec2 slope = vec2(
		LocalSlope(z, ReadDepth(clamp(pixel - dx, lo, hi - 1)), ReadDepth(clamp(pixel + dx, lo, hi - 1)), 0.018 * z),
		LocalSlope(z, ReadDepth(clamp(pixel - dy, lo, hi - 1)), ReadDepth(clamp(pixel + dy, lo, hi - 1)), 0.018 * z));

	const ivec2 preset_radii[] = ivec2[](ivec2(1, 4), ivec2(2, 7), ivec2(3, 10));
	const float preset_strength[] = float[](0.27, 0.48, 0.66);
	int quality = clamp(int(params.w), 0, 2);
	float occlusion = 0.0;
	for (int ring = 0; ring < 2; ring++)
	{
		int radius = preset_radii[quality][ring];
		float weight = ring == 0 ? 0.65 / 8.0 : 0.35 / 8.0;
		for (int i = 0; i < 8; i++)
		{
			ivec2 offset = directions[i] * radius;
			ivec2 sample_pixel = pixel + offset * step_size;
			if (!IsValid(sample_pixel, lo, hi))
				continue;
			float sample_z = ReadDepth(sample_pixel);
			if (sample_z <= 0.0)
				continue;
			float delta = sample_z - z;
			float deviation = delta - dot(slope, vec2(offset));
			float nearby = 1.0 - smoothstep(0.018 * z, 0.15 * z, abs(delta));
			occlusion += weight * smoothstep(bias, 8.0 * bias, deviation) * nearby;
		}
	}
	o_color.rgb *= 1.0 - preset_strength[quality] * occlusion * controls.x;
}
