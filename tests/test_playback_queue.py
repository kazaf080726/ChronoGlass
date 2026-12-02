from __future__ import annotations

from datetime import date, time

from PySide6.QtTest import QTest

from chronoglass.core.launcher import LaunchResult
from chronoglass.core.models import Task
from chronoglass.playback_service import PlaybackService


def make_task(path: str, name: str) -> Task:
    return Task(
        name=name,
        path=path,
        at=time(10, 0),
        weekdays={0},
        repeat="weekly",
        start_date=date(2026, 1, 1),
        end_date=date(2026, 12, 31),
        open_method="default",
    )


def test_default_tasks_queue_instead_of_overlapping(qapp, tmp_path):
    one = tmp_path / "one.txt"
    two = tmp_path / "two.txt"
    one.write_text("one", encoding="utf-8")
    two.write_text("two", encoding="utf-8")
    calls: list[str] = []
    notifications: list[tuple[str, str, str]] = []

    def launcher(path: str) -> LaunchResult:
        calls.append(path)
        return LaunchResult(True, "opened", "opened")

    service = PlaybackService(
        notify=lambda title, message, tone: notifications.append((title, message, tone)),
        launcher=launcher,
    )
    first = service.run_task(make_task(str(one), "one"))
    second = service.run_task(make_task(str(two), "two"))
    assert first.ok and first.kind == "opened"
    assert second.ok and second.kind == "queued"
    QTest.qWait(900)
    assert calls == [str(one), str(two)]
    assert not service.busy
    assert len([item for item in notifications if item[0] == "播放完成"]) == 2
