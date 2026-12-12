"""Check native-resolution PNGs captured from generate_effects_dump.py."""

import argparse
from pathlib import Path

from PIL import Image, ImageChops


def check(directory, software=False, narrow_depth=False, layered=False, final_clear=False, presets=False):
    def load(name):
        with Image.open(directory / (name + ".png")) as image:
            if image.size != (640, 480):
                raise ValueError(f"{name}: expected 640x480 native output, got {image.size}")
            return image.convert("RGB")

    def require(condition, message):
        if not condition:
            raise ValueError(message)

    baseline, aa, ao, both, no_z = map(load, ("off", "smaa", "ssao", "both", "no-depth"))
    # The recessed surface has the same albedo as the background. The two
    # triangles are strictly coplanar and have no depth discontinuities.
    left = (12, 24, 310, 372)
    right = (320, 48, 592, 432)
    flat = (48, 416, 580, 464)
    require(baseline.crop(right).convert("L").getextrema() == (153, 153),
            "wrong fixture, unexpected color correction or non-uniform background")
    require(baseline.crop(left).convert("L").getextrema() == (16, 248),
            "missing contrast triangles or unexpected output range")
    require(ImageChops.difference(no_z, baseline).getbbox() is None,
            "SSAO changed the image without a depth target")
    for name, image in (("smaa", aa), ("ssao", ao), ("both", both)):
        delta = ImageChops.difference(baseline, image)
        require(delta.crop(flat).getbbox() is None, f"{name}: changed an unrelated flat region")
        edge_count = sum(delta.crop(left).convert("L").histogram()[2:])
        shade_count = sum(ImageChops.subtract(baseline, image).crop(right).convert("L").histogram()[1:])
        print(f"{name}: {edge_count} changed edge pixels, {shade_count} darkened depth-region pixels")
        if name != "ssao":
            require(30 <= edge_count <= 12000, f"{name}: missing or excessive AA changes")
            midtones = image.crop(left).convert("L").histogram()
            require(sum(midtones[18:152] + midtones[155:247]) > 30,
                    f"{name}: expected blended edge colors")
        else:
            require(edge_count == 0, "SSAO shaded a flat color edge instead of using depth")
        if name != "smaa":
            require(shade_count >= 30, f"{name}: missing depth-based contact shading")
            require(ImageChops.subtract(image, baseline).crop(right).getbbox() is None,
                    f"{name}: SSAO brightened the surface")
        else:
            require(delta.crop(right).getbbox() is None, "SMAA changed a uniform region")
    if narrow_depth:
        narrow_off, narrow_on = load("narrow-off"), load("narrow-on")
        require(ImageChops.difference(narrow_off, baseline).getbbox() is None,
                "narrow depth scene changed the baseline color")
        delta = ImageChops.difference(narrow_off, narrow_on)
        require(delta.crop(left).getbbox() is None and delta.crop(flat).getbbox() is None,
                "narrow depth shaded coplanar color edges or the flat control")
        shade_count = sum(ImageChops.subtract(narrow_off, narrow_on).crop(right).convert("L").histogram()[1:])
        require(shade_count >= 30, "missing shallow contact shading on narrow depth range")
        require(ImageChops.subtract(narrow_on, narrow_off).getbbox() is None,
                "narrow depth AO brightened the surface")
        print(f"Narrow depth: {shade_count} darkened depth-region pixels")
    if layered:
        layered_off, layered_on = load("layered-off"), load("layered-on")
        require(ImageChops.difference(layered_off, baseline).getbbox() is None,
                "empty display layer changed the baseline color")
        require(ImageChops.difference(layered_on, ao).getbbox() is None,
                "dual display circuits lost or changed the paired circuit's shading")
        print("Dual display circuits: paired scene receives identical shading")
    if final_clear:
        blend_off, blend_on = load("blend-clear-off"), load("blend-clear-on")
        opaque_off, opaque_on = load("opaque-clear-off"), load("opaque-clear-on")
        delta = ImageChops.difference(blend_off, blend_on)
        require(blend_off.crop(left).convert("L").getextrema()[0] < blend_off.crop(left).convert("L").getextrema()[1],
                "the translucent clear destroyed the color scene")
        require(delta.crop(left).getbbox() is None and delta.crop(flat).getbbox() is None,
                "saved depth shaded an unrelated flat area")
        count = sum(ImageChops.subtract(blend_off, blend_on).crop(right).convert("L").histogram()[1:])
        require(count >= 30, "no retained shading after the blended depth clear")
        require(opaque_off.getextrema() == ((10, 10), (10, 10), (10, 10)),
                "opaque clear did not replace the scene")
        require(ImageChops.difference(opaque_off, opaque_on).getbbox() is None,
                "opaque clear retained unrelated depth")
        hud_off, hud_on = load("hud-clear-off"), load("hud-clear-on")
        hud = (340, 144, 558, 196)
        require(hud_off.crop(hud).getextrema() == ((232, 232), (232, 232), (232, 232)),
                "HUD fixture did not draw its white panel")
        require(ImageChops.difference(hud_off, hud_on).crop(hud).getbbox() is None,
                "late HUD inherited the scene's depth shading")
        require(ImageChops.difference(hud_on, blend_on).crop((320, 210, 590, 370)).getbbox() is None,
                "HUD masking changed the scene outside the overlay")
        print(f"Late depth clear: {count} shaded pixels after blend, none after opaque replacement")
    if presets:
        names = ("low", "medium", "high", "ultra")
        levels = [load(f"smaa-{name}") for name in names]
        require(all(ImageChops.difference(a, b).getbbox() is not None for i, a in enumerate(levels) for b in levels[:i]),
                "SMAA presets did not produce distinct results")
        require(ImageChops.difference(levels[2], load("smaa-detail-default")).getbbox() is None,
                "an older config without a preset did not use SMAA High")
        detail_off = load("smaa-detail-off")
        faint_edge = (12, 350, 310, 412)
        require(ImageChops.difference(detail_off, levels[2]).crop(faint_edge).getbbox() is None and
                ImageChops.difference(detail_off, levels[3]).crop(faint_edge).getbbox() is not None,
                "Ultra did not detect the fixture's low-contrast boundary")
        occlusion = [load(f"ssao-{name}") for name in names[:3]]
        require(ImageChops.difference(occlusion[1], ao).getbbox() is None,
                "an older config without a preset did not use AO Medium")
        shade = [sum(i * n for i, n in enumerate(ImageChops.subtract(baseline, frame).convert("L").histogram()))
                 for frame in occlusion]
        require(0 < shade[0] < shade[1] < shade[2], "AO strength did not increase with its quality preset")
        print(f"Presets: four distinct SMAA images; AO darkening totals {shade}")
    if software:
        sw_off, sw_on = load("sw-off"), load("sw-both")
        require(sw_off.crop(left).convert("L").getextrema() == (16, 248),
                "software renderer did not draw the fixture")
        require(ImageChops.difference(sw_off, sw_on).getbbox() is None,
                "Vulkan effects changed the software renderer")
        print("Software fallback: no differences with both effects enabled")
    print("PASS: native Vulkan effect captures")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--software", action="store_true", help="Also check sw-off.png and sw-both.png")
    parser.add_argument("--narrow-depth", action="store_true", help="Check the shallow depth-range regression")
    parser.add_argument("--layered", action="store_true", help="Check the dual display-circuit regression")
    parser.add_argument("--final-clear", action="store_true", help="Check retained depth and opaque replacement")
    parser.add_argument("--presets", action="store_true", help="Check post-processing presets and legacy defaults")
    args = parser.parse_args()
    check(args.directory, args.software, args.narrow_depth, args.layered, args.final_clear, args.presets)
