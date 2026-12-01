# Packaging validation — November 30, 2026

Passed on Windows, Python 3.14.7, OpenCV 4.14.0 (headless wheel
4.14.0.94), NumPy 2.5.2, SciPy 1.18.1, PyAV 17.1.0.

`python self_test.py` verifies:

- Synthetic distorted straight-edge traces recover the known two-coefficient
  model within 0.003 per coefficient.
- Independent held-out line residual is less than 0.01 native pixels on this
  synthetic example; this is not a claim about real camera precision.
- Inverse remapping and calibration image/evidence generation succeed.
- Native frame extraction succeeds.
- Six variable-timestamp frames with a nonzero start retain exact presentation
  timestamps through correction and MP4 delivery.
- AAC packet payload hashes and packet presentation times are unchanged.
- A mismatched camera-mode token is rejected.
- A video without audio processes successfully and remains silent.

The kit is self-contained and does not import the original project's queue,
storage guards or camera services. Tests use generated imagery and audio only.

No recipient camera has been calibrated or visually approved. No real footage
was included or processed for this packaging task. macOS/Linux setup commands
are supplied but have not been executed here. HDR, alternate color spaces,
rotation matrices, subtitle tracks and arbitrary MP4 audio codecs are outside
the tested contract. Full source and output decode checks add processing cost.
