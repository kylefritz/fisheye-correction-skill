"""Estimate a centered residual radial correction from traced straight edges.

Produces draft maps/evidence, never marks calibration validated. Coordinates in
the trace file must refer to the exact pinned native frame. No factory intrinsics.
"""
import argparse
import json
from pathlib import Path
import cv2
import numpy as np
from scipy.optimize import minimize
import portable_io as pc


def transform(points, center, radius, coefficient):
    delta = np.asarray(points, dtype=np.float64) - center
    r2 = np.sum(delta * delta, axis=1) / radius**2
    a,b=coefficient
    return center + delta * (1 + a * r2[:, None] + b * r2[:, None]**2)


def residual(points):
    points = np.asarray(points, dtype=np.float64)
    centered = points - points.mean(axis=0)
    _, _, vectors = np.linalg.svd(centered, full_matrices=False)
    distance = centered @ vectors[-1]
    return float(np.sqrt(np.mean(distance**2)))


def maps(width, height, coefficient, scale):
    a,b=coefficient
    yy, xx = np.mgrid[:height, :width].astype(np.float32)
    center = ((width - 1) / 2, (height - 1) / 2)
    radius = np.hypot(width / 2, height / 2)
    dx, dy = (xx - center[0]) / scale, (yy - center[1]) / scale
    ru = np.hypot(dx, dy) / radius
    rd = ru.copy()
    for _ in range(16):
        rd -= (rd + a * rd**3 + b * rd**5 - ru) / (1 + 3 * a * rd**2 + 5*b*rd**4)
    factor = np.divide(rd, ru, out=np.ones_like(rd), where=ru != 0)
    if (not np.isfinite(rd).all() or np.any(rd < 0)
            or np.max(np.abs(rd + a*rd**3 + b*rd**5 - ru)) > 1e-4
            or np.min(1 + 3*a*rd**2 + 5*b*rd**4) <= 0):
        raise ValueError('Inverse map is not safely invertible; use a better calibration')
    return (center[0] + dx * factor).astype(np.float32), (center[1] + dy * factor).astype(np.float32)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--traces', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    cfg = pc.read(args.traces)
    source = (args.traces.resolve().parent / cfg['frame']).resolve()
    img = cv2.imread(str(source))
    if img is None: raise ValueError('Cannot read calibration frame')
    h, w = img.shape[:2]
    center, radius = np.array([(w-1)/2, (h-1)/2]), np.hypot(w/2, h/2)
    fit = [e for e in cfg['edges'] if e['role'] == 'fit']
    hold = [e for e in cfg['edges'] if e['role'] == 'held_out']
    if len(fit)<2 or not hold or any(len(e['points'])<5 for e in cfg['edges']):
        raise ValueError('Need two fit lines, held-out evidence and >=5 points each')
    for edge in cfg['edges']:
        pts = np.asarray(edge['points'], dtype=float)
        if (pts.ndim != 2 or pts.shape[1] != 2 or not np.isfinite(pts).all()
                or (pts < 0).any() or (pts[:,0] >= w).any() or (pts[:,1] >= h).any()
                or np.linalg.norm(np.ptp(pts, axis=0)) < 20):
            raise ValueError('Traces must contain finite, distinct native-image coordinates')
    def loss(ab):
        a,b=ab;rr=np.linspace(0,1,200)
        if min((1+a*rr+b*rr**2).min(),(1+3*a*rr+5*b*rr**2).min())<.1:
            return 1e8
        return np.mean([residual(transform(e['points'],center,radius,ab))**2 for e in fit])
    result = minimize(loss, [.25,0], method='Nelder-Mead')
    if not result.success or not np.isfinite(result.fun) or result.fun >= 1e7:
        raise ValueError('Calibration did not converge safely')
    a,b = [float(v) for v in result.x]
    # Preserve vertical field with explicit modest peripheral cropping.
    r2=h*h/(w*w+h*h)
    scale = 1 / (1 + a*r2 + b*r2*r2) + .005
    mx,my = maps(w,h,(a,b),scale)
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
        edges.append(dict(name=e['name'],role=e['role'],points=e['points'],
            rms_before_px=residual(points),rms_after_native_px=residual(transform(points,center,radius,(a,b))),
            rms_after_output_px=scale*residual(transform(points,center,radius,(a,b)))))
        cv2.polylines(marked,[np.round(points).astype(np.int32)],False,(0,255,0) if e['role']=='fit' else (0,220,255),3)
    cv2.imwrite(str(output/'traced-frame.png'),marked)
    evidence={'status':'draft','method':'scene-estimated centered two-coefficient residual radial plumb-line fit; not factory intrinsics',
        'equation':'pu=c+(pd-c)*(1+a*r^2+b*r^4), r=||pd-c||/R', 'coefficients':[a,b],'center':center.tolist(),'radius':radius,
        'output_scale':scale,'width':w,'height':h,'camera_mode':cfg['camera_mode'],'source_frame':cfg['frame'],'trace_file':{'path':str(args.traces),'sha256':pc.sha(args.traces)},
        'edges':edges,'maps':{'path':str(output/'maps.npz'),'sha256':pc.sha(output/'maps.npz')},
        'valid_sampling_fraction':float(np.mean((mx>=0)&(mx<=w-1)&(my>=0)&(my<=h-1))),
        'source_sampling_bbox':[float(mx.min()),float(my.min()),float(mx.max()),float(my.max())],
        'checks':{'held_out_edges':False,'coverage':False,'people_at_edges':False,'motion_review':False}}
    pc.atomic(output/'fit-evidence.json',evidence)
    print(json.dumps(evidence,indent=2))


if __name__=='__main__':main()
