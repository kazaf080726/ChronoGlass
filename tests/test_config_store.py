from __future__ import annotations

import json
import time
from datetime import date, time as dtime

from chronoglass.core.config_store import ConfigStore
from chronoglass.core.models import AppConfig, Task


def make_task(name: str = "demo") -> Task:
    return Task(
        name=name,
        path=r"C:\Windows\notepad.exe",
        at=dtime(8, 0, 0),
        weekdays={0, 2, 4},
        advance_seconds=30,
        grace_seconds=300,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 12, 31),
    )


def test_load_defaults_and_save(tmp_path, monkeypatch):
    monkeypatch.setenv("CHRONOGLASS_DATA_DIR", str(tmp_path))
    store = ConfigStore(tmp_path)
    config = store.load()
    assert config.tasks == []
    config.tasks.append(make_task("first"))
    store.save(config, reason="test")
    assert store.config_path.exists()
    loaded = store.load()
    assert len(loaded.tasks) == 1
    assert loaded.tasks[0].name == "first"
    assert loaded.tasks[0].advance_seconds == 30


def test_backup_limit_is_three(tmp_path):
    store = ConfigStore(tmp_path)
    config = AppConfig(tasks=[])
    store.save(config, reason="initial")  # no backup yet
    for index in range(5):
        config.tasks = [make_task(f"task-{index}")]
        store.save(config, reason=f"save-{index}")
        time.sleep(0.002)
    backups = store.backup_paths()
    assert len(backups) == 3
    assert all(path.exists() for path in backups)


def test_export_import_roundtrip(tmp_path):
    store = ConfigStore(tmp_path)
    config = AppConfig(tasks=[make_task("exported")])
    store.save(config, reason="seed")
    export_path = tmp_path / "exported.json"
    store.export_to(export_path, config)
    data = json.loads(export_path.read_text(encoding="utf-8"))
    assert data["tasks"][0]["name"] == "exported"

    other_dir = tmp_path / "other"
    other = ConfigStore(other_dir)
    imported = other.import_from(export_path)
    assert len(imported.tasks) == 1
    assert imported.tasks[0].name == "exported"
    assert other.load().tasks[0].name == "exported"


def test_corrupt_config_restores_newest_backup(tmp_path):
    store = ConfigStore(tmp_path)
    config = AppConfig(tasks=[make_task("backup-task")])
    store.save(config, reason="initial")
    # Create a backup from the good file, then corrupt the live file.
    store.save(config, reason="second")
    assert store.backup_paths()
    store.config_path.write_text("{ broken", encoding="utf-8")
    restored = store.load()
    assert len(restored.tasks) == 1
    assert restored.tasks[0].name == "backup-task"
    assert list(tmp_path.glob("config.corrupt-*.json"))
