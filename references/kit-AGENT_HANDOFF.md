# Agent setup and integration handoff

Scope: reproduce camera-specific deterministic geometric correction using the
included standalone scripts. No access to the originating private project is
needed. Use local files supplied by your user; do not contact their cameras or
upload recordings without their authorization.

1. Create an isolated environment, install requirements and run self_test.py.
2. Inspect recording metadata, camera LDC state, pixel aspect/orientation and
   color interpretation. The included renderer supports upright square-pixel
   BT.709 limited SDR only. Ask for missing facts or adapt with explicit evidence.
3. Choose a camera/mode token covering all acquisition settings. Extract native
   stills. Make real traces; the example file is deliberately illustrative.
4. Fit with calibrate.py. It emits a **draft**, never automatic visual approval.
   Inspect withheld lines, center/edge people and real useful image coverage.
   Do not select coefficients solely to make one wall perfectly straight.
5. Test a short supplied clip with video.py. Preserve source geometry/timing;
   don't recreate the scene with a generative model. Inspect motion, borders,
   local stretch and paint/face detail at native size. Build a synchronized
   comparison using the same source PTS; don't compare different moments.
6. Once validated, keep maps/evidence with their checksum and acquisition mode.
   Reuse only on matching footage. Revalidate any zoom, crop, resolution, LDC,
   orientation or camera change. The mode token is operator-supplied; production
   integration must supply trustworthy camera identity and configuration.
7. Integrate into the user's existing finalized-recording workflow only if
   requested. Use one bounded worker, preserve originals, reject mismatches,
   expose progress/failures, and register only verified derivatives. The kit does
   not install an automatic watcher or claim that deployment has happened.

Performance: CPU remapping, decode, encode and full decode verification all cost
time. This implementation also preflights the input. Benchmark a short native
clip before promising throughput, and don't launch competing full-length jobs.
GPU acceleration can be added separately, but requires equivalence/timing QA.

Exact PTS/audio checks are technical checks, not proof of correct calibration.
The synthetic test proves plumbing on its generated example only. Independently
review real footage. Severe fisheye can require a different mathematical model.
Preserve the distinction between a neutral corrected master and optional later
color/glare/creative enhancement. Resampling cannot recover missing scene detail.
