"""Pure date/time occurrence calculations.

All datetimes are naive local wall-clock times, matching the way a Windows
desktop scheduler behaves for a single user.  The functions here are pure and
therefore easy to test without Qt or a real clock.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Iterable

from .models import Task

MAX_LOOKAHEAD_DAYS = 3700
SAFETY_DAYS = 2  # covers an advance of up to 24h around midnight


@dataclass(frozen=True)
class Occurrence:
    task_id: str
    scheduled: datetime
    trigger: datetime

    @property
    def key(self) -> str:
        return f"{self.task_id}|{self.scheduled.isoformat(timespec='seconds')}"

    @property
    def planned_iso(self) -> str:
        return self.scheduled.isoformat(timespec="seconds")

    @property
    def trigger_iso(self) -> str:
        return self.trigger.isoformat(timespec="seconds")


def scheduled_on(task: Task, day: date) -> bool:
    if day < task.start_date or day > task.end_date:
        return False
    if task.repeat == "once":
        return day == task.start_date
    if task.repeat == "daily":
        return True
    if task.repeat == "weekly":
        return day.weekday() in task.weekdays
    return False


def occurrence_for_day(task: Task, day: date) -> Occurrence | None:
    if not scheduled_on(task, day):
        return None
    scheduled = datetime.combine(day, task.at)
    trigger = scheduled - timedelta(seconds=max(0, int(task.advance_seconds)))
    return Occurrence(task.id, scheduled, trigger)


def next_occurrence(task: Task, now: datetime) -> Occurrence | None:
    """The first occurrence whose actual trigger time is strictly after now."""
    if not task.enabled:
        return None
    now = now.replace(microsecond=0)
    if task.repeat == "once":
        occurrence = occurrence_for_day(task, task.start_date)
        return occurrence if occurrence and occurrence.trigger > now else None

    first_day = max(task.start_date, now.date() - timedelta(days=SAFETY_DAYS))
    if first_day > task.end_date:
        return None
    for offset in range(0, MAX_LOOKAHEAD_DAYS + 1):
        day = first_day + timedelta(days=offset)
        if day > task.end_date:
            break
        occurrence = occurrence_for_day(task, day)
        if occurrence is not None and occurrence.trigger > now:
            return occurrence
    return None


def next_after(task: Task, moment: datetime) -> Occurrence | None:
    """Next occurrence strictly after a known occurrence's trigger."""
    return next_occurrence(task, moment)


def upcoming_occurrence(task: Task, now: datetime, respect_skip: bool = True) -> Occurrence | None:
    if not task.enabled:
        return None
    occurrence = next_occurrence(task, now)
    if occurrence is None or not respect_skip or not task.skip_next:
        return occurrence
    # The next one will be skipped by the scheduler; display the one after it.
    return next_occurrence(task, occurrence.trigger + timedelta(seconds=1))


def latest_due_occurrence(task: Task, now: datetime) -> Occurrence | None:
    """The most recent occurrence whose trigger is at or before now.

    We inspect a bounded window backwards (at least 10 days, plus the configured
    grace) so a long sleep can still be handled without walking years of dates.
    A once-only occurrence is included when it falls in that window.
    """
    if not task.enabled:
        return None
    now = now.replace(microsecond=0)
    lookback_days = max(10, (max(0, task.grace_seconds) // 86400) + 4)
    top = min(task.end_date, now.date() + timedelta(days=SAFETY_DAYS))
    bottom = max(task.start_date, now.date() - timedelta(days=lookback_days))
    if top < bottom:
        return None
    if task.repeat == "once":
        occurrence = occurrence_for_day(task, task.start_date)
        if occurrence and occurrence.trigger <= now:
            return occurrence
        return None
    day = top
    while day >= bottom:
        occurrence = occurrence_for_day(task, day)
        if occurrence is not None and occurrence.trigger <= now:
            return occurrence
        day -= timedelta(days=1)
    return None


def first_upcoming(tasks: Iterable[Task], now: datetime) -> Occurrence | None:
    best: Occurrence | None = None
    for task in tasks:
        occurrence = upcoming_occurrence(task, now)
        if occurrence is not None and (best is None or occurrence.trigger < best.trigger):
            best = occurrence
    return best


def due_occurrences(tasks: Iterable[Task], now: datetime) -> list[Occurrence]:
    """All latest-due occurrences for enabled tasks (used for diagnostics)."""
    result: list[Occurrence] = []
    for task in tasks:
        occurrence = latest_due_occurrence(task, now)
        if occurrence is not None:
            result.append(occurrence)
    return result


def within_grace(task: Task, occurrence: Occurrence, now: datetime) -> bool:
    age = (now - occurrence.trigger).total_seconds()
    return 0 <= age <= max(0, task.grace_seconds)
