"""Synthetic end-to-end calibration, VFR/audio, and wrong-profile rejection test."""
import json
from fractions import Fraction
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import av
import cv2
import numpy as np
from calibrate import fit, maps, transform, residual


def call(*args, success=True, env=None):
    result = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True,
                            env={**os.environ, 'SKILL_EVENTS_DIR': os.devnull, **(env or {})})
    if (result.returncode == 0) != success:
        raise AssertionError(result.stdout + result.stderr)


def main():
    root = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix='fisheye-self-test-') as temp:
        work = Path(temp)
        w, h = 320, 240
        center = np.array([(w-1)/2, (h-1)/2])
        radius = np.hypot(w/2, h/2)
        k = .3
        mx, my = maps(w, h, k, 1)
        edges = []
        for i, y in enumerate([25, 60, 190, 215]):
            xs = np.arange(25, 296, 27)
            points = np.column_stack([mx[y,xs], my[y,xs]])
            assert residual(transform(points, center, radius, k)) < 1e-3
            edges.append({'name': f'synthetic-{i}', 'role': 'held_out' if i == 3 else 'fit', 'points': points.tolist()})
        frame = np.full((h,w,3), 45, np.uint8)
        for edge in edges:
            cv2.polylines(frame, [np.round(edge['points']).astype(np.int32)], False, (180,220,240), 2)
        cv2.imwrite(str(work/'frame.png'), frame)
        (work/'traces.json').write_text(json.dumps({'frame':'frame.png','camera_mode':'synthetic-320x240','edges':edges}))
        call(root/'calibrate.py', '--traces',work/'traces.json','--output',work/'profile')
        evidence = json.loads((work/'profile/fit-evidence.json').read_text())
        assert abs(evidence['coefficient'] - k) < .003
        assert evidence['edges'][-1]['rms_after_native_px'] < .01
        given = work/'given'
        call(root/'calibrate.py','--traces',work/'traces.json','--output',given,'--k',k)
        checked = json.loads((given/'fit-evidence.json').read_text())
        assert checked['coefficient'] == k and all(e['role']=='held_out' and e['rms_after_native_px']<.01 for e in checked['edges'])
        # Tracing by eye is off by a pixel or two. The fit has to stay close to the lens anyway.
        rng = np.random.default_rng(0)
        for _ in range(20):
            noisy = [np.array(e['points']) + rng.normal(0, 1, (len(e['points']), 2)) for e in edges[:3]]
            assert abs(fit(noisy, center, radius) - k) < .12
        # The optional event log: counts only, and nothing at all when its folder is missing.
        events = work/'events'
        events.mkdir()
        call(root/'grid.py',work/'frame.png',work/'logged.png',env={'SKILL_EVENTS_DIR':str(events)})
        call(root/'grid.py',work/'no-such-frame.png',work/'x.png',env={'SKILL_EVENTS_DIR':str(events)},success=False)
        good, bad = [json.loads(line) for line in (events/'fisheye-correction.jsonl').read_text().splitlines()]
        assert good['ok'] and good['op'] == 'grid' and not bad['ok'] and bad['error'] == 'ValueError'
        assert 'frame' not in json.dumps([good, bad])
        call(root/'grid.py',work/'frame.png',work/'unlogged.png',env={'SKILL_EVENTS_DIR':str(work/'nope')})
        assert not (work/'nope').exists()
        source = work/'source.mp4'
        with av.open(str(source),'w') as target:
            video = target.add_stream('libx264',rate=30)
            video.width,video.height,video.pix_fmt = w,h,'yuv420p'
            video.time_base = video.codec_context.time_base = Fraction(1,90000)
            video.options={'bf':'0'}
            audio=target.add_stream('aac',rate=48000)
            audio.layout='mono'
            for i,pts in enumerate([90000,93000,97500,100500,105000,108000]):
                f=av.VideoFrame.from_ndarray(np.roll(frame,i*2,axis=1),format='bgr24')
                f.pts,f.time_base=pts,Fraction(1,90000)
                for packet in video.encode(f): target.mux(packet)
            for packet in video.encode(): target.mux(packet)
            for i in range(12):
                data=(.1*np.sin(2*np.pi*440*(np.arange(1024)+i*1024)/48000)).astype(np.float32)[None,:]
                f=av.AudioFrame.from_ndarray(data,format='fltp',layout='mono')
                f.sample_rate=48000
                f.pts,f.time_base=48000+i*1024,Fraction(1,48000)
                for packet in audio.encode(f):target.mux(packet)
            for packet in audio.encode():target.mux(packet)
        call(root/'video.py','frame',source,work/'extracted.png','--seconds','1.05')
        call(root/'grid.py',work/'extracted.png',work/'grid.png','--crop','20,10,120,90','--zoom','3','--step','20')
        assert cv2.imread(str(work/'grid.png')).shape[:2] == (270, 360)
        call(root/'video.py','render',source,work/'corrected.mp4','--profile',work/'profile',
             '--camera-mode','synthetic-320x240','--reviewed','--bt709-limited-sdr')
        call(root/'video.py','render',source,work/'wrong.mp4','--profile',work/'profile',
             '--camera-mode','wrong-camera','--reviewed','--bt709-limited-sdr',success=False)
        receipt=json.loads((work/'corrected.receipt.json').read_text())
        assert receipt['frames']==6 and receipt['exact_video_pts_match'] and receipt['audio_packets_match']
        # A silent clip must stay silent; empty audio stream lists must not demux video as audio.
        with av.open(str(source)) as src, av.open(str(work/'silent.mp4'),'w') as dst:
            out = dst.add_stream_from_template(src.streams.video[0])
            for packet in src.demux(video=0):
                if packet.dts is not None:
                    packet.stream = out
                    dst.mux(packet)
        call(root/'video.py','render',work/'silent.mp4',work/'silent-corrected.mp4','--profile',work/'profile',
             '--camera-mode','synthetic-320x240','--reviewed','--bt709-limited-sdr')
        with av.open(str(work/'silent-corrected.mp4')) as result:
            assert len(result.streams.audio) == 0
        print('PASS: silent input stays silent.')
        print('PASS: recovered the synthetic lens (also from noisy traces), held-out straightness, inverse maps, frame extraction, coordinate grid, six VFR frames with nonzero start, exact video timestamps, AAC packet/timing preservation, wrong-camera rejection.')


if __name__=='__main__':main()
