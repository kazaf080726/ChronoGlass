"""The P0 scheduling engine.

The engine is deliberately a small state machine driven by wall-clock time.
It can be tested synchronously with ``process_at`` and is driven by a QTimer in
the real application.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Callable

from PySide6.QtCore import QObject, QTimer, Qt, Signal

from .launcher import LaunchResult, open_with_default, validate_target
from .models import Task
from .occurrences import (
    Occurrence,
    first_upcoming,
    latest_due_occurrence,
    upcoming_occurrence,
    within_grace,
)
from .state_store import StateStore

logger = logging.getLogger(__name__)
DEDUPE_SECONDS = 30


class Scheduler(QObject):
    fired = Signal(str, str, bool, str)  # task_id, occurrence_key, ok, message
    handled = Signal(str)  # task_id whose occurrence state changed
    next_changed = Signal(object)  # datetime | None
    notification = Signal(str, str, str)  # title, message, tone
    state_changed = Signal()

    def __init__(
        self,
        get_config: Callable[[], object],
        state_store: StateStore,
        *,
        launcher: Callable[[str], LaunchResult] = open_with_default,
        runner: Callable[[Task], LaunchResult] | None = None,
        clock: Callable[[], datetime] = datetime.now,
        on_task_changed: Callable[[Task, str], None] | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._get_config = get_config
        self.state = state_store
        self.launcher = launcher
        self.runner = runner
        self.clock = clock
        self.on_task_changed = on_task_changed
        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self.tick)
        self._start_timer = QTimer(self)
        self._start_timer.setSingleShot(True)
        self._start_timer.timeout.connect(self._start_now)
        self._last_next: datetime | None = None
        self._running = False
        self._started = False

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self, delay_seconds: int = 0) -> None:
        if self._running or self._started:
            return
        delay_seconds = max(0, int(delay_seconds))
        self._started = True
        if delay_seconds:
            logger.info("Scheduler delayed for %s seconds (autostart)", delay_seconds)
            self._start_timer.start(delay_seconds * 1000)
        else:
            self._start_now()

    def _start_now(self) -> None:
        if self._running:
            return
        self._running = True
        logger.info("Scheduler started")
        self._timer.start()
        self.tick()

    def stop(self) -> None:
        self._start_timer.stop()
        self._timer.stop()
        if self._running:
            logger.info("Scheduler stopped")
        self._running = False

    def is_running(self) -> bool:
        return self._running

    # ------------------------------------------------------------------
    # Tick / evaluate
    # ------------------------------------------------------------------

    def tick(self) -> None:
        self.process_at(self.clock())

    def process_at(self, now: datetime) -> list[Occurrence]:
        """Evaluate all tasks at a supplied time; return occurrences handled."""
        config = self._get_config()
        now = now.replace(microsecond=0)
        handled: list[Occurrence] = []
        ready: list[tuple[Task, Occurrence]] = []
        for task in list(getattr(config, "tasks", [])):
            if not task.enabled:
                continue
            occurrence = latest_due_occurrence(task, now)
            if occurrence is None or occurrence.trigger > now:
                continue
            if self.state.is_processed(occurrence.key):
                continue
            if getattr(config, "paused", False):
                if config.paused_since:
                    try:
                        paused_since = datetime.fromisoformat(config.paused_since)
                    except ValueError:
                        paused_since = None
                    if paused_since is not None and occurrence.trigger < paused_since:
                        continue
                self._handle_paused(task, occurrence, now)
                handled.append(occurrence)
                continue
            if task.skip_next:
                self._handle_skip_next(task, occurrence, now)
                handled.append(occurrence)
                continue
            if not within_grace(task, occurrence, now):
                self._handle_missed(task, occurrence, now)
                handled.append(occurrence)
                continue
            age = self.state.seconds_since_attempt(task.id, now)
            if age is not None and age < DEDUPE_SECONDS:
                self._record(task, occurrence, now, "dedupe_30s", f"attempted {age:.1f}s ago")
                self._log(task, occurrence, now, "dedupe_30s", f"attempted {age:.1f}s ago")
                self.handled.emit(task.id)
                handled.append(occurrence)
                continue
            ready.append((task, occurrence))

        if ready:
            ready.sort(key=lambda pair: (-int(pair[0].priority), pair[1].trigger, pair[0].at, pair[0].name))
            conflict_mode = str(getattr(config, "conflict_mode", "queue"))
            if conflict_mode == "priority" and len(ready) > 1:
                winner_task, winner_occurrence = ready[0]
                for task, occurrence in ready[1:]:
                    self._handle_conflict_skipped(task, occurrence, now, winner_task)
                    handled.append(occurrence)
                ready = [(winner_task, winner_occurrence)]
            for task, occurrence in ready:
                self._fire(task, occurrence, now)
                handled.append(occurrence)
        self._emit_next(now)
        return handled

    # ------------------------------------------------------------------
    # Handling paths
    # ------------------------------------------------------------------

    def _record(self, task: Task, occurrence: Occurrence, now: datetime, reason: str, error: str = "") -> None:
        self.state.mark_processed(occurrence.key, task.id, reason, now)

    def _log(self, task: Task, occurrence: Occurrence, now: datetime, result: str, error: str = "") -> None:
        logger.info(
            "TASK id=%s name=%r scheduled=%s trigger=%s actual=%s result=%s error=%r",
            task.id,
            task.name,
            occurrence.planned_iso,
            occurrence.trigger_iso,
            now.isoformat(timespec="seconds"),
            result,
            error,
        )

    def _handle_paused(self, task: Task, occurrence: Occurrence, now: datetime) -> None:
        self._record(task, occurrence, now, "paused")
        self._log(task, occurrence, now, "paused")
        self.handled.emit(task.id)

    def _handle_skip_next(self, task: Task, occurrence: Occurrence, now: datetime) -> None:
        self._record(task, occurrence, now, "skip_next")
        self._log(task, occurrence, now, "skip_next")
        task.skip_next = False
        if self.on_task_changed is not None:
            try:
                self.on_task_changed(task, "skip consumed")
            except Exception:
                logger.exception("Could not persist consumed skip_next")
        self.notification.emit("已跳过下一次", f"{task.name} 准备执行时已按设置跳过。", "warning")
        self.handled.emit(task.id)
        self.state_changed.emit()

    def _handle_missed(self, task: Task, occurrence: Occurrence, now: datetime) -> None:
        self._record(task, occurrence, now, "missed_grace")
        self._log(task, occurrence, now, "missed_grace", "outside grace window")
        self.notification.emit(
            "错过触发窗口",
            f"{task.name}：计划 {occurrence.trigger:%H:%M:%S}，已超过 {task.grace_seconds // 60} 分钟宽限。",
            "warning",
        )
        self.handled.emit(task.id)

    def _handle_conflict_skipped(
        self, task: Task, occurrence: Occurrence, now: datetime, winner: Task
    ) -> None:
        reason = f"只执行优先级最高：{winner.name} (P{winner.priority})"
        self._record(task, occurrence, now, "conflict_skipped", reason)
        self._log(task, occurrence, now, "conflict_skipped", reason)
        self.notification.emit(
            "冲突任务已跳过",
            f"{task.name} 与更高优先级任务同时到点，本次只执行 {winner.name}。",
            "warning",
        )
        self.handled.emit(task.id)

    def _fire(self, task: Task, occurrence: Occurrence, now: datetime) -> None:
        paths = task.all_paths()
        for path in paths:
            ok, error = validate_target(path)
            if ok:
                continue
            self._record(task, occurrence, now, "missing_file", error)
            self.state.note_attempt(task.id, now)
            self._log(task, occurrence, now, "missing_file", error)
            self.notification.emit(
                "文件缺失，未能打开",
                f"{task.name}\n{path}\n{error}",
                "danger",
            )
            self.fired.emit(task.id, occurrence.key, False, error)
            self.handled.emit(task.id)
            return

        if self.runner is not None:
            result = self.runner(task)
        else:
            result = self._default_runner(task)
        result_kind = result.kind if result.ok else "open_failed"
        self._record(task, occurrence, now, result_kind, result.message)
        self.state.note_attempt(task.id, now)
        self._log(task, occurrence, now, result_kind, result.message)
        if not result.ok:
            self.notification.emit(
                "打开失败",
                f"{task.name}\n{result.message}",
                "danger",
            )
        self.fired.emit(task.id, occurrence.key, result.ok, result.message)
        self.handled.emit(task.id)

    def _default_runner(self, task: Task) -> LaunchResult:
        paths = task.all_paths()
        for path in paths:
            result = self.launcher(path)
            if not result.ok:
                return result
        message = f"已打开 {len(paths)} 个文件" if len(paths) > 1 else "已交给 Windows 默认关联程序"
        return LaunchResult(True, message, "opened")

    # ------------------------------------------------------------------
    # UI integration
    # ------------------------------------------------------------------

    def next_occurrence(self, now: datetime | None = None) -> Occurrence | None:
        config = self._get_config()
        return first_upcoming(getattr(config, "tasks", []), now or self.clock())

    def _emit_next(self, now: datetime) -> None:
        occurrence = self.next_occurrence(now)
        value = occurrence.trigger if occurrence else None
        if value != self._last_next:
            self._last_next = value
            self.next_changed.emit(value)

    def manual_test_path(self, path: str, *, label: str = "") -> tuple[bool, str]:
        """Immediate test-open for a path, without claiming a scheduled occurrence."""
        ok, error = validate_target(path)
        if not ok:
            logger.info("MANUAL TEST path=%r label=%r result=missing_file error=%r", path, label, error)
            return False, error
        result = self.launcher(path)
        logger.info(
            "MANUAL TEST path=%r label=%r actual=%s result=%s error=%r",
            path,
            label,
            self.clock().isoformat(timespec="seconds"),
            "opened" if result.ok else "open_failed",
            result.message,
        )
        return result.ok, result.message

    def manual_test(self, task: Task) -> tuple[bool, str]:
        """Immediate test; deliberately does not mark a scheduled occurrence."""
        for path in task.all_paths():
            ok, error = validate_target(path)
            if not ok:
                logger.info("MANUAL TEST id=%s path=%r result=missing_file error=%r", task.id, path, error)
                return False, error
        if self.runner is not None:
            result = self.runner(task)
        else:
            result = self._default_runner(task)
        logger.info(
            "MANUAL TEST id=%s name=%r result=%s error=%r",
            task.id,
            task.name,
            result.kind if result.ok else "open_failed",
            result.message,
        )
        return result.ok, result.message
