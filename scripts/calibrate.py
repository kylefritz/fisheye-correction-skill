"""Estimate a centered residual radial correction from traced straight edges.

Produces draft maps/evidence, never marks calibration validated. Coordinates in
the trace file must refer to the exact pinned native frame. No factory intrinsics.
"""
import argparse
import json
from pathlib import Path
import cv2
import numpy as np
from scipy.optimize import minimize_scalar
import portable_io as pc


def transform(points, center, radius, k):
    """Distorted -> corrected, with the one-parameter division model (Fitzgibbon 2001)."""
    delta = np.asarray(points, dtype=np.float64) - center
    r2 = np.sum(delta * delta, axis=1) / radius**2
    return center + delta / (1 - k * r2[:, None])


def residual(points):
    points = np.asarray(points, dtype=np.float64)
    centered = points - points.mean(axis=0)
    _, _, vectors = np.linalg.svd(centered, full_matrices=False)
    distance = centered @ vectors[-1]
    return float(np.sqrt(np.mean(distance**2)))


def fit(edges, center, radius):
    """The k that makes the traced edges straightest. One number on purpose: with a second one,
    a pixel or two of tracing error bends the fit (README, "Why one coefficient")."""
    def loss(k):
        return np.mean([residual(transform(e, center, radius, k))**2 for e in edges])
    result = minimize_scalar(loss, bounds=(-.5, .95), method='bounded')
    k = float(result.x)
    if not result.success or not np.isfinite(result.fun) or k > .94 or k < -.49:
        raise ValueError('Calibration did not converge safely')
    return k


def maps(width, height, k, scale):
    yy, xx = np.mgrid[:height, :width].astype(np.float32)
    center = ((width - 1) / 2, (height - 1) / 2)
    radius = np.hypot(width / 2, height / 2)
    dx, dy = (xx - center[0]) / scale, (yy - center[1]) / scale
    ru = np.hypot(dx, dy) / radius
    # ru = rd / (1 - k rd^2), solved for rd
    under_root = 1 + 4 * k * ru**2
    if np.min(under_root) <= 0:
        raise ValueError('Inverse map is not safely invertible; use a better calibration')
    factor = 2 / (1 + np.sqrt(under_root))
    return (center[0] + dx * factor).astype(np.float32), (center[1] + dy * factor).astype(np.float32)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--traces', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--k', type=float, help='use this k (from guess_lens.py) instead of fitting; every edge is then a check')
    args = p.parse_args()
    cfg = pc.read(args.traces)
    source = (args.traces.resolve().parent / cfg['frame']).resolve()
    img = cv2.imread(str(source))
    if img is None: raise ValueError('Cannot read calibration frame')
    h, w = img.shape[:2]
    center, radius = np.array([(w-1)/2, (h-1)/2]), np.hypot(w/2, h/2)
    fitted = [e for e in cfg['edges'] if e['role'] == 'fit']
    hold = [e for e in cfg['edges'] if e['role'] == 'held_out']
    if args.k is not None:
        fitted, hold = [], cfg['edges']
        if not -.49 <= args.k <= .94: raise ValueError('k is outside the range this model can correct')
    if (args.k is None and len(fitted)<2) or not hold or any(len(e['points'])<5 for e in cfg['edges']):
        raise ValueError('Need two fit lines, held-out evidence and >=5 points each')
    for edge in cfg['edges']:
        pts = np.asarray(edge['points'], dtype=float)
        if (pts.ndim != 2 or pts.shape[1] != 2 or not np.isfinite(pts).all()
                or (pts < 0).any() or (pts[:,0] >= w).any() or (pts[:,1] >= h).any()
                or np.linalg.norm(np.ptp(pts, axis=0)) < 20):
            raise ValueError('Traces must contain finite, distinct native-image coordinates')
    k = args.k if args.k is not None else fit([e['points'] for e in fitted], center, radius)
    # Preserve vertical field with explicit modest peripheral cropping.
    r2=h*h/(w*w+h*h)
    scale = 1 - k*r2 + .005
    mx,my = maps(w,h,k,scale)
    output=pc.guarded(args.output);output.mkdir(parents=True,exist_ok=False)
    np.savez_compressed(output/'maps.npz',map_x=mx,map_y=my)
    corrected=cv2.remap(img,mx,my,cv2.INTER_CUBIC,borderMode=cv2.BORDER_CONSTANT)
    cv2.imwrite(str(output/'corrected-frame.png'),corrected)
    cv2.imwrite(str(output/'before-after.jpg'),np.concatenate([
        cv2.resize(img,(1280,720)),cv2.resize(corrected,(1280,720))],axis=1))
    edges=[]
    marked=img.copy()
    for e in cfg['edges']:
        points=np.asarray(e['points'],dtype=np.float64)
        role = 'held_out' if args.k is not None else e['role']
        edges.append(dict(name=e['name'],role=role,points=e['points'],
            rms_before_px=residual(points),rms_after_native_px=residual(transform(points,center,radius,k)),
            rms_after_output_px=scale*residual(transform(points,center,radius,k))))
        cv2.polylines(marked,[np.round(points).astype(np.int32)],False,(0,255,0) if role=='fit' else (0,220,255),3)
    cv2.imwrite(str(output/'traced-frame.png'),marked)
    source_of_k = 'given with --k' if args.k is not None else 'plumb-line fit'
    evidence={'status':'draft','method':f'scene-estimated centered one-parameter division model, {source_of_k}; not factory intrinsics',
        'equation':'pu=c+(pd-c)/(1-k*r^2), r=||pd-c||/R', 'coefficient':k,'center':center.tolist(),'radius':radius,
        'output_scale':scale,'width':w,'height':h,'camera_mode':cfg['camera_mode'],'source_frame':cfg['frame'],'trace_file':{'path':str(args.traces),'sha256':pc.sha(args.traces)},
        'edges':edges,'maps':{'path':str(output/'maps.npz'),'sha256':pc.sha(output/'maps.npz')},
        'valid_sampling_fraction':float(np.mean((mx>=0)&(mx<=w-1)&(my>=0)&(my<=h-1))),
        'source_sampling_bbox':[float(mx.min()),float(my.min()),float(mx.max()),float(my.max())],
        'checks':{'held_out_edges':False,'coverage':False,'people_at_edges':False,'motion_review':False}}
    pc.atomic(output/'fit-evidence.json',evidence)
    print(json.dumps(evidence,indent=2))
    return {'edges': len(edges)}


if __name__=='__main__':pc.logged('calibrate', main)
