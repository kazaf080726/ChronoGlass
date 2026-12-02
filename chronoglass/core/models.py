"""Persisted domain models for ChronoGlass.

Schema 2 adds a playlist and playback options.  Existing schema-1 configs are
accepted as-is: a task without ``files`` simply becomes a one-file playlist.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from ..version import UPDATE_REPO

SCHEMA_VERSION = 3
WEEKDAY_LABELS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
WEEKDAY_SHORT = ("一", "二", "三", "四", "五", "六", "日")
REPEAT_VALUES = {"weekly", "daily", "once"}
OPEN_METHODS = {"default", "builtin"}
CONFLICT_MODES = {"queue", "priority"}
AUDIO_EXTENSIONS = {"mp3", "wav", "flac", "aac", "m4a", "ogg", "wma", "opus"}
VIDEO_EXTENSIONS = {"mp4", "mkv", "avi", "mov", "webm", "m4v", "wmv", "flv"}
BUILTIN_MEDIA_EXTENSIONS = AUDIO_EXTENSIONS | VIDEO_EXTENSIONS


def _parse_time(value: Any) -> time:
    if isinstance(value, time):
        return value.replace(microsecond=0)
    text = str(value).strip()
    parsed = time.fromisoformat(text)
    return parsed.replace(microsecond=0)


def _parse_date(value: Any) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    return date.fromisoformat(str(value).strip())


def _clean_paths(paths: list[Any], fallback: str) -> list[str]:
    clean: list[str] = []
    seen: set[str] = set()
    for raw in paths:
        text = str(raw).strip()
        if not text:
            continue
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        clean.append(text)
    if not clean and fallback.strip():
        clean.append(fallback.strip())
    return clean


@dataclass
class Task:
    name: str
    path: str
    at: time
    weekdays: set[int] = field(default_factory=lambda: {0, 1, 2, 3, 4})
    repeat: str = "weekly"
    advance_seconds: int = 0
    grace_seconds: int = 300
    start_date: date = field(default_factory=date.today)
    end_date: date = field(default_factory=lambda: date.today() + timedelta(days=365))
    enabled: bool = True
    skip_next: bool = False
    priority: int = 0
    open_method: str = "default"
    files: list[str] = field(default_factory=list)
    initial_volume: int = 60
    fade_in_seconds: int = 0
    loop_playlist: bool = False
    playlist_interval_seconds: int = 0
    mute_system: bool = False
    prevent_screensaver: bool = False
    restore_audio: bool = True
    notify_on_complete: bool = True
    fullscreen: bool = False
    display_name: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])

    def __post_init__(self) -> None:
        self.files = _clean_paths(list(self.files), self.path)
        if self.files:
            self.path = self.files[0]

    # ------------------------------------------------------------------
    # Playlist / display helpers used by the UI and executor
    # ------------------------------------------------------------------

    def all_paths(self) -> list[str]:
        return list(self.files) if self.files else ([self.path] if self.path else [])

    @property
    def missing_paths(self) -> list[str]:
        return [path for path in self.all_paths() if not Path(path).is_file()]

    @property
    def filename(self) -> str:
        paths = self.all_paths()
        if not paths:
            return "未选择文件"
        first = Path(paths[0]).name
        if len(paths) > 1:
            return f"{first} 等 {len(paths)} 个文件"
        return first

    @property
    def extension(self) -> str:
        paths = self.all_paths()
        if len(paths) > 1:
            return "LIST"
        suffix = Path(paths[0]).suffix.lower().lstrip(".") if paths else ""
        return suffix.upper() if suffix else "FILE"

    @property
    def is_media(self) -> bool:
        paths = self.all_paths()
        return bool(paths) and all(
            Path(path).suffix.lower().lstrip(".") in BUILTIN_MEDIA_EXTENSIONS for path in paths
        )

    @property
    def weekdays_text(self) -> str:
        if self.repeat == "daily":
            return "每天"
        if self.repeat == "once":
            return self.start_date.strftime("%m月%d日")
        if not self.weekdays:
            return "未选择"
        if self.weekdays == {0, 1, 2, 3, 4}:
            return "工作日"
        if self.weekdays == {5, 6}:
            return "周末"
        if len(self.weekdays) == 7:
            return "每天"
        return " ".join(WEEKDAY_SHORT[i] for i in range(7) if i in self.weekdays)

    def scheduled_label(self) -> str:
        if self.repeat == "once":
            return f"{self.start_date.strftime('%m/%d')} {self.at.strftime('%H:%M:%S')}"
        return self.at.strftime("%H:%M:%S")

    def advance_label(self) -> str:
        seconds = max(0, int(self.advance_seconds))
        if seconds == 0:
            return "准点"
        minutes, secs = divmod(seconds, 60)
        parts = []
        if minutes:
            parts.append(f"{minutes} 分")
        if secs:
            parts.append(f"{secs} 秒")
        return "提前 " + " ".join(parts)

    @property
    def file_exists(self) -> bool:
        return bool(self.all_paths()) and not self.missing_paths

    def next_trigger(self, now: datetime | None = None) -> datetime | None:
        """Compatibility helper for the UI; avoids a cyclic import."""
        from .occurrences import next_occurrence

        occurrence = next_occurrence(self, now or datetime.now())
        return occurrence.trigger if occurrence else None

    # ------------------------------------------------------------------
    # Validation / serialization
    # ------------------------------------------------------------------

    def validate(self) -> None:
        if not self.name.strip():
            raise ValueError("任务名称不能为空")
        if not self.path.strip():
            raise ValueError("文件路径不能为空")
        if not self.files:
            raise ValueError("播放列表不能为空")
        if self.repeat not in REPEAT_VALUES:
            raise ValueError(f"不支持的循环方式: {self.repeat}")
        if self.repeat == "weekly" and not self.weekdays:
            raise ValueError("按星期循环至少需要选择一个星期")
        if not self.weekdays.issubset(set(range(7))):
            raise ValueError("星期值必须在 0..6 之间")
        if self.advance_seconds < 0:
            raise ValueError("提前量不能为负数")
        if self.grace_seconds < 0:
            raise ValueError("补播宽限不能为负数")
        if self.start_date > self.end_date:
            raise ValueError("起始日期不能晚于结束日期")
        if self.open_method not in OPEN_METHODS:
            raise ValueError("不支持的打开方式")
        if self.open_method == "builtin" and not self.is_media:
            raise ValueError("内置播放器只支持音频/视频文件")
        if not (0 <= int(self.initial_volume) <= 100):
            raise ValueError("初始音量必须在 0..100 之间")
        if not (0 <= int(self.fade_in_seconds) <= 30):
            raise ValueError("淡入时长必须在 0..30 秒之间")
        if not (0 <= int(self.playlist_interval_seconds) <= 3600):
            raise ValueError("播放间隔必须在 0..3600 秒之间")
        if not (0 <= int(self.priority) <= 9):
            raise ValueError("优先级必须在 0..9 之间")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "path": self.path,
            "files": list(self.all_paths()),
            "at": self.at.isoformat(timespec="seconds"),
            "weekdays": sorted(self.weekdays),
            "repeat": self.repeat,
            "advance_seconds": int(self.advance_seconds),
            "grace_seconds": int(self.grace_seconds),
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
            "enabled": bool(self.enabled),
            "skip_next": bool(self.skip_next),
            "priority": int(self.priority),
            "open_method": self.open_method,
            "initial_volume": int(self.initial_volume),
            "fade_in_seconds": int(self.fade_in_seconds),
            "loop_playlist": bool(self.loop_playlist),
            "playlist_interval_seconds": int(self.playlist_interval_seconds),
            "mute_system": bool(self.mute_system),
            "prevent_screensaver": bool(self.prevent_screensaver),
            "restore_audio": bool(self.restore_audio),
            "notify_on_complete": bool(self.notify_on_complete),
            "fullscreen": bool(self.fullscreen),
            "display_name": self.display_name,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Task":
        raw_files = data.get("files", [])
        if not isinstance(raw_files, list):
            raw_files = []
        task = cls(
            name=str(data.get("name", "")),
            path=str(data.get("path", "")),
            files=[str(item) for item in raw_files],
            at=_parse_time(data.get("at", "00:00:00")),
            weekdays={int(day) for day in data.get("weekdays", [0, 1, 2, 3, 4])},
            repeat=str(data.get("repeat", "weekly")),
            advance_seconds=int(data.get("advance_seconds", 0) or 0),
            grace_seconds=int(data.get("grace_seconds", 300) or 0),
            start_date=_parse_date(data.get("start_date", date.today())),
            end_date=_parse_date(data.get("end_date", date.today() + timedelta(days=365))),
            enabled=bool(data.get("enabled", True)),
            skip_next=bool(data.get("skip_next", False)),
            priority=int(data.get("priority", 0) or 0),
            open_method=str(data.get("open_method", "default")),
            initial_volume=int(data.get("initial_volume", 60) or 0),
            fade_in_seconds=int(data.get("fade_in_seconds", 0) or 0),
            loop_playlist=bool(data.get("loop_playlist", False)),
            playlist_interval_seconds=int(data.get("playlist_interval_seconds", 0) or 0),
            mute_system=bool(data.get("mute_system", False)),
            prevent_screensaver=bool(data.get("prevent_screensaver", False)),
            restore_audio=bool(data.get("restore_audio", True)),
            notify_on_complete=bool(data.get("notify_on_complete", True)),
            fullscreen=bool(data.get("fullscreen", False)),
            display_name=str(data.get("display_name", "")),
            id=str(data.get("id") or uuid.uuid4().hex[:10]),
        )
        task.validate()
        return task


@dataclass
class AppConfig:
    schema_version: int = SCHEMA_VERSION
    tasks: list[Task] = field(default_factory=list)
    paused: bool = False
    paused_since: str | None = None
    autostart: bool = False
    autostart_delay_seconds: int = 20
    theme: str = "dark"
    performance_mode: bool = False
    close_to_tray: bool = True
    conflict_mode: str = "queue"
    hotkeys_enabled: bool = True
    update_repo: str = UPDATE_REPO
    update_feed_url: str = ""
    update_auto_check: bool = True
    update_include_prerelease: bool = False
    update_skipped_version: str = ""
    update_last_checked: str = ""

    def validate(self) -> None:
        if self.schema_version > SCHEMA_VERSION:
            raise ValueError("配置来自更新的程序版本")
        if self.theme not in ("dark", "light"):
            raise ValueError("主题必须是 dark 或 light")
        if self.conflict_mode not in CONFLICT_MODES:
            raise ValueError("冲突模式必须是 queue 或 priority")
        repo = self.update_repo.strip()
        if repo and (repo.count("/") != 1 or any(not part.strip() for part in repo.split("/"))):
            raise ValueError("更新仓库格式应为 owner/repo")
        feed = self.update_feed_url.strip()
        if feed:
            from urllib.parse import urlparse

            parsed = urlparse(feed)
            if parsed.scheme not in ("https", "http"):
                raise ValueError("更新源必须是 http(s) URL")
            if parsed.scheme == "http" and parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
                raise ValueError("非本机更新源必须使用 HTTPS")
        if not (0 <= int(self.autostart_delay_seconds) <= 300):
            raise ValueError("自启延迟必须在 0..300 秒之间")
        if self.paused_since:
            try:
                datetime.fromisoformat(self.paused_since)
            except ValueError as exc:
                raise ValueError("paused_since 不是合法时间") from exc
        seen: set[str] = set()
        for task in self.tasks:
            task.validate()
            if task.id in seen:
                task.id = uuid.uuid4().hex[:10]
            seen.add(task.id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "tasks": [task.to_dict() for task in self.tasks],
            "paused": self.paused,
            "paused_since": self.paused_since,
            "autostart": self.autostart,
            "autostart_delay_seconds": int(self.autostart_delay_seconds),
            "theme": self.theme,
            "performance_mode": self.performance_mode,
            "close_to_tray": self.close_to_tray,
            "conflict_mode": self.conflict_mode,
            "hotkeys_enabled": bool(self.hotkeys_enabled),
            "update_repo": self.update_repo,
            "update_feed_url": self.update_feed_url,
            "update_auto_check": bool(self.update_auto_check),
            "update_include_prerelease": bool(self.update_include_prerelease),
            "update_skipped_version": self.update_skipped_version,
            "update_last_checked": self.update_last_checked,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppConfig":
        if not isinstance(data, dict):
            raise ValueError("配置根节点必须是对象")
        raw_tasks = data.get("tasks", [])
        if not isinstance(raw_tasks, list):
            raise ValueError("tasks 必须是数组")
        tasks = [Task.from_dict(item) for item in raw_tasks if isinstance(item, dict)]
        raw_version = int(data.get("schema_version", SCHEMA_VERSION))
        config = cls(
            schema_version=SCHEMA_VERSION if raw_version <= SCHEMA_VERSION else raw_version,
            tasks=tasks,
            paused=bool(data.get("paused", False)),
            paused_since=data.get("paused_since"),
            autostart=bool(data.get("autostart", False)),
            autostart_delay_seconds=int(data.get("autostart_delay_seconds", 20)),
            theme=str(data.get("theme", "dark")),
            performance_mode=bool(data.get("performance_mode", False)),
            close_to_tray=bool(data.get("close_to_tray", True)),
            conflict_mode=str(data.get("conflict_mode", "queue")),
            hotkeys_enabled=bool(data.get("hotkeys_enabled", True)),
            update_repo=str(data.get("update_repo") or UPDATE_REPO),
            update_feed_url=str(data.get("update_feed_url", "")),
            update_auto_check=bool(data.get("update_auto_check", True)),
            update_include_prerelease=bool(data.get("update_include_prerelease", False)),
            update_skipped_version=str(data.get("update_skipped_version", "")),
            update_last_checked=str(data.get("update_last_checked", "")),
        )
        config.validate()
        return config
