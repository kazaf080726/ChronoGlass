from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, time

import pytest

from chronoglass.core.launcher import LaunchResult
from chronoglass.core.models import AppConfig, Task
from chronoglass.core.scheduler import Scheduler
from chronoglass.core.state_store import StateStore


def make_task(**kwargs) -> Task:
    values = dict(
        name="scheduled",
        path=r"C:\Windows\notepad.exe",
        at=time(10, 0, 0),
        weekdays={0},
        repeat="weekly",
        advance_seconds=0,
        grace_seconds=300,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 12, 31),
    )
    values.update(kwargs)
    return Task(**values)


class Fixture:
    def __init__(self, task: Task | None = None, *, paused: bool = False, launcher_ok: bool = True):
        self.config = AppConfig(tasks=[task] if task else [], paused=paused)
        self.launched: list[str] = []
        self.notifications: list[tuple[str, str, str]] = []
        self.fired: list[tuple] = []
        self.handled: list[str] = []
        self.launcher_ok = launcher_ok
        self.now = datetime(2026, 11, 9, 10, 0, 0)

    def clock(self) -> datetime:
        return self.now

    def launcher(self, path: str) -> LaunchResult:
        self.launched.append(path)
        return LaunchResult(self.launcher_ok, "opened" if self.launcher_ok else "boom")

    def make_scheduler(self, tmp_path) -> Scheduler:
        scheduler = Scheduler(
            lambda: self.config,
            StateStore(tmp_path),
            launcher=self.launcher,
            clock=self.clock,
            on_task_changed=lambda task, reason: None,
        )
        scheduler.notification.connect(lambda *args: self.notifications.append(args))
        scheduler.fired.connect(lambda *args: self.fired.append(args))
        scheduler.handled.connect(lambda task_id: self.handled.append(task_id))
        return scheduler


@pytest.fixture
def noop():
    return None


def test_due_task_fires_once(qapp, tmp_path):
    fixture = Fixture(make_task())
    scheduler = fixture.make_scheduler(tmp_path)
    fixture.now = datetime(2026, 11, 9, 10, 0, 1)
    scheduler.process_at(fixture.now)
    assert fixture.launched == [r"C:\Windows\notepad.exe"]
    assert len(fixture.fired) == 1 and fixture.fired[0][2] is True
    scheduler.process_at(fixture.now + timedelta(seconds=3))
    assert len(fixture.launched) == 1


def test_within_grace_fires_after_sleep(qapp, tmp_path):
    fixture = Fixture(make_task(grace_seconds=300))
    scheduler = fixture.make_scheduler(tmp_path)
    fixture.now = datetime(2026, 11, 9, 10, 3, 0)
    scheduler.process_at(fixture.now)
    assert fixture.launched, "a 3-minute-late occurrence should replay inside 5-minute grace"


def test_beyond_grace_skips_and_notifies(qapp, tmp_path):
    fixture = Fixture(make_task(grace_seconds=300))
    scheduler = fixture.make_scheduler(tmp_path)
    fixture.now = datetime(2026, 11, 9, 10, 5, 1)
    scheduler.process_at(fixture.now)
    assert fixture.launched == []
    assert any("错过" in item[0] for item in fixture.notifications)
    assert len(fixture.handled) == 1


def test_missing_file_notifies_and_does_not_launch(qapp, tmp_path):
    task = make_task(path=str(tmp_path / "does-not-exist.mp4"))
    fixture = Fixture(task)
    scheduler = fixture.make_scheduler(tmp_path)
    fixture.now = datetime(2026, 11, 9, 10, 0, 0)
    scheduler.process_at(fixture.now)
    assert fixture.launched == []
    assert any("文件缺失" in item[0] for item in fixture.notifications)
    assert fixture.fired and fixture.fired[0][2] is False


def test_thirty_second_dedupe(qapp, tmp_path):
    fixture = Fixture(make_task())
    scheduler = fixture.make_scheduler(tmp_path)
    fixture.now = datetime(2026, 11, 9, 10, 0, 1)
    scheduler.process_at(fixture.now)
    assert len(fixture.launched) == 1
    # Pretend a new occurrence became due 10s later and was not already in the
    # processed set; the 30s attempt guard must still block it.
    scheduler.state.processed.clear()
    fixture.now = datetime(2026, 11, 9, 10, 0, 10)
    scheduler.process_at(fixture.now)
    assert len(fixture.launched) == 1


def test_paused_marks_due_and_resume_does_not_replay(qapp, tmp_path):
    fixture = Fixture(make_task(), paused=True)
    fixture.config.paused_since = datetime(2026, 11, 9, 9, 0).isoformat()
    scheduler = fixture.make_scheduler(tmp_path)
    fixture.now = datetime(2026, 11, 9, 10, 0, 1)
    scheduler.process_at(fixture.now)
    assert fixture.launched == []
    fixture.config.paused = False
    fixture.config.paused_since = None
    scheduler.process_at(fixture.now + timedelta(seconds=1))
    assert fixture.launched == []


def test_skip_next_consumes_flag(qapp, tmp_path):
    fixture = Fixture(make_task(skip_next=True))
    persisted: list[str] = []
    scheduler = Scheduler(
        lambda: fixture.config,
        StateStore(tmp_path),
        launcher=fixture.launcher,
        clock=fixture.clock,
        on_task_changed=lambda task, reason: persisted.append(reason),
    )
    fixture.now = datetime(2026, 11, 9, 10, 0, 1)
    scheduler.process_at(fixture.now)
    assert fixture.launched == []
    assert fixture.config.tasks[0].skip_next is False
    assert persisted == ["skip consumed"]


def test_advance_triggers_early(qapp, tmp_path):
    fixture = Fixture(make_task(at=time(10, 5), advance_seconds=300))
    scheduler = fixture.make_scheduler(tmp_path)
    fixture.now = datetime(2026, 11, 9, 10, 0, 0)
    scheduler.process_at(fixture.now)
    assert len(fixture.launched) == 1


def test_launch_failure_notifies(qapp, tmp_path):
    fixture = Fixture(make_task(), launcher_ok=False)
    scheduler = fixture.make_scheduler(tmp_path)
    fixture.now = datetime(2026, 11, 9, 10, 0, 1)
    scheduler.process_at(fixture.now)
    assert fixture.fired and fixture.fired[0][2] is False
    assert any("打开失败" in item[0] for item in fixture.notifications)


def test_log_contains_planned_actual_result(qapp, tmp_path, caplog):
    fixture = Fixture(make_task())
    scheduler = fixture.make_scheduler(tmp_path)
    fixture.now = datetime(2026, 11, 9, 10, 0, 1)
    with caplog.at_level(logging.INFO, logger="chronoglass.core.scheduler"):
        scheduler.process_at(fixture.now)
    text = caplog.text
    assert "scheduled=" in text
    assert "trigger=" in text
    assert "actual=" in text
    assert "result=opened" in text
