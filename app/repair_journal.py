"""Incremental replay of the original journal. Preserve damaged rows as evidence."""
import json
import math
import os
import threading
from functools import lru_cache

_lock = threading.RLock()
DAY = 86400


@lru_cache(maxsize=8)
def _state(path):
    return {}


def append(path, row):
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a+b') as out:
            prefix = b''
            if out.tell():
                out.seek(-1, os.SEEK_END)
                if out.read(1) != b'\n':
                    prefix = b'\n'
            out.write(prefix + json.dumps(row, ensure_ascii=True).encode() + b'\n')
            out.flush()
            os.fsync(out.fileno())


def _damage(path, offset, now):
    # A new damaged row starts a finite hold. Re-reading it never extends it.
    marker = path.with_name(path.name + '.damage-' + str(offset))
    try:
        with marker.open('x') as out:
            out.write(str(now))
    except FileExistsError:
        pass
    try:
        stamp = float(marker.read_text())
        if math.isfinite(stamp):
            return stamp
    except ValueError:
        pass
    return marker.stat().st_mtime


def reason(path, related, now):
    with _lock:
        state = _state(path)
        try:
            stat = path.stat()
        except FileNotFoundError:
            state.clear()
            return ''
        signature = (stat.st_dev, stat.st_ino)
        if (state.get('signature') != signature or stat.st_size < state['offset']
                or (stat.st_size == state['offset'] and stat.st_mtime_ns != state['mtime'])):
            state.clear()
            state.update(signature=signature, offset=0, holds={}, cancelled=set(), damage=0, mtime=0)
        if stat.st_size > state['offset']:
            with path.open('rb') as stream:
                stream.seek(state['offset'])
                while line := stream.readline():
                    if not line.strip():
                        state['offset'] = stream.tell()
                        continue
                    try:
                        row = json.loads(line)
                        cid, event, stamp = row['command'], row['event'], float(row['time'])
                        if not isinstance(cid, str) or not isinstance(event, str) or not math.isfinite(stamp):
                            raise ValueError()
                        if event in ('started', 'failed', 'unconfirmed', 'check_cancelled'):
                            state['holds'][cid] = stamp
                            state['cancelled'].discard(cid)
                            if event == 'check_cancelled':
                                state['cancelled'].add(cid)
                        elif event in ('verified', 'exit_only', 'prerequisite_only') or (
                                event == 'rechecked' and cid in state['cancelled']):
                            state['holds'].pop(cid, None)
                            state['cancelled'].discard(cid)
                    except (ValueError, KeyError, TypeError, OverflowError):
                        state['damage'] = max(state['damage'], _damage(path, state['offset'], now))
                    state['offset'] = stream.tell()
        state['mtime'] = stat.st_mtime_ns
        if state['damage'] and state['damage'] > now - DAY:
            return 'Journal beschädigt · Schutzpause ab Erkennung / Damaged log · 24 h from detection'
        if any(state['holds'].get(cid, -math.inf) > now - DAY for cid in related & state['cancelled']):
            return 'Nachprüfung offen · Nur prüfen / Verification pending · Check only'
        if any(state['holds'].get(cid, -math.inf) > now - DAY for cid in related):
            return 'Fehlversuch oder ungeklärtes Ergebnis innerhalb von 24 h / Retry locked for 24 h'
        return ''
