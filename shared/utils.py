"""
shared/utils.py

Small shared helpers: logging setup and time formatting used by both
server console output and the client UI.
"""

import datetime
import logging
import sys


def get_logger(name: str) -> logging.Logger:
    """
    Return a module-level logger configured to print timestamped lines to
    stdout. Using the logging module (instead of bare print()) means log
    level, module name, and formatting are consistent across the whole
    codebase, and can be redirected to a file later without touching
    call sites.
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            fmt="[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
            datefmt="%H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def format_timestamp(unix_ts: float) -> str:
    """Format a unix timestamp (float, from protocol 'ts' field) for UI display."""
    try:
        dt = datetime.datetime.fromtimestamp(unix_ts)
    except (TypeError, ValueError, OSError):
        dt = datetime.datetime.now()
    today = datetime.date.today()
    if dt.date() == today:
        return dt.strftime("%H:%M")
    return dt.strftime("%d %b, %H:%M")


def now_str() -> str:
    return datetime.datetime.now().strftime("%H:%M:%S")
