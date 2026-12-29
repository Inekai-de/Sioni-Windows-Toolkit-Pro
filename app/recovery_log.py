"""Log each fallback once per process, without command output or user data."""
import logging
import sys
import threading
from datetime import datetime
from .logging_core import RotatingTextLog

_seen = set()
_lock = threading.Lock()


def note():
    exc = sys.exception()
    frame = sys._getframe(1)
    point = (frame.f_globals.get('__name__'), frame.f_code.co_name, frame.f_lineno, type(exc).__name__)
    del frame
    with _lock:
        if point in _seen:
            return
        _seen.add(point)
        message = f'{datetime.now().isoformat(timespec="seconds")} {point}'
        try:
            from .app_info import LOG_DIR
            if RotatingTextLog(LOG_DIR / 'fallback.log', max_bytes=256000, backups=1).append(message):
                return
        except (ImportError, OSError, RuntimeError, ValueError):
            logging.getLogger(__name__).debug('Log unavailable')
        logging.getLogger(__name__).warning(message)
