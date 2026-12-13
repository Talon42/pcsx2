# Vulkan effects replay

In PCSX2 Qt, set **Settings → Graphics → Renderer** to **Vulkan**, then open
**Post-Processing**. SMAA and Ambient Occlusion default off and can be set per
game. SMAA is the post-processing SMAA 1x algorithm, not geometry MSAA; it
takes precedence over FXAA while active. SMAA Quality uses the reference
Low, Medium, High and Ultra presets; High matches previous builds. Ambient
Occlusion Intensity offers Low, Medium and High; Medium matches the previous
effect and High casts stronger and wider contact shading. Experimental ambient occlusion uses
depth associated with the displayed color target and leaves the frame alone
when that association cannot be established. Display circuits are shaded
independently using only their own matching depth, before the display merge.
A partial color/depth size mismatch is clipped to the shared area; ambiguous
or stale scene depth still bypasses the effect. When a verified scene is followed by a full-screen Z reset that
leaves the scene visible, preserve the matched depth before the reset.
Two presentation-only copies are enough for alternating framebuffers; an
opaque replacement cannot reuse them. Once the scene depth has been saved,
a color reference before the first subsequent overlay keeps those changed
pixels out of the AO pass. If the game repeats the same framebuffer while
drawing pauses, its matched depth and overlay reference remain usable. A new
snapshot replaces the old one for that framebuffer before evicting a copy
for the other buffer. After depth becomes unavailable, a single valid
field cannot turn AO back on; it ramps back in over consecutive valid fields.
It never reuses a prior camera's depth for that ramp. Test on a per-game basis.

This is an original, deterministic 640×480 progressive scene for this fork's
version 8 GS state format. No PS2 BIOS, game, save, or external dump is used.
It draws a pair of contrasting triangles at constant depth and a recessed
channel with curved walls and uniform color. The right side is deliberately
blank without ambient occlusion. The control replay masks depth writes.

## Reading the preview

Compare the same part of the scene with the effects off and on:

- **SMAA:** Zoom in on the slanted triangle edges at the left. The staircase
  steps should soften without blurring the flat interiors.
- **Ambient occlusion:** Look at the recessed channel on the right. With the
  effect off it is flat gray; with it on the surfaces darken near the recess.

The preview is a controlled rendering check, not footage of NCAA NEXT.
For gameplay testing on Windows, extract the Windows build from the
[Vulkan branch Actions runs](https://github.com/Talon42/pcsx2/actions?query=branch%3Avulkan-graphics-effects)
into a separate folder. Start with both effects off, then test each separately
in the same scene under **Settings → Graphics → Post-Processing**. Try a
field-level replay for edges and contact shading, then check HUD and menus
for unintended changes. Use copies of your memory cards for testing.

## Automated Linux check

Build the Qt frontend with Vulkan enabled and the resource directory beside
the executable. Use a **non-portable** build (no adjacent `portable.ini`).
Install Python 3 with Pillow, Xvfb, xauth, xdotool, and a Vulkan driver. Mesa
lavapipe is useful on CPU-only machines; that still exercises the Vulkan
renderer, not PCSX2's Software renderer.

From the repository root, using a new output directory:

```sh
xvfb-run -a python3 -B pcsx2-gsrunner/run_effects_qt.py \
  build/bin/pcsx2-qt /tmp/pcsx2-effects --software
```

If already using a dedicated virtual display, omit `xvfb-run -a`. To exercise
an installed Vulkan validation layer, set
`VK_INSTANCE_LAYERS=VK_LAYER_KHRONOS_validation` and confirm it loads. The
runner focuses the emulator window with xdotool, takes internal screenshots
with F8, and shuts down with F10. Each launch has a separate XDG configuration,
logs, and a timeout. The optional `--software` pair compares Software against
itself, never against Vulkan. The checker rejects blank captures, missing
effects, flat-surface shading, and changes to the no-depth control. It can be
rerun with:
```sh
python3 pcsx2-gsrunner/check_effects.py /tmp/pcsx2-effects \
  --software --narrow-depth --layered --final-clear
```

The narrow-depth fixture uses the same color with a substantially shallower
depth difference. The layered fixture enables a separate display circuit
without eligible depth; it must not prevent the paired circuit from shading.
The final-clear fixtures compare a scene-preserving fullscreen Z reset, which
must still show AO, and an opaque replacement, which must not. The late HUD
fixture crosses a recess with a white panel and checks that the panel pixels
and the scene on either side are handled independently. With
`generate_effects_dump.py --transition`, the GS runner's individual frame
captures can also check that isolated depth eligibility after a dropout does
not produce a flash and that the effect returns on consecutive valid fields. Add
`--presets` to both the capture runner and checker to verify the quality
levels render differently and configs with no preset keep the prior defaults.
`generate_effects_dump.py --hold-overlay held.gs` renders the scene, repeats
its unchanged HUD framebuffer for five fields, then resumes drawing.
In an AO-on GS replay, frames 4–9 should show the same recessed-channel
shading; the white panel must remain identical to the AO-off replay.

## Manual check (including Windows)

```sh
python pcsx2-gsrunner/generate_effects_dump.py effects.gs
python pcsx2-gsrunner/generate_effects_dump.py --no-depth no-depth.gs
```

Open the file in PCSX2 Qt or pass its path to the executable. It loops until
shutdown. Select Vulkan and native resolution. Disable FXAA, sharpening,
other filters and color adjustments. Use internal-resolution, uncorrected PNG
screenshots, not desktop captures. Save the following F8 images together:

| Replay | SMAA | Ambient occlusion | File | Expected result |
| --- | --- | --- | --- | --- |
| effects.gs | Off | Off | off.png | Hard diagonals, flat gray on the right |
| effects.gs | On | Off | smaa.png | Blended diagonals only |
| effects.gs | Off | On | ssao.png | Contact shading on the right only |
| effects.gs | On | On | both.png | Both effects |
| no-depth.gs | Off | On | no-depth.png | Same as off.png |

Run `python pcsx2-gsrunner/check_effects.py <capture-directory>`. This checks
effect behavior, not GPU cost, gameplay compatibility, or every game's depth
encoding. Also check an actual game's HUD, camera motion, and menus on the
target GPU. Missing or ambiguous depth should bypass occlusion. Keep generated
dumps, logs, and captures outside the repository.

If an actual game shows no change, select **Tools → Save Single Frame GS Dump**
while the scene is displayed (resume briefly if paused so the dump can finish).
The dump is written to `snaps` by default. A GS dump replays the captured
graphics commands without a game ISO, BIOS, or memory card. Don't commit game
dumps to this repository.

## Windows memory-card sharing smoke check

Use **disposable copies only**. Run the following once for a mounted, active
raw `.ps2` file and once for a nonempty save file inside a mounted folder card
(not the directory). Set `$path` to the actual copy each time. Use a game or
operation known to hold that file open. Folder handles can close quickly;
verify the handle in Resource Monitor or repeat during a load. The synthetic
GS replay above does not access memory cards.

```powershell
$path = 'C:\Temp\CardTest\copy.ps2'
$share = [IO.FileShare]::ReadWrite
$reader = [IO.File]::Open($path, [IO.FileMode]::Open, [IO.FileAccess]::Read, $share)
try {
    if ($reader.ReadByte() -lt 0) { throw 'Choose a nonempty file.' }
} finally { $reader.Dispose() }
try {
    # Open only: never create, truncate, or write anything.
    $writer = [IO.File]::Open($path, [IO.FileMode]::Open, [IO.FileAccess]::Write, $share)
    $writer.Dispose()
    throw 'Writer opened. Confirm PCSX2 still holds this file and retry.'
} catch {
    if (($_.Exception.GetBaseException().HResult -band 0xffff) -ne 32) { throw }
    'PASS: shared read succeeded; Windows denied the second writer.'
}
```

After shutdown, confirm the same write-open succeeds and immediately dispose
the handle. This distinguishes the emulator lock from unrelated access errors.

## Verified on this branch

The original scene rendered through PCSX2 Qt on Mesa lavapipe with the
Khronos Vulkan validation layer enabled. The screenshots distinguish both
effects independently and together. The no-depth replay is pixel-identical
to the baseline and the two Software renderer screenshots are identical to
each other. The existing CTest suites passed. Qt 6.8 in the test environment
occasionally faulted during icon setup, before Vulkan initialization; those
attempts were not counted as rendering tests. Gameplay and performance on
a physical GPU are not covered by the synthetic replay.


## Windows video capture

The Windows test ZIP includes the matching FFmpeg 4.4 shared libraries next to
the executable. The default MP4 records video with the native MPEG-4 encoder
and sound with AAC. A system install of FFmpeg (or a different major version
of its DLLs) is not required. The build validates that the DLLs load, checks the
emulator's required symbols, and writes a sample MP4 with picture and sound.
Use **Tools → Video Capture** while a game runs to record an actual clip.

### NCAA NEXT extended-memory boot compatibility

The NCAA 06 disc family (`SLUS-21214`) can now execute code from the
existing extended EE RAM range (32–128 MiB). The earlier extended-memory
fork mapped that range for reads/writes but its EE recompiler dispatch
only covered the first 32 MiB. NEXT27 v17.3 beta executes code in the
extended range during startup. Other disc serials keep the previous
dispatch and RAM mapping behavior.

Windows smoke check (cold boot without an older save state):

1. Launch the **original, unmodified** NEXT27 v17.3 beta ISO with the
   EE recompiler enabled. The disc CRC should remain `A09E5D9A`.
2. Confirm that Start and directional buttons work at the title/menu.
   Run Play Now through kickoff, then test a Dynasty save/load on a
   disposable or backup memory card.
3. Reset and launch again. Repeat the launch/control check for v17.1,
   then for an unrelated PS2 title. Use the original ISO files.
4. For an emulator save-state check, create a fresh test state, shut down
   the VM, and load that state with the same game. No savestate format or
   in-game memory-card data changes are required by this fix.
