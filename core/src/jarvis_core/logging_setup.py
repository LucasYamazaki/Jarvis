"""Logs rotativos, sem segredos."""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler

from .config import Settings

_SECRET_PATTERNS = [
    re.compile(r"(Bearer\s+)[A-Za-z0-9_\-\.]+"),
    re.compile(r"(key=)[A-Za-z0-9_\-]+"),
    re.compile(r"(AIza)[A-Za-z0-9_\-]{20,}"),
]


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        for pat in _SECRET_PATTERNS:
            msg = pat.sub(r"\1***", msg)
        record.msg, record.args = msg, ()
        return True


def setup_logging(settings: Settings, level: int = logging.INFO) -> None:
    settings.ensure_dirs()
    root = logging.getLogger()
    root.setLevel(level)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    file_handler = RotatingFileHandler(
        settings.log_dir / "jarvis.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8"
    )
    stream_handler = logging.StreamHandler()
    for h in (file_handler, stream_handler):
        h.setFormatter(fmt)
        h.addFilter(RedactFilter())
        root.addHandler(h)
