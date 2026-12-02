"""Path helpers shared by the prototype and the future fully functional app."""

from __future__ import annotations

from pathlib import Path

from .platform_info import data_root, logs_root, project_root

PROJECT_ROOT = project_root()
DATA_DIR = data_root()
LOGS_DIR = logs_root()
PROTOTYPE_LOG = LOGS_DIR / "prototype.log"


def ensure_directories() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)


def display_path(path: str | Path, max_chars: int = 64) -> str:
    text = str(path)
    if len(text) <= max_chars:
        return text
    keep = max(8, (max_chars - 3) // 2)
    return f"{text[:keep]}...{text[-keep:]}"
