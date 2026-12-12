"""Build a tiny, original GS replay for Vulkan post-processing checks; no game or BIOS."""

import argparse
from pathlib import Path
from struct import pack, pack_into


def display_registers(layered=False):
    # GSPrivRegSet: progressive 640x480, one PSMCT32 output at block 0.
    regs = bytearray(8192)
    pack_into("<Q", regs, 0x00, 0xFF62)  # PMODE: circuit 2 only
    pack_into("<Q", regs, 0x10, 32 << 3 | 2 << 21)  # SMODE1: 480p
    pack_into("<Q", regs, 0x90, 10 << 9)  # DISPFB2: stride 10 * 64
    pack_into("<Q", regs, 0xA0, 232 | 35 << 12 | 1 << 23 | 1279 << 32 | 479 << 44)
    if layered:
        # Blend circuit 1 over circuit 2 with fixed alpha 0. The first
        # circuit has its own GS address and no paired depth. Circuit 2
        # should still be shaded with its own depth before compositing.
        pack_into("<Q", regs, 0x00, 0x0063)
        pack_into("<Q", regs, 0x70, 320 | 10 << 9)
        pack_into("<Q", regs, 0x80, 232 | 35 << 12 | 1 << 23 | 1279 << 32 | 479 << 44)
    return regs


def scene(depth, narrow_depth=False, final_clear=None, quality_detail=False):
    # One GIF PACKED A+D list. Use distinct framebuffer and depth pages.
    writes = [(0x1A, 1), (0x46, 1), (0x4C, 10 << 16), (0x4E, 160 | (not depth) << 32),
              (0x40, 639 << 16 | 479 << 48), (0x47, 3 << 16)]

    def triangle(color, *vertices):
        writes.append((0x01, 0x3F80000080000000 | color))
        for x, y, z in vertices:
            writes.append((0x05, x << 4 | y << 20 | z << 32))

    def quad(color, x0, y0, x1, y1, left, right):
        a, b = (x0, y0, left), (x1, y0, right)
        c, d = (x1, y1, right), (x0, y1, left)
        triangle(color, a, b, c)
        triangle(color, a, c, d)

    writes.append((0x00, 3))  # triangle list
    base = 0x40000000
    quad(0x999999, 0, 0, 640, 480, base, base)
    if depth:
        writes.append((0x47, 5 << 16))  # GEQUAL: larger GS Z is closer

    # High contrast, shallow diagonals on a flat surface (AA only).
    triangle(0xF8F8F8, (30, 52, base), (293, 146, base), (76, 347, base))
    triangle(0x101010, (75, 126, base), (250, 156, base), (96, 277, base))
    if quality_detail:
        # Low contrast boundary distinguishable by the Ultra edge threshold.
        triangle(0xABABAB, (35, 351, base), (292, 402, base), (96, 410, base))
        # Visible to Medium but below the Low edge threshold.
        triangle(0xB8B8B8, (35, 419, base), (285, 444, base), (118, 475, base))
    # A recessed channel, deliberately invisible in RGB. Only a real depth
    # consumer can produce shading here. Map the curved walls via reciprocal Z.
    def wall(x):
        # Keep the narrow fixture below the old bias (0.15% of center Z).
        amplitude = 0x00280000 if narrow_depth else 0x10000000
        return base + round(amplitude * ((1 / (1 + (x / 65))) - 0.5))

    for x in range(65):
        quad(0x999999, 360 + x, 96, 361 + x, 384, wall(x), wall(x + 1))
        quad(0x999999, 539 - x, 96, 540 - x, 384, wall(x + 1), wall(x))

    if final_clear:
        # A constant fullscreen draw resets Z at the end of the scene. One
        # variant keeps the scene color; the opaque control replaces it.
        writes.append((0x47, 3 << 16))  # ZTST_ALWAYS
        if final_clear in ("blend", "hud"):
            writes.extend(((0x42, 0x80000000A1), (0x00, 3 | 1 << 6)))
        quad(0x0A0A0A, 0, 0, 640, 480, 0, 0)
        if final_clear == "hud":
            # Draw opaque white UI after resetting Z. It crosses the depth
            # recess and must not inherit the scene's contact shading.
            writes.extend(((0x4E, 160 | 1 << 32), (0x00, 3)))
            quad(0xE8E8E8, 340, 144, 558, 196, 0, 0)

    tag = pack("<QQ", len(writes) | 1 << 15 | 1 << 60, 0xE)
    gif = tag + b"".join(pack("<QQ", value, reg) for reg, value in writes)
    return pack("<BBI", 0, 2, len(gif)) + gif


def generate(path, depth, narrow_depth=False, layered=False, final_clear=None, quality_detail=False, transition=False,
             hold_overlay=False):
    # GSLzma.cpp accepts the legacy CRC/size header. GSState::Defrost v8
    # reads 4 MiB VRAM plus fixed register state and tolerates trailing padding.
    state_size = 4 * 1024 * 1024 + 4096
    regs = display_registers(layered)
    draw = scene(depth, narrow_depth, final_clear, quality_detail)
    frames = [draw] * 6
    if transition:
        invalid = scene(False)
        frames = [draw] * 4 + [invalid, draw, invalid] + [draw] * 4
    if hold_overlay:
        overlay = scene(depth, final_clear="hud")
        frames = [overlay] * 4 + [b""] * 5 + [overlay] * 3
    with path.open("xb") as out:
        out.write(pack("<III", 0, state_size, 8))
        out.write(bytes(state_size - 4))
        out.write(regs)
        for frame, commands in enumerate(frames):
            out.write(commands)
            out.write(b"\x03")
            out.write(regs)
            out.write(bytes((1, frame & 1)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New .gs file")
    parser.add_argument("--no-depth", action="store_true", help="Disable Z writes for the passthrough check")
    parser.add_argument("--narrow-depth", action="store_true", help="Use a small reversed-Z separation")
    parser.add_argument("--layered", action="store_true", help="Enable a separate unpaired display circuit")
    parser.add_argument("--final-clear", choices=("blend", "opaque", "hud"), help="End with a fullscreen Z reset")
    parser.add_argument("--quality-detail", action="store_true", help="Include faint edges for SMAA preset checks")
    parser.add_argument("--transition", action="store_true", help="Insert depth dropouts and recovery")
    parser.add_argument("--hold-overlay", action="store_true", help="Repeat a HUD framebuffer without drawing")
    args = parser.parse_args()
    generate(args.output, not args.no_depth, args.narrow_depth, args.layered, args.final_clear, args.quality_detail,
             args.transition, args.hold_overlay)
