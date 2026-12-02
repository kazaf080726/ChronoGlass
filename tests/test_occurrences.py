from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pytest

from chronoglass.core.models import Task
from chronoglass.core.occurrences import (
    first_upcoming,
    latest_due_occurrence,
    next_occurrence,
    upcoming_occurrence,
    within_grace,
)


def make_task(**kwargs) -> Task:
    values = dict(
        name="test",
        path=r"C:\Windows\notepad.exe",
        at=time(10, 0, 0),
        weekdays={0, 1, 2, 3, 4},
        repeat="weekly",
        advance_seconds=0,
        grace_seconds=300,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 12, 31),
    )
    values.update(kwargs)
    return Task(**values)


def test_next_weekday_occurrence():
    # 2026-11-09 is a Monday.
    task = make_task(at=time(9, 30, 0), weekdays={2})  # Wednesday
    now = datetime(2026, 11, 9, 10, 0, 0)
    occurrence = next_occurrence(task, now)
    assert occurrence is not None
    assert occurrence.scheduled == datetime(2026, 11, 11, 9, 30)
    assert occurrence.trigger == occurrence.scheduled


def test_advance_moves_trigger_earlier():
    task = make_task(at=time(0, 5, 0), advance_seconds=600)
    now = datetime(2026, 11, 9, 23, 0, 0)
    occurrence = next_occurrence(task, now)
    assert occurrence is not None
    assert occurrence.scheduled == datetime(2026, 11, 10, 0, 5)
    assert occurrence.trigger == datetime(2026, 11, 9, 23, 55)


def test_validity_range_and_once():
    task = make_task(
        repeat="once",
        at=time(12, 0, 0),
        start_date=date(2026, 11, 10),
        end_date=date(2026, 11, 10),
    )
    assert next_occurrence(task, datetime(2026, 11, 9, 12, 0)) is not None
    assert next_occurrence(task, datetime(2026, 11, 10, 13, 0)) is None
    task2 = make_task(start_date=date(2026, 11, 10), end_date=date(2026, 11, 12))
    assert next_occurrence(task2, datetime(2026, 11, 9, 23, 0)).scheduled.date() == date(2026, 11, 10)


def test_latest_due_and_grace():
    task = make_task(at=time(10, 0, 0), grace_seconds=300)
    due = latest_due_occurrence(task, datetime(2026, 11, 9, 10, 5, 0))
    assert due is not None and due.trigger == datetime(2026, 11, 9, 10, 0)
    assert within_grace(task, due, datetime(2026, 11, 9, 10, 5, 0)) is True
    assert within_grace(task, due, datetime(2026, 11, 9, 10, 5, 1)) is False
    assert latest_due_occurrence(task, datetime(2026, 11, 9, 9, 59, 59)).trigger.date() == date(2026, 11, 6)


def test_skip_next_upcoming_is_second_occurrence():
    task = make_task(at=time(10, 0, 0), weekdays={0}, skip_next=True)
    now = datetime(2026, 11, 9, 8, 0, 0)
    first = next_occurrence(task, now)
    upcoming = upcoming_occurrence(task, now)
    assert first is not None and upcoming is not None
    assert first.scheduled == datetime(2026, 11, 9, 10, 0)
    assert upcoming.scheduled == datetime(2026, 11, 16, 10, 0)


def test_first_upcoming_ignores_disabled():
    disabled = make_task(name="disabled", enabled=False, at=time(10, 0, 0))
    enabled = make_task(name="enabled", at=time(11, 0, 0))
    result = first_upcoming([disabled, enabled], datetime(2026, 11, 9, 8, 0))
    assert result is not None and result.task_id == enabled.id


def test_advance_across_midnight_latest_due():
    task = make_task(at=time(0, 5, 0), advance_seconds=600)
    now = datetime(2026, 11, 9, 23, 56, 0)
    due = latest_due_occurrence(task, now)
    assert due is not None
    assert due.trigger == datetime(2026, 11, 9, 23, 55)
    assert due.scheduled == datetime(2026, 11, 10, 0, 5)
