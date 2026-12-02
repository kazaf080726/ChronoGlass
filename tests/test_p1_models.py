from __future__ import annotations

from datetime import date, time

import pytest

from chronoglass.core.models import AppConfig, Task


def base_task(**kwargs) -> Task:
    values = dict(
        name="task",
        path=r"C:\Windows\notepad.exe",
        at=time(10, 0),
        weekdays={0},
        repeat="weekly",
        start_date=date(2026, 1, 1),
        end_date=date(2026, 12, 31),
    )
    values.update(kwargs)
    return Task(**values)


def test_schema1_task_without_files_migrates_to_single_path():
    raw = {
        "schema_version": 1,
        "tasks": [
            {
                "name": "old",
                "path": r"C:\media\old.mp3",
                "at": "10:00:00",
                "weekdays": [0],
                "repeat": "weekly",
                "start_date": "2026-01-01",
                "end_date": "2026-12-31",
            }
        ],
    }
    config = AppConfig.from_dict(raw)
    assert config.tasks[0].all_paths() == [r"C:\media\old.mp3"]
    assert config.schema_version == 3


def test_playlist_roundtrip_and_fields():
    task = base_task(
        path=r"C:\media\a.mp3",
        files=[r"C:\media\a.mp3", r"C:\media\b.mp4"],
        open_method="builtin",
        initial_volume=35,
        fade_in_seconds=2,
        loop_playlist=True,
        playlist_interval_seconds=3,
        mute_system=True,
        prevent_screensaver=True,
        notify_on_complete=False,
        fullscreen=True,
        display_name="BenQ",
        priority=4,
    )
    restored = Task.from_dict(task.to_dict())
    assert restored.all_paths() == [r"C:\media\a.mp3", r"C:\media\b.mp4"]
    assert restored.open_method == "builtin"
    assert restored.initial_volume == 35
    assert restored.fade_in_seconds == 2
    assert restored.loop_playlist is True
    assert restored.playlist_interval_seconds == 3
    assert restored.mute_system is True
    assert restored.prevent_screensaver is True
    assert restored.notify_on_complete is False
    assert restored.fullscreen is True
    assert restored.display_name == "BenQ"
    assert restored.priority == 4


def test_builtin_rejects_non_media():
    task = base_task(
        path=r"C:\docs\slides.pptx",
        files=[r"C:\docs\slides.pptx"],
        open_method="builtin",
    )
    with pytest.raises(ValueError, match="内置播放器"):
        task.validate()


def test_builtin_accepts_audio_video():
    task = base_task(
        path=r"C:\media\a.mp3",
        files=[r"C:\media\a.mp3", r"C:\media\b.mp4"],
        open_method="builtin",
    )
    task.validate()


def test_volume_and_priority_bounds():
    with pytest.raises(ValueError):
        base_task(initial_volume=101).validate()
    with pytest.raises(ValueError):
        base_task(fade_in_seconds=31).validate()
    with pytest.raises(ValueError):
        base_task(priority=10).validate()


def test_conflict_mode_validation():
    config = AppConfig(conflict_mode="priority")
    config.validate()
    with pytest.raises(ValueError):
        AppConfig(conflict_mode="random").validate()
