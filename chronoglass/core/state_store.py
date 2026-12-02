"""Small persistent scheduler state: processed occurrences and last attempts."""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class StateStore:
    """Keeps the scheduler from replaying an occurrence after a restart.

    It is deliberately separate from the user config so a state write never
    creates a user-config backup.
    """

    def __init__(self, data_dir: Path, *, retention_days: int = 21) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / "state.json"
        self.retention_days = max(1, int(retention_days))
        self.processed: dict[str, dict[str, Any]] = {}
        self.last_attempt: dict[str, float] = {}
        self._dirty = False
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                processed = data.get("processed", {})
                if isinstance(processed, dict):
                    self.processed = {str(k): v for k, v in processed.items() if isinstance(v, dict)}
                attempts = data.get("last_attempt", {})
                if isinstance(attempts, dict):
                    self.last_attempt = {
                        str(k): float(v) for k, v in attempts.items() if isinstance(v, (int, float))
                    }
        except Exception:
            logger.exception("State file unreadable; starting with empty scheduler state")
            self.processed = {}
            self.last_attempt = {}
        self.prune()
        self.save()

    def prune(self) -> None:
        cutoff = datetime.now() - timedelta(days=self.retention_days)
        drop: list[str] = []
        for key, entry in self.processed.items():
            try:
                handled = datetime.fromisoformat(str(entry.get("handled_at", "")))
                if handled < cutoff:
                    drop.append(key)
            except Exception:
                drop.append(key)
        for key in drop:
            self.processed.pop(key, None)
        if len(self.processed) > 1200:
            ordered = sorted(
                self.processed.items(),
                key=lambda item: str(item[1].get("handled_at", "")),
                reverse=True,
            )
            self.processed = dict(ordered[:1200])
        attempt_cutoff = datetime.now().timestamp() - 7 * 86400
        self.last_attempt = {k: v for k, v in self.last_attempt.items() if v >= attempt_cutoff}

    def is_processed(self, occurrence_key: str) -> bool:
        return occurrence_key in self.processed

    def mark_processed(
        self,
        occurrence_key: str,
        task_id: str,
        reason: str,
        handled_at: datetime | None = None,
    ) -> None:
        handled_at = handled_at or datetime.now()
        self.processed[occurrence_key] = {
            "task_id": task_id,
            "reason": reason,
            "handled_at": handled_at.isoformat(timespec="seconds"),
        }
        self._dirty = True
        self.save()

    def note_attempt(self, task_id: str, at: datetime | None = None) -> None:
        at = at or datetime.now()
        self.last_attempt[task_id] = at.timestamp()
        self._dirty = True
        self.save()

    def seconds_since_attempt(self, task_id: str, now: datetime | None = None) -> float | None:
        stamp = self.last_attempt.get(task_id)
        if stamp is None:
            return None
        now = now or datetime.now()
        return max(0.0, now.timestamp() - stamp)

    def save(self) -> None:
        try:
            payload = {
                "schema_version": 1,
                "processed": self.processed,
                "last_attempt": self.last_attempt,
            }
            tmp = self.path.with_name(f".{self.path.name}.{os.getpid()}.tmp")
            tmp.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
                newline="\n",
            )
            os.replace(tmp, self.path)
            self._dirty = False
        except Exception:
            logger.exception("Could not save scheduler state")
