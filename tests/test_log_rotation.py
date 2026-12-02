from __future__ import annotations

import logging
import time

from chronoglass.core.log_setup import build_file_handler


def test_log_rotation_and_content(tmp_path):
    handler = build_file_handler(tmp_path, when="S", interval=1, backup_count=3)
    logger = logging.getLogger("chronoglass.test.rotation")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(handler)
    try:
        logger.info("first line scheduled=2026-11-09T10:00:00 trigger=2026-11-09T10:00:00 result=opened")
        handler.flush()
        handler.doRollover()
        logger.info("second line result=missing_file error=not found")
        handler.flush()
        assert (tmp_path / "chronoglass.log").exists()
        rotated = list(tmp_path.glob("chronoglass.log.*"))
        assert rotated, "TimedRotatingFileHandler did not create a rotated file"
        assert "scheduled=" in rotated[0].read_text(encoding="utf-8", errors="replace")
        current = (tmp_path / "chronoglass.log").read_text(encoding="utf-8")
        assert "second line" in current
    finally:
        logger.removeHandler(handler)
        handler.close()
