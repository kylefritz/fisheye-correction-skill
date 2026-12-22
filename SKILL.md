---
name: fisheye-correction
description: Use when footage or photos from a fixed camera show barrel or fisheye distortion (walls, door frames, horizons or shelves that bow outward toward the edges) and the user wants them straightened, when asked to "fix the fisheye", "remove lens distortion", "undistort", "straighten the lines", or "dewarp" a camera, GoPro, security/NVR, webcam or studio camera clip, or when calibrating a camera's lens from a frame of its own footage. Fits a measured lens correction from straight edges traced in one frame, then remaps the video with exact timing and untouched audio.
---

# Fisheye / lens distortion correction

Straighten a camera's barrel distortion by **measuring it from the footage itself**: trace a few
edges that are straight in the real world, fit the correction that makes them straight again,
check it on edges you held back, then remap the video. Deterministic, local, CPU only. No model
invents pixels, no service is called, no coefficients are borrowed from another camera.

Scripts live in `scripts/` next to this file. `SKILL_DIR` below means this skill's folder.

## Ground rules

- **Never overwrite or modify originals.** Every script refuses to overwrite an existing output.
  Write to a new folder.
- **One profile per camera *and* recording mode.** Resolution, crop/zoom, orientation, and the
  camera's own lens-correction (LDC) setting all change the distortion. Name the mode in a token
  like `garage-cam-1920x1080-ldc-off-zoom1-rot0`; `video.py` refuses footage whose token doesn't
  match the profile.
- **The fit is a draft until a person looks at it.** `calibrate.py` writes `status: draft`.
  `video.py render` requires `--reviewed`, which you pass only after you've inspected the
  evidence (step 5) and shown it to the user.
- **Color contract:** the renderer handles upright, square-pixel, **BT.709 limited-range SDR**
  only. Check with ffprobe/PyAV first. HDR, log, full-range, rotated (display matrix) or unknown
  color footage: stop and tell the user; don't pass `--bt709-limited-sdr` to guess.
- **No extras.** No grading, sharpening, stabilization, upscaling or AI fill. Those are separate
  jobs.
- **Know when this model is the wrong tool.** It fits a centered radial model. Circular
  fisheye (image is a circle with black corners), off-center optics, strong tangential distortion,
  or held-out lines that stay bent after fitting all mean: use a checkerboard calibration with
  OpenCV's `fisheye` model instead, and say so.

## 1. Set up and self-test

Use an isolated environment. With [uv](https://docs.astral.sh/uv/) (preferred):

```sh
uv run --no-project --python 3.12 --with-requirements "$SKILL_DIR/scripts/requirements.txt" \
  python "$SKILL_DIR/scripts/self_test.py"
```

Below, `PY` means that same `uv run … python` prefix. Without uv, use
`python3 -m venv .venv && .venv/bin/pip install -r scripts/requirements.txt`.

The self-test must print two `PASS` lines. On macOS you'll also see
`objc: Class AVFFrameReceiver is implemented in both …`: PyAV and OpenCV each bundle FFmpeg's
libavdevice. It's harmless here; ignore it.

## 2. Pin down the camera and mode

Ask the user, or read metadata, for: which physical camera, resolution, zoom/crop, orientation,
whether the camera or NVR already applies lens correction, and the color format. Pick the mode
token. Run the whole workflow on a short clip first, not the full recording.

## 3. Extract a native frame

Pick a moment with long straight architecture near **different edges and corners** of the frame
(the distortion is strongest there):

```sh
PY "$SKILL_DIR/scripts/video.py" frame input.mp4 work/frame.png --seconds 2
```

Look at it. If no frame has straight edges near the margins, say so: this method needs them.

## 4. Trace straight edges into `traces.json`

Copy `scripts/traces.example.json` next to `frame.png` and **replace every point** (the example
coordinates are fake). Coordinates are native pixels, origin top-left, x right, y down.

To read coordinates yourself, overlay a labeled grid on zoomed crops. The labels are always native
frame coordinates:

```sh
PY "$SKILL_DIR/scripts/grid.py" work/frame.png work/grid-full.png --step 100
PY "$SKILL_DIR/scripts/grid.py" work/frame.png work/grid-tl.png --crop 0,0,480,360 --zoom 3 --step 20
```

Walk each edge crop by crop and record where its centerline crosses grid lines. Rules for good
traces:

- **At least 5 well-spaced points per edge**, spanning as much of the edge as is visible. Follow
  the *curved image* of the line; don't straighten it yourself.
- **At least 2 `fit` edges plus at least 1 `held_out` edge.** Better: 4 to 8 fit edges, mixing
  horizontal and vertical, at different distances from the center, plus 2 held-out edges on
  the other side of the frame.
- Only edges that are **really straight in the world**: wall/ceiling joins, door frames, window
  mullions, shelf edges, floor tile lines. Never artwork, cables, shadows, bowed beams, or anything
  passing through a lens flare.
- Points must sit inside the frame and each edge must span more than 20 px.

**No good edges to fit, or a trace that won't settle?** `guess_lens.py` estimates the lens from the
picture alone, with a neural network. Tell the user first: it downloads PyTorch and about 1.3 GB of
weights the first time. One sharp frame is enough.

```sh
uv run "$SKILL_DIR/scripts/guess_lens.py" work/frame.png        # prints k = 0.6266
PY "$SKILL_DIR/scripts/calibrate.py" --traces work/traces.json --output work/profile --k 0.6266
```

With `--k` nothing is fitted, so every traced edge is a check. You still need at least one, and two
or three in different parts of the frame are better. The same review in step 5 applies.

If the user can trace faster in an image editor (most show the cursor's pixel coordinate), offer
that. Their traces will usually be more precise than yours.

## 5. Fit, then inspect the evidence

```sh
PY "$SKILL_DIR/scripts/calibrate.py" --traces work/traces.json --output work/profile
```

`work/profile/` must not exist yet. It writes:

| File | Look for |
|---|---|
| `before-after.jpg` | Side by side at 1280×720. Do straight things look straight across the *whole* frame? |
| `traced-frame.png` | Fit edges green, held-out yellow. Do the traces sit on the real edges? |
| `corrected-frame.png` | Native size. Zoom into corners: stretch, black borders, cropped-off content |
| `fit-evidence.json` | `coefficient` k, per-edge `rms_before_px` → `rms_after_native_px`, `valid_sampling_fraction` |
| `maps.npz` | The remap grids `video.py` uses (checksummed in the evidence) |

Judge it:

- **Held-out RMS should fall sharply** (e.g. 6 px → under 1 px). If held-out edges barely improve
  while fit edges go to ~0, it's overfitting or a bad trace. Fix traces or add edges, don't
  tune numbers by hand.
- **People and faces near the edges** must not look stretched. Check another frame that has
  someone near a corner if you can.
- **Coverage:** the output keeps the vertical field and may crop the sides or leave thin black
  borders. Tell the user what they lose.
- `Inverse map is not safely invertible` or `did not converge` means the traces or the model are
  wrong for this lens. See "Know when this model is the wrong tool".

Show the user `before-after.jpg` and a corner crop of `corrected-frame.png` with the held-out
numbers, and get their OK before rendering.

## 6. Render a short sample, then the full clip

Cut or pick a short clip first (10 to 30 s), render it, and build a synchronized before/after
(same source timestamps side by side) to check motion, borders and detail at native size.

```sh
PY "$SKILL_DIR/scripts/video.py" render input.mp4 out/corrected.mp4 \
  --profile work/profile --camera-mode garage-cam-1920x1080-ldc-off-zoom1-rot0 \
  --reviewed --bt709-limited-sdr
```

What it guarantees: same dimensions, cubic remap, H.264 CRF 14, audio packets copied byte for
byte, **every video presentation timestamp identical** to the source (VFR safe), all verified by
decoding the output again. It writes `corrected.receipt.json` with hashes. On any mismatch it
leaves `corrected.partial.mp4` and fails; that file is not a deliverable.

Not carried over: extra video tracks, subtitles, chapters, rotation matrices, other metadata.
Unsupported audio codecs make it fail rather than drop audio silently.

It's CPU bound and decodes everything twice for verification. Time the sample and extrapolate
before promising the user a full-length run; run one full job at a time.

## 7. Hand off

Keep `work/profile/` (maps, evidence, traces, frame) together and labeled with the mode token.
Reuse it only on footage with the same token; recalibrate after any zoom, crop, resolution, LDC,
mount or camera change. Tell the user what you checked by eye and what you didn't; the receipt
proves timing and audio, not that the geometry is right.

## The math (for explaining or debugging)

`pu = c + (pd − c) / (1 − k·r²)`, with `r = ‖pd − c‖ / R`, `c` the image center and `R` the
half-diagonal: the one-parameter division model. `calibrate.py` picks the k that minimizes the mean
squared distance of each transformed fit edge from its best-fit line, then inverts the model
exactly to build float32 `map_x`/`map_y` grids for `cv2.remap`. Positive k means barrel. One
number is on purpose: a second one fits your tracing error (README, "Why one coefficient"). This
`k` is **not** an OpenCV `distCoeffs` or FFmpeg `lenscorrection` value; don't paste it into either.

Original kit docs, kept as shipped (they describe the older two-coefficient fit): `references/kit-README.md`, `references/kit-AGENT_HANDOFF.md`,
`references/kit-VALIDATION.md`.
