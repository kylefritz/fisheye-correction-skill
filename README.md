# fisheye-correction-skill

A [Claude Code](https://claude.com/claude-code) skill that straightens barrel and fisheye lens
distortion in footage from a fixed camera (security cams, NVRs, webcams, GoPros, studio cameras).
It measures the distortion from the footage itself, with no checkerboard and no borrowed
coefficients. Then it remaps the video while keeping every frame timestamp and the audio exactly
as they were.

## How it works

1. **Extract one native frame** that shows long straight edges near the frame's margins.
2. **Trace edges that are straight in the real world** (wall joins, door frames, shelves). Claude
   reads coordinates off zoomed crops with a labeled pixel grid (`grid.py`), or you trace them in
   any image editor.
3. **Fit a one-number lens model** (the division model) that makes the traced edges straight again, and check
   it against **held-out** edges that weren't used in the fit.
4. **Review the evidence**: before/after, the traced frame, corner crops, per-edge RMS error.
   A fit stays a draft until someone has looked at it.
5. **Render**: cubic remap, H.264 CRF 14, audio packets copied byte for byte, and every video
   presentation timestamp checked identical against the source (VFR safe). A receipt records the
   hashes. Bad output stays `.partial.mp4` and is never passed off as done.

It's deterministic and local: CPU only, no network, no pixels made up by a model. (The one
exception is the optional `guess_lens.py`, which estimates the lens with a neural network and
downloads it on first use.) It doesn't
grade, sharpen, stabilize or upscale.

## Install

```bash
git clone https://github.com/kylefritz/fisheye-correction-skill ~/code/fisheye-correction-skill
ln -s ~/code/fisheye-correction-skill ~/.claude/skills/fisheye-correction
```

Then: "fix the fisheye on this clip", "the walls bow out in my garage cam footage, straighten
it", or "calibrate this camera's lens distortion".

Python 3.11+ with numpy, opencv-python-headless, scipy and PyAV (which bundles FFmpeg, so you
don't need an ffmpeg CLI). The skill runs everything through
`uv run --with-requirements scripts/requirements.txt`, so nothing is installed globally.

```bash
uv run --no-project --python 3.12 --with-requirements scripts/requirements.txt python scripts/self_test.py
```

## What's in here

| File | What it does |
|---|---|
| `SKILL.md` | The workflow Claude follows: ground rules, tracing, fit review, render, hand-off |
| `scripts/calibrate.py` | Fits the correction from `traces.json`; writes maps, evidence and comparison images |
| `scripts/guess_lens.py` | Optional: estimates the lens from the picture with [LiteCalib](https://github.com/kocurvik/litecalib) (Apache-2.0), no tracing. Big download |
| `scripts/video.py` | `frame`: extract a native frame. `render`: correct a video with timing/audio verification |
| `scripts/grid.py` | Labeled native-pixel grid over a frame or a zoomed crop, for reading trace coordinates |
| `scripts/self_test.py` | Synthetic end-to-end test: lens recovery from clean and noisy traces, VFR timestamps, AAC packets, wrong-camera rejection |
| `scripts/traces.example.json` | Schema for traces (the coordinates are fake) |
| `references/kit-*.md` | The original kit's README, agent handoff and validation notes, as shipped |

## Limits

- Centered radial distortion only. Circular fisheye, off-center optics or strong tangential
  distortion need a checkerboard calibration with OpenCV's `fisheye` model.
- Renders upright, square-pixel BT.709 limited-range SDR only. HDR, log and full-range footage
  are refused rather than guessed at.
- Extra video tracks, subtitles, chapters and rotation metadata aren't carried over.

## Why one coefficient

Until December 2026 this fitted two radial coefficients. That is fine for perfect traces, but
tracing by eye is off by a pixel or two, and the second number bends to fit the error. The
one-parameter division model (Fitzgibbon, 2001) matches it on perfect traces and holds up better on
real ones. Tested on two real lenses from OpenCV's sample images, where checkerboard corners show
what should be straight: 40 noisy tracings of 4 edges each, line bend as mean (worst) in
thousandths of the line's length, lower is better.

| Tracing error | Mild lens, two numbers | Mild lens, one | Fisheye, two numbers | Fisheye, one |
|---|---|---|---|---|
| 1 px | 0.73 (1.57) | 0.63 (0.87) | 1.48 (2.53) | 0.89 (1.14) |
| 2 px | 1.29 (3.55) | 0.87 (1.74) | 2.28 (4.35) | 1.01 (1.68) |
| 3 px | 2.23 (5.65) | 1.29 (2.80) | 3.17 (6.50) | 1.20 (2.37) |

Uncorrected, the lenses bend lines by 2.12 and 4.32; a full checkerboard calibration gets 0.38 and
0.55. `guess_lens.py`, with no tracing and one frame, got 0.64 and 0.88. Two lenses is a small
test, and it can miss on scenes with little structure, so its answer still gets checked against
traced edges.

## Event log

Off unless you turn it on: if `~/.local/state/skill-events/` exists (or the folder in
`$SKILL_EVENTS_DIR`), each script adds one JSON line to `fisheye-correction.jsonl` there with the
time, the operation, whether it worked, how long it took and a frame or edge count. No file names
or paths, and nothing leaves your machine.

## Validation

The original kit was tested on Windows (Python 3.14, OpenCV 4.14, PyAV 17.1); see
`references/kit-VALIDATION.md`. This repo's self-test also passes on macOS (Apple Silicon,
Python 3.12, via uv). Both runs use synthetic footage. The table above
uses real lenses, but no real camera footage has been through the whole workflow yet.

## Credit

Adapted from the portable fisheye / residual lens correction kit (November 30, 2026), which
packaged a production camera-correction pipeline as standalone scripts. This repo adds the skill
workflow, `grid.py`, and the macOS/uv setup.

## License

MIT. See [LICENSE](LICENSE).
