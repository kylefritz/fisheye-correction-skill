"""Extract a calibration frame or correct SDR footage; copy audio, preserve PTS."""
import argparse
from fractions import Fraction
from pathlib import Path
import sys
import av
import cv2
import numpy as np
import portable_io as io


def inspect(path):
    with av.open(str(path)) as source:
        video = source.streams.video[0]
        pts = []
        for frame in source.decode(video):
            if frame.pts is None:
                raise ValueError('Missing video timestamp')
            pts.append(Fraction(frame.pts) * frame.time_base)
        if not pts or any(b <= a for a, b in zip(pts, pts[1:])):
            raise ValueError('Empty or non-monotonic video')
        size = [video.width, video.height]
    audio = []
    with av.open(str(path)) as source:
        for stream in source.streams.audio:
            audio.append({'codec': stream.codec_context.name, 'packets': []})
        indices = {s.index: i for i, s in enumerate(source.streams.audio)}
        for packet in (source.demux(source.streams.audio) if audio else []):
            if packet.size and packet.pts is not None:
                audio[indices[packet.stream.index]]['packets'].append(
                    (str(Fraction(packet.pts) * packet.time_base),
                     __import__('hashlib').sha256(bytes(packet)).hexdigest()))
    return pts, size, audio


def render(args):
    profile = io.read(args.profile / 'fit-evidence.json')
    if profile['camera_mode'] != args.camera_mode:
        raise ValueError('Camera/mode token does not match calibration')
    if not args.reviewed:
        raise ValueError('Review calibration images and held-out lines first; then use --reviewed')
    if io.sha(args.profile / 'maps.npz') != profile['maps']['sha256']:
        raise ValueError('Map checksum mismatch')
    with np.load(args.profile / 'maps.npz', allow_pickle=False) as maps:
        mx, my = maps['map_x'], maps['map_y']
    w, h = profile['width'], profile['height']
    if any(m.shape != (h, w) or not np.isfinite(m).all() for m in (mx, my)):
        raise ValueError('Invalid remapping grid')
    if w % 2 or h % 2:
        raise ValueError('H264 4:2:0 output requires even dimensions')
    if args.output.exists() or args.output.with_suffix('.receipt.json').exists():
        raise FileExistsError('Choose a new output filename')
    before, size, audio_before = inspect(args.input)
    if size != [w, h]:
        raise ValueError('Source dimensions do not match calibration')
    temp = args.output.with_name(args.output.stem + '.partial.mp4')
    if temp.exists():
        raise FileExistsError(temp)
    with av.open(str(args.input)) as source, av.open(str(temp), 'w', options={'avoid_negative_ts': 'disabled'}) as target:
        incoming = source.streams.video[0]
        incoming.codec_context.thread_count = 2
        outgoing = target.add_stream('libx264', rate=incoming.average_rate or 30)
        outgoing.width, outgoing.height = w, h
        outgoing.pix_fmt = 'yuv420p'
        outgoing.time_base = incoming.time_base
        outgoing.codec_context.time_base = incoming.time_base
        outgoing.options = {'crf': '14', 'preset': 'veryfast', 'bf': '0', 'x264-params': 'force-cfr=0'}
        for key in ('colorspace', 'color_range', 'color_primaries', 'color_trc'):
            setattr(outgoing.codec_context, key, 1)
        audio_map = {s.index: target.add_stream_from_template(s) for s in source.streams.audio}
        for packet in source.demux([incoming, *source.streams.audio]):
            if packet.stream.index in audio_map:
                if packet.dts is not None:
                    packet.stream = audio_map[packet.stream.index]
                    target.mux(packet)
                continue
            for frame in packet.decode():
                rgb = frame.reformat(format='rgb24', src_colorspace='ITU709', dst_colorspace='ITU709',
                                     src_color_range=1, dst_color_range=2).to_ndarray()
                rgb = cv2.remap(rgb, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT)
                corrected = av.VideoFrame.from_ndarray(rgb, format='rgb24').reformat(
                    format='yuv420p', src_colorspace='ITU709', dst_colorspace='ITU709',
                    src_color_range=2, dst_color_range=1)
                corrected.pts, corrected.time_base = frame.pts, frame.time_base
                corrected.duration = frame.duration
                for key in ('colorspace', 'color_range', 'color_primaries', 'color_trc'):
                    setattr(corrected, key, 1)
                for encoded in outgoing.encode(corrected):
                    target.mux(encoded)
        for encoded in outgoing.encode():
            target.mux(encoded)
    after, output_size, audio_after = inspect(temp)
    if before != after or size != output_size or audio_before != audio_after:
        raise ValueError('Timing, dimensions or audio payload validation failed; partial output retained')
    temp.rename(args.output)
    io.atomic(args.output.with_suffix('.receipt.json'), {
        'source_sha256': io.sha(args.input), 'output_sha256': io.sha(args.output),
        'profile_sha256': io.sha(args.profile / 'fit-evidence.json'),
        'frames': len(after), 'exact_video_pts_match': True, 'audio_packets_match': True,
        'color_contract': 'user-confirmed BT709 limited SDR',
        'visual_motion_review': 'required separately; not proved by technical checks'})
    print(f'Created {args.output} ({len(after)} frames); timing and audio checked')
    return {'frames': len(after)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    extract = sub.add_parser('frame')
    extract.add_argument('input', type=Path)
    extract.add_argument('output', type=Path)
    extract.add_argument('--seconds', type=float, default=0)
    run = sub.add_parser('render')
    run.add_argument('input', type=Path)
    run.add_argument('output', type=Path)
    run.add_argument('--profile', type=Path, required=True)
    run.add_argument('--camera-mode', required=True)
    run.add_argument('--reviewed', action='store_true')
    run.add_argument('--bt709-limited-sdr', action='store_true', required=True,
                     help='Explicitly confirm source color interpretation; HDR unsupported')
    args = p.parse_args()
    if args.command == 'render':
        return render(args)
    else:
        if args.output.exists():
            raise FileExistsError(args.output)
        with av.open(str(args.input)) as source:
            for frame in source.decode(video=0):
                if frame.time >= args.seconds:
                    if not cv2.imwrite(str(args.output), frame.to_ndarray(format='bgr24')):
                        raise IOError('Image write failed')
                    print(f'Extracted native frame at {frame.time:.6f}s')
                    break
            else:
                raise ValueError('Requested time is outside video')


if __name__ == '__main__':
    io.logged(next((c for c in ('frame', 'render') if c in sys.argv[1:2]), 'video'), main)
