"""Launch a file through its Windows default association."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LaunchResult:
    ok: bool
    message: str
    kind: str = "opened"


def validate_target(path: str | Path) -> tuple[bool, str]:
    if not path:
        return False, "文件路径为空"
    target = Path(path)
    try:
        if not target.exists():
            return False, "文件不存在"
        if not target.is_file():
            return False, "路径不是文件"
    except OSError as exc:
        return False, f"无法访问文件: {exc}"
    return True, ""


def open_with_default(path: str | Path) -> LaunchResult:
    ok, reason = validate_target(path)
    if not ok:
        return LaunchResult(False, reason)
    try:
        # The shell association is exactly what the user sees when double-
        # clicking the file.  We do not decode or own the media window.
        os.startfile(str(Path(path)), "open")  # type: ignore[attr-defined]
        logger.info("Opened with default association: %s", path)
        return LaunchResult(True, "已交给 Windows 默认关联程序")
    except OSError as exc:
        logger.exception("Default association failed for %s", path)
        return LaunchResult(False, f"打开失败: {exc}")
    except Exception as exc:
        logger.exception("Unexpected open failure for %s", path)
        return LaunchResult(False, f"打开失败: {exc}")
