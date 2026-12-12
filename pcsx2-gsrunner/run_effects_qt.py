"""Exercise the Qt Vulkan renderer in a disposable Linux Xvfb display."""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from PIL import Image

from check_effects import check
from generate_effects_dump import generate


def capture(binary, output, name, dump, smaa, ssao, software=False, smaa_quality=None, ao_quality=None):
    profile = output / name
    data = profile / "PCSX2"
    (data / "inis").mkdir(parents=True)
    settings = data / "inis" / "PCSX2.ini"
    presets = ""
    if smaa_quality is not None:
        presets += f"SMAAQuality = {smaa_quality}\n"
    if ao_quality is not None:
        presets += f"SSAOQuality = {ao_quality}\n"
    settings.write_text(f"""[UI]
SettingsVersion = 1
ConfirmShutdown = false
PauseOnFocusLoss = false

[EmuCore/GS]
Renderer = {13 if software else 14}
upscale_multiplier = 1
ScreenshotSize = 2
ScreenshotFormat = 0
fxaa = false
smaa = {str(smaa).lower()}
ssao = {str(ssao).lower()}
{presets}
[Hotkeys]
Screenshot = Keyboard/F8
ShutdownVM = Keyboard/F10

[SPU2/Output]
OutputModule = nullout

[MemoryCards]
Slot1_Enable = false
Slot2_Enable = false

[InputSources]
SDL = false

[Logging]
EnableFileLogging = true
""", encoding="utf-8")
    desktop_data = profile / "desktop-data"
    desktop_data.mkdir()
    env = dict(os.environ, XDG_CONFIG_HOME=str(profile), XDG_DATA_HOME=str(desktop_data),
               XDG_DATA_DIRS=str(desktop_data), QT_QPA_PLATFORM="xcb")
    log = data / "logs" / "emulog.txt"
    console = profile / "console.txt"

    def key(window, symbol):
        subprocess.run(["xdotool", "windowfocus", window, "key", symbol],
                       timeout=5, check=True, env=env)

    with console.open("w") as sink:
        args = [binary, "-batch", "-nofullscreen", "--", dump]
        proc = subprocess.Popen(args, env=env, stdout=sink, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 90
            next_capture = 0
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"{name}: Qt exited ({proc.returncode}) before capture; inspect {profile}")
                captures = sorted((data / "snaps").glob("*.png"))
                if captures:
                    try:
                        with Image.open(captures[-1]) as png:
                            png.load()  # image compression is asynchronous
                    except OSError:
                        time.sleep(0.1)
                        continue
                    shutil.copyfile(captures[-1], output / (name + ".png"))
                    key(window, "F10")
                    if proc.wait(timeout=20) != 0:
                        raise RuntimeError(f"{name}: Qt shutdown failed; inspect {profile}")
                    break
                if time.monotonic() >= next_capture:
                    search = subprocess.run(["xdotool", "search", "--onlyvisible", "--pid", str(proc.pid)],
                                            capture_output=True, text=True, timeout=5, env=env)
                    if search.stdout.strip():
                        window = search.stdout.splitlines()[-1]
                        time.sleep(1)
                        key(window, "F8")
                    next_capture = time.monotonic() + 2
                time.sleep(0.2)
            else:
                raise TimeoutError(f"{name}: no snapshot after 90 seconds; inspect {profile}")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
    messages = log.read_text(errors="replace") + console.read_text(errors="replace")
    if not software and "Vulkan Graphics Driver Info" not in messages:
        raise RuntimeError(f"{name}: Vulkan renderer not confirmed; inspect {log}")
    errors = re.findall(r"^.*(?:Validation Error|VUID-|Failed to load GS state|VK_ERROR_|"
                        r"failed to compile|failed to create.*pipeline).*$", messages, re.I | re.M)
    if errors:
        raise RuntimeError(f"{name}: {errors[:3]}")
    print(f"{name}: rendered and closed cleanly", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, help="Path to non-portable pcsx2-qt")
    parser.add_argument("output", type=Path, help="New directory for captures and logs")
    parser.add_argument("--software", action="store_true", help="Also compare software rendering with both toggles off/on")
    parser.add_argument("--presets", action="store_true", help="Also verify selectable post-processing presets")
    args = parser.parse_args()
    binary, output = args.binary.resolve(), args.output.resolve()
    if sys.platform != "linux" or not binary.is_file() or (binary.parent / "portable.ini").exists():
        parser.error("requires a non-portable Linux Qt build; no portable.ini beside the executable")
    if not os.environ.get("DISPLAY"):
        parser.error("start under xvfb-run -a")
    output.mkdir(parents=True)
    scene = output / "effects.gs"
    no_depth = output / "no-depth.gs"
    generate(scene, True)
    generate(no_depth, False)
    narrow = output / "narrow-depth.gs"
    generate(narrow, True, narrow_depth=True)
    layered = output / "layered.gs"
    generate(layered, True, layered=True)
    blended_clear = output / "blend-clear.gs"
    opaque_clear = output / "opaque-clear.gs"
    hud_clear = output / "hud-clear.gs"
    generate(blended_clear, True, final_clear="blend")
    generate(opaque_clear, True, final_clear="opaque")
    generate(hud_clear, True, final_clear="hud")
    for name, dump, aa, ao in (("off", scene, False, False), ("smaa", scene, True, False),
                               ("ssao", scene, False, True), ("both", scene, True, True),
                               ("no-depth", no_depth, False, True),
                               ("narrow-off", narrow, False, False), ("narrow-on", narrow, False, True),
                               ("layered-off", layered, False, False), ("layered-on", layered, False, True),
                               ("blend-clear-off", blended_clear, False, False), ("blend-clear-on", blended_clear, False, True),
                               ("opaque-clear-off", opaque_clear, False, False), ("opaque-clear-on", opaque_clear, False, True),
                               ("hud-clear-off", hud_clear, False, False), ("hud-clear-on", hud_clear, False, True)):
        capture(binary, output, name, dump, aa, ao)
    if args.software:
        capture(binary, output, "sw-off", scene, False, False, software=True)
        capture(binary, output, "sw-both", scene, True, True, software=True)
    if args.presets:
        detail = output / "quality-detail.gs"
        generate(detail, True, quality_detail=True)
        for quality, name in enumerate(("low", "medium", "high", "ultra")):
            capture(binary, output, f"smaa-{name}", detail, True, False, smaa_quality=quality)
        capture(binary, output, "smaa-detail-off", detail, False, False)
        capture(binary, output, "smaa-detail-default", detail, True, False)
        for quality, name in enumerate(("low", "medium", "high")):
            capture(binary, output, f"ssao-{name}", scene, False, True, ao_quality=quality)
    check(output, args.software, narrow_depth=True, layered=True, final_clear=True, presets=args.presets)


if __name__ == "__main__":
    main()
