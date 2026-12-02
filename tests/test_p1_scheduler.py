from __future__ import annotations

from datetime import date, datetime, time

import pytest

from chronoglass.core.launcher import LaunchResult
from chronoglass.core.models import AppConfig, Task
from chronoglass.core.occurrences import latest_due_occurrence
from chronoglass.core.scheduler import Scheduler
from chronoglass.core.state_store import StateStore


def make_task(path: str, *, name: str, priority: int = 0, files: list[str] | None = None) -> Task:
    return Task(
        name=name,
        path=path,
        files=files or [],
        at=time(10, 0),
        weekdays={0},
        repeat="weekly",
        grace_seconds=300,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 12, 31),
        priority=priority,
    )


class LaunchSpy:
    def __init__(self) -> None:
        self.paths: list[str] = []

    def __call__(self, path: str) -> LaunchResult:
        self.paths.append(path)
        return LaunchResult(True, "opened", "opened")


def make_scheduler(tmp_path, config: AppConfig, spy: LaunchSpy) -> Scheduler:
    return Scheduler(
        lambda: config,
        StateStore(tmp_path),
        launcher=spy,
        clock=lambda: datetime(2026, 11, 9, 10, 0, 1),
    )


def test_priority_mode_executes_only_highest(qapp, tmp_path):
    low_file = tmp_path / "low.txt"
    high_file = tmp_path / "high.txt"
    low_file.write_text("low", encoding="utf-8")
    high_file.write_text("high", encoding="utf-8")
    low = make_task(str(low_file), name="low", priority=1)
    high = make_task(str(high_file), name="high", priority=9)
    config = AppConfig(tasks=[low, high], conflict_mode="priority")
    errors: list[tuple] = []
    spy = LaunchSpy()
    scheduler = make_scheduler(tmp_path, config, spy)
    scheduler.notification.connect(lambda *args: errors.append(args))
    now = datetime(2026, 11, 9, 10, 0, 1)
    scheduler.process_at(now)
    assert spy.paths == [str(high_file)]
    low_occurrence = latest_due_occurrence(low, now)
    assert low_occurrence is not None
    assert scheduler.state.is_processed(low_occurrence.key)
    # The skipped task's occurrence is consumed and logged, not retried.
    scheduler.process_at(now)
    assert spy.paths == [str(high_file)]
    assert any("冲突任务已跳过" in item[0] for item in errors)


def test_queue_mode_executes_both_in_priority_order(qapp, tmp_path):
    one = tmp_path / "one.txt"
    two = tmp_path / "two.txt"
    one.write_text("one", encoding="utf-8")
    two.write_text("two", encoding="utf-8")
    low = make_task(str(one), name="low", priority=1)
    high = make_task(str(two), name="high", priority=8)
    config = AppConfig(tasks=[low, high], conflict_mode="queue")
    spy = LaunchSpy()
    scheduler = make_scheduler(tmp_path, config, spy)
    scheduler.process_at(datetime(2026, 11, 9, 10, 0, 1))
    assert spy.paths == [str(two), str(one)]


def test_playlist_missing_file_aborts_before_launch(qapp, tmp_path):
    existing = tmp_path / "existing.txt"
    missing = tmp_path / "missing.mp4"
    existing.write_text("x", encoding="utf-8")
    task = make_task(str(existing), name="playlist", files=[str(existing), str(missing)])
    config = AppConfig(tasks=[task])
    spy = LaunchSpy()
    scheduler = make_scheduler(tmp_path, config, spy)
    messages: list[tuple] = []
    scheduler.notification.connect(lambda *args: messages.append(args))
    scheduler.process_at(datetime(2026, 11, 9, 10, 0, 1))
    assert spy.paths == []
    assert any("文件缺失" in item[0] for item in messages)


def test_playlist_default_runner_opens_every_file(qapp, tmp_path):
    one = tmp_path / "one.txt"
    two = tmp_path / "two.txt"
    one.write_text("one", encoding="utf-8")
    two.write_text("two", encoding="utf-8")
    task = make_task(str(one), name="playlist", files=[str(one), str(two)])
    config = AppConfig(tasks=[task])
    spy = LaunchSpy()
    scheduler = make_scheduler(tmp_path, config, spy)
    scheduler.process_at(datetime(2026, 11, 9, 10, 0, 1))
    assert spy.paths == [str(one), str(two)]
