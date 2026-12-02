"""Demo data for the old P0-A visual checks.

The real application now loads persisted tasks from ``core.config_store``.
This module remains for the visual smoke/evidence scripts so they can render a
populated dashboard without touching the user's real config.
"""

from __future__ import annotations

from datetime import datetime, time, timedelta

from ..core.models import WEEKDAY_LABELS, WEEKDAY_SHORT, Task

__all__ = [
    "Task",
    "WEEKDAY_LABELS",
    "WEEKDAY_SHORT",
    "mock_tasks",
    "task_status",
    "format_countdown",
]


def mock_tasks(now: datetime | None = None) -> list[Task]:
    now = now or datetime.now()
    soon = now + timedelta(minutes=12, seconds=36)
    today = now.date()
    morning = Task(
        name="项目汇报 · Q4 路线图",
        path=r"D:\Presentations\Q4-产品路线图.pptx",
        at=soon.time().replace(microsecond=0),
        weekdays={today.weekday()},
        repeat="weekly",
        advance_seconds=30,
        grace_seconds=300,
        start_date=today - timedelta(days=30),
        end_date=today + timedelta(days=200),
        priority=2,
    )
    english = Task(
        name="英语听力 · 每日精听",
        path=r"D:\Media\English\daily-listening.mp3",
        at=time(7, 30, 0),
        weekdays={0, 1, 2, 3, 4},
        repeat="weekly",
        advance_seconds=0,
        grace_seconds=180,
        start_date=today - timedelta(days=90),
        end_date=today + timedelta(days=275),
        enabled=False,
        priority=1,
    )
    movie = Task(
        name="电影之夜 · 星际穿越",
        path=r"D:\Movies\Interstellar.2014.mkv",
        at=time(21, 0, 0),
        weekdays={4},
        repeat="weekly",
        advance_seconds=60,
        grace_seconds=600,
        start_date=today,
        end_date=today + timedelta(days=365),
        skip_next=True,
        priority=0,
    )
    training = Task(
        name="产品培训 · 新人入职",
        path=r"D:\Training\onboarding-2026.mp4",
        at=time(14, 0, 0),
        weekdays={1},
        repeat="weekly",
        advance_seconds=120,
        grace_seconds=900,
        start_date=today - timedelta(days=7),
        end_date=today + timedelta(days=180),
        priority=1,
    )
    return [morning, english, movie, training]


def task_status(task: Task, now: datetime | None = None) -> tuple[str, str]:
    now = now or datetime.now()
    if not task.enabled:
        return "faint", "已暂停"
    if task.skip_next:
        return "warning", "跳过下一次"
    if not task.file_exists:
        return "danger", "文件缺失"
    next_time = task.next_trigger(now)
    if next_time is not None and (next_time - now) <= timedelta(minutes=30):
        return "accent", "即将触发"
    return "success", "已启用"


def format_countdown(target: datetime | None, now: datetime | None = None) -> str:
    if target is None:
        return "--:--"
    now = now or datetime.now()
    seconds = max(0, int((target - now).total_seconds()))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"
