"""Logging setup with daily rotation and a developer console stream."""

from __future__ import annotations

import logging
import sys
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path


def build_file_handler(
    log_dir: Path,
    *,
    when: str = "midnight",
    interval: int = 1,
    backup_count: int = 30,
) -> TimedRotatingFileHandler:
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = TimedRotatingFileHandler(
        log_dir / "chronoglass.log",
        when=when,
        interval=interval,
        backupCount=backup_count,
        encoding="utf-8",
        delay=False,
    )
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    return handler


def setup_logging(log_dir: Path, *, console: bool = True) -> Path:
    log_dir = Path(log_dir)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    # Avoid stacking handlers if the application is started twice in one
    # process during tests.
    for handler in list(root.handlers):
        if getattr(handler, "_chronoglass_owned", False):
            root.removeHandler(handler)
            handler.close()
    file_handler = build_file_handler(log_dir)
    file_handler._chronoglass_owned = True  # type: ignore[attr-defined]
    root.addHandler(file_handler)
    if console and sys.stderr is not None:
        stream = logging.StreamHandler()
        stream.setLevel(logging.INFO)
        stream.setFormatter(logging.Formatter("%(levelname)-8s | %(name)s | %(message)s"))
        stream._chronoglass_owned = True  # type: ignore[attr-defined]
        root.addHandler(stream)
    logging.captureWarnings(True)
    return log_dir / "chronoglass.log"
