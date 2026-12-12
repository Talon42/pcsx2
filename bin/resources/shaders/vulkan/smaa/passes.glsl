// Vulkan SMAA 1x pass entry points; appended to the SMAA reference source.

layout(location = 0) in vec2 v_texcoord;
layout(location = 0) out vec4 o_color;
layout(set = 0, binding = 0) uniform sampler2D s_input;
layout(set = 0, binding = 1) uniform sampler2D s_aux;
layout(set = 0, binding = 2) uniform sampler2D s_search;

void main()
{
#if SMAA_PASS == 0
	vec4 offsets[3];
	SMAAEdgeDetectionVS(v_texcoord, offsets);
	o_color = vec4(SMAALumaEdgeDetectionPS(v_texcoord, offsets, s_input), 0.0, 0.0);
#elif SMAA_PASS == 1
	vec4 offsets[3];
	vec2 pixel_coord;
	SMAABlendingWeightCalculationVS(v_texcoord, pixel_coord, offsets);
	o_color = SMAABlendingWeightCalculationPS(v_texcoord, pixel_coord, offsets, s_input, s_aux, s_search, vec4(0.0));
#elif SMAA_PASS == 2
	vec4 offset;
	SMAANeighborhoodBlendingVS(v_texcoord, offset);
	// The GS post-processing targets are UNORM, so this blend is in display gamma space.
	o_color = SMAANeighborhoodBlendingPS(v_texcoord, offset, s_input, s_aux);
#endif
}
