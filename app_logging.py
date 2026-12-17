"""
Logging setup for Battery Reminder App.

The app normally runs under pythonw.exe, which has no console, so print() output and
uncaught exceptions would vanish. Everything is written to a rotating log file instead:
    <app folder>/logs/battery_reminder.log   (max ~1 MB x 3 files)
When a console is attached (--console / --debug), messages are echoed there too.
"""

import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler

from app_paths import DATA_DIR

LOG_DIR = os.path.join(DATA_DIR, "logs")
LOG_FILE = os.path.join(LOG_DIR, "battery_reminder.log")
LOG_FORMAT = "%(asctime)s %(levelname)-7s [%(name)s] %(message)s"

_configured = False


def setup_logging(debug: bool = False) -> logging.Logger:
    """Configure root logging once and install hooks that log otherwise-lost crashes."""
    global _configured
    root = logging.getLogger()
    if _configured:
        return root
    _configured = True

    root.setLevel(logging.DEBUG if debug else logging.INFO)
    formatter = logging.Formatter(LOG_FORMAT)

    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        file_handler = RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except OSError:
        pass  # no writable log folder: fall back to console only

    # pythonw has no stderr (sys.stderr is None), so only add a console handler when one exists
    if sys.stderr is not None:
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(formatter)
        root.addHandler(console)

    _install_exception_hooks()
    return root


def _install_exception_hooks():
    def _log_uncaught(exc_type, exc, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        logging.getLogger("crash").critical("Uncaught exception", exc_info=(exc_type, exc, tb))

    def _log_thread_crash(args):
        if args.exc_type is SystemExit:
            return
        name = args.thread.name if args.thread else "?"
        logging.getLogger("crash").error(
            "Uncaught exception in thread %s", name,
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback)
        )

    sys.excepthook = _log_uncaught
    threading.excepthook = _log_thread_crash


def install_tk_exception_hook(tk_root):
    """Log exceptions raised inside Tk callbacks (button commands, after() jobs, events).

    By default Tk prints these to stderr, which does not exist under pythonw.
    """
    def _report(exc_type, exc, tb):
        logging.getLogger("ui").error("Exception in UI callback", exc_info=(exc_type, exc, tb))

    tk_root.report_callback_exception = _report
