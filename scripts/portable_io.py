"""Portable file helpers; no camera service, private paths or network access."""
import hashlib
import json
import os
from pathlib import Path
import time


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def sha(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def guarded(path):
    return Path(path).resolve()


def atomic(path, value):
    path = Path(path)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, indent=2), encoding='utf-8')
    temp.replace(path)


def logged(op, main):
    """Run main(). If the event-log folder exists (README, "Event log"), add one line to it: the
    operation, whether it worked, how long it took and any counts main returned. No names or
    paths, and no way for logging to break the run."""
    started, error, counts = time.monotonic(), '', {}
    try:
        counts = main() or {}
    except SystemExit as e:
        error = 'usage' if e.code else ''
        raise
    except BaseException as e:
        error = type(e).__name__
        raise
    finally:
        try:
            folder = Path(os.environ.get('SKILL_EVENTS_DIR') or Path.home()/'.local/state/skill-events')
            if folder.is_dir():
                event = {'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'skill': 'fisheye-correction',
                         'op': op, 'ok': not error, 'ms': round((time.monotonic() - started) * 1000), **counts}
                if error:
                    event['error'] = error
                with open(folder/'fisheye-correction.jsonl', 'a') as log:
                    log.write(json.dumps(event) + '\n')
        except Exception:
            pass
