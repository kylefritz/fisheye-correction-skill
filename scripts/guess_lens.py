# /// script
# requires-python = ">=3.10"
# dependencies = ["litecalib==0.2.0", "numpy", "pillow"]
# ///
"""Estimate the lens from the picture alone, no tracing, with LiteCalib (arXiv 2611.36291).

    uv run scripts/guess_lens.py frame.png [more frames, same camera and mode ...]

Prints the k that `calibrate.py --k` takes. Optional and separate from the other scripts: the first
run downloads PyTorch and about 1.3 GB of model weights (Apache-2.0). Runs on the CPU, locally.
"""
import argparse

import numpy as np

import portable_io


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('frames', nargs='+')
    args = ap.parse_args()
    import litecalib
    from PIL import Image
    sizes = {Image.open(f).size for f in args.frames}
    if len(sizes) != 1:
        raise SystemExit('frames must all be the same size: one camera, one mode')
    w, h = sizes.pop()
    model = litecalib.load('litecalib_vitl', device='cpu')
    # It returns x = (p - c) / f, undistorted = x / (1 + d |x|^2). Ours is in half-diagonals.
    f, d = np.asarray(model.calibrate(args.frames, cam_id='division:1', shared=len(args.frames) > 1)
                      .intrinsics[0], dtype=float)[[0, 4]]
    k = -d * (w * w + h * h) / 4 / f**2
    print(f'k = {k:.4f}')
    return {'frames': len(args.frames)}


if __name__ == '__main__':
    portable_io.logged('guess-lens', main)
