# Portable fisheye / residual lens correction kit

Start here. This is a standalone adaptation of Creating Kevin's measured camera
correction, packaged November 30, 2026. No Kevin account, media, private paths,
camera credentials, production queue, GPU or paid service is required.

It includes working calibration and video-processing scripts, not just prompts.
It does **not** include Kevin's camera profiles: calibrate your actual camera.
The original calibration implementation was introduced in project commit
e211151; the portable renderer is new and is tested separately.

## Give your agent this instruction

> Set up this kit in an isolated Python environment. Read AGENT_HANDOFF.md,
> run self_test.py, identify my camera and its exact recording mode, extract a
> representative native-resolution frame, and trace genuinely straight edges.
> Fit a draft profile and inspect held-out lines, framing, and people. Produce
> a short corrected sample and a synchronized before/after comparison before
> processing a full clip. Preserve my originals and audio/timing. Do not reuse
> another camera's coefficients, buy services, or invent image content.

## Install

Use Python 3.11 or newer with binary wheels available for your platform.
Windows PowerShell, from this extracted folder:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe self_test.py
```

macOS/Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python self_test.py
```

Commands below use `python` as shorthand for that environment's executable.
PyAV wheels bundle FFmpeg libraries. These scripts do not require an FFmpeg CLI.
If wheel installation fails, use a supported Python/platform combination rather
than silently changing a production environment. Dependencies retain their own
licenses. There are no automatic downloads at runtime.

## Calibrate once per camera and acquisition mode

1. Identify physical camera, resolution, crop/zoom, orientation, and whether
   camera/NVR lens correction is enabled. Choose a descriptive mode token, such
   as `studio-east-1920x1080-ldc-on-zoom1-rotation0`. The token is a manual contract,
   not automatic camera detection.
2. Extract a frame with long architectural edges near different image margins:

   `python video.py frame input.mp4 frame.png --seconds 2`

3. Create `traces.json` beside `frame.png`, using `traces.example.json` as the
   schema. Its coordinates are illustrative and MUST be replaced. Record pixel
   coordinates at native resolution: origin top-left, x rightward, y downward.
   Each edge needs at least five well-spaced points following the visible curved
   image of one physically straight line. Use multiple horizontal and vertical
   edges at varied radii; reserve independent lines as `held_out`. Do not trace
   artwork curves, shadows, naturally bowed structures, or lens-flare shapes.
   An image editor's coordinate readout is sufficient; no tracing GUI is bundled.
4. `python calibrate.py --traces traces.json --output profile`
5. Review `profile/before-after.jpg`, `traced-frame.png`, the native corrected
   PNG and `fit-evidence.json`. Lower held-out RMS error is useful evidence;
   it does not alone establish that people or artwork remain undistorted.
   Inspect several other frames and edge subjects. Check black borders and crop.

## Correct video

For **confirmed BT.709 limited-range SDR** footage, after reviewing the profile:

```sh
python video.py render input.mp4 corrected.mp4 --profile profile --camera-mode studio-east-1920x1080-ldc-on-zoom1-rotation0 --reviewed --bt709-limited-sdr
```

The command preserves native dimensions, uses cubic remapping and H.264 CRF14,
copies audio packets, and checks exact video presentation timestamps and audio
packet hashes/timestamps after decoding. It writes a receipt beside the output.
It never overwrites an existing output. Failed output remains `.partial.mp4` for
inspection; it is not a delivered result. Unsupported MP4 audio codecs fail
rather than silently stripping audio. Other video tracks, subtitles, chapters,
rotation/display matrices, and ancillary metadata are not copied. Preflight
those explicitly; this kit expects physically upright, square-pixel input.

There is no grading, glare reduction, stabilization, sharpening, AI synthesis or
upscaling in this kit. Those are separate treatments, not fisheye calibration.
This renderer assumes the explicit color contract above: do not apply it to HDR,
full-range, log, unknown-color or differently oriented footage without adapting
and validating the conversion first. Never use the flag to guess silently.

## What the scripts actually do

`calibrate.py` fits a centered radial model to traced straight lines:

`pu = c + (pd - c) * (1 + a*r^2 + b*r^4)`, `r = ||pd-c|| / R`

Here `pd` is a source pixel, `pu` its corrected coordinate, `c` the image center,
and `R` the half-diagonal. It estimates `a,b`, then numerically inverts the model
to produce float32 `map_x/map_y` grids. Output scaling follows the original
vertical-coverage heuristic and can crop edges or leave borders; review it.
The model is appropriate for some centered radial/residual distortion. It is
not a universal fisheye, tangential-distortion or perspective solver. For severe
fisheye, off-center optics or poor held-out results, use a proper checkerboard
calibration and an appropriate camera model rather than forcing this fit.

`video.py` applies the grid through OpenCV `remap` to actual decoded frames.
These coefficients are NOT interchangeable with OpenCV's distortion vector or
FFmpeg's lenscorrection coefficients. No factory intrinsics are claimed.

## Files and safety of sharing

- `calibrate.py`: scene-derived fit, maps, evidence and still comparison.
- `video.py`: frame extraction, video remapping, audio/timing checks.
- `portable_io.py`: local JSON and hashing helpers.
- `self_test.py`: synthetic end-to-end test; includes VFR and nonzero start time.
- `traces.example.json`: schema only, not a usable camera calibration.
- `AGENT_HANDOFF.md`: workflow, validation and integration boundaries.
- `VALIDATION.md`: actual packaging test results and limitations.

All bundled example imagery is generated by the test in a temporary folder.
No private footage, calibration maps, account identifiers or credentials are
included. A calibrated profile subsequently created on your machine will contain
your own frame/path information; review that before sharing it further.
