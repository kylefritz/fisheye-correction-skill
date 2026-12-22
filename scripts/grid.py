"""Draw a labeled pixel-coordinate grid on a frame (or a zoomed crop of it).

Lets an agent that can view images read native pixel coordinates for traces.json
without a tracing GUI. Labels are always native-frame coordinates, even when
cropped and zoomed. Never modifies the input frame.

  python grid.py frame.png grid.png                      # whole frame, 100px grid
  python grid.py frame.png crop.png --crop 0,0,480,360 --zoom 3 --step 20
"""
import argparse
from pathlib import Path
import cv2
import portable_io


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('frame', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--crop', help='x,y,width,height in native pixels')
    p.add_argument('--zoom', type=float, default=1.0)
    p.add_argument('--step', type=int, default=100, help='grid spacing in native pixels')
    args = p.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    img = cv2.imread(str(args.frame))
    if img is None:
        raise ValueError('Cannot read frame')
    h, w = img.shape[:2]
    x0, y0, cw, ch = (0, 0, w, h)
    if args.crop:
        x0, y0, cw, ch = (int(v) for v in args.crop.split(','))
        cw, ch = min(cw, w - x0), min(ch, h - y0)
    crop = img[y0:y0 + ch, x0:x0 + cw]
    z = args.zoom
    out = cv2.resize(crop, (round(cw * z), round(ch * z)), interpolation=cv2.INTER_NEAREST if z >= 1 else cv2.INTER_AREA)
    font, scale = cv2.FONT_HERSHEY_SIMPLEX, 0.4
    first_x = -(-x0 // args.step) * args.step
    first_y = -(-y0 // args.step) * args.step
    for x in range(first_x, x0 + cw, args.step):
        px = round((x - x0) * z)
        cv2.line(out, (px, 0), (px, out.shape[0] - 1), (0, 255, 255), 1)
        cv2.putText(out, str(x), (px + 2, 12), font, scale, (0, 0, 0), 3)
        cv2.putText(out, str(x), (px + 2, 12), font, scale, (0, 255, 255), 1)
    for y in range(first_y, y0 + ch, args.step):
        py = round((y - y0) * z)
        cv2.line(out, (0, py), (out.shape[1] - 1, py), (255, 0, 255), 1)
        cv2.putText(out, str(y), (2, py - 3), font, scale, (0, 0, 0), 3)
        cv2.putText(out, str(y), (2, py - 3), font, scale, (255, 0, 255), 1)
    if not cv2.imwrite(str(args.output), out):
        raise IOError('Image write failed')
    print(f'Wrote {args.output}: native region x={x0}..{x0 + cw}, y={y0}..{y0 + ch}, zoom {z}, step {args.step}px')


if __name__ == '__main__':
    portable_io.logged('grid', main)
