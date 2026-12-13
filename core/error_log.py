"""Local, bounded diagnostics. Never format exception messages or frame locals."""
import logging
import os
import sys
import threading
from collections import OrderedDict
from logging.handlers import RotatingFileHandler
from pathlib import Path
from time import monotonic

MAX_BYTES = 1024 * 1024
BACKUPS = 3
_INTERVAL = 60
_recent = OrderedDict()
_lock = threading.Lock()
_log = logging.getLogger("pc_optimizer.diagnostics")
_log.propagate = False
_log.setLevel(logging.ERROR)


def log_directory():
    base = os.getenv("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / "AppData" / "Local") / "PCOptimizer" / "Logs"


class _LocalHandler(RotatingFileHandler):
    def handleError(self, record):
        # A locked file or full disk must not interrupt the original error handler.
        return


def _record(kind, trace, origin):
    if not _log.handlers or kind is None or not issubclass(kind, Exception):
        return
    try:
        frames = []
        while trace is not None:
            frame = trace.tb_frame
            module = frame.f_globals.get("__name__", "")
            if module in ("main", "__main__") or module.startswith(("ui.", "core.")):
                frames.append(f"{module}.{frame.f_code.co_name}:{trace.tb_lineno}")
            trace = trace.tb_next
        signature = (origin, kind.__name__, " > ".join(frames[-6:]) or "external")
        now = monotonic()
        with _lock:
            last, count = _recent.get(signature, (float("-inf"), 0))
            if now - last < _INTERVAL:
                _recent[signature] = (last, count + 1)
                return
            _recent[signature] = (now, 0)
            _recent.move_to_end(signature)
            if len(_recent) > 256:
                _recent.popitem(last=False)
        _log.error("%s | %s | %s | skipped=%d", *signature, count)
    except Exception:
        # Diagnostics must never replace the exception being handled.
        return


def log_error():
    """Record the active exception inside an except block."""
    kind, _, trace = sys.exc_info()
    _record(kind, trace, "handled")


def install_logging():
    if _log.handlers:
        return True
    try:
        folder = log_directory()
        folder.mkdir(parents=True, exist_ok=True)
        handler = _LocalHandler(folder / "errors.log", maxBytes=MAX_BYTES,
                                backupCount=BACKUPS, encoding="utf-8")
    except (OSError, RuntimeError):
        return False
    handler.setFormatter(logging.Formatter("%(asctime)s | %(message)s"))
    _log.addHandler(handler)
    previous = sys.excepthook
    previous_thread = threading.excepthook

    def on_exception(kind, value, trace):
        _record(kind, trace, "unhandled")
        previous(kind, value, trace)

    def on_thread_error(args):
        _record(args.exc_type, args.exc_traceback, "thread")
        previous_thread(args)

    sys.excepthook = on_exception
    threading.excepthook = on_thread_error
    return True
