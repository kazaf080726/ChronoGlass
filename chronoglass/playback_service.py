"""P1 playback orchestration: default association or built-in player."""

from __future__ import annotations

import logging
from collections import deque
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QGuiApplication

from .core.audio_control import SessionMuteState, mute_other_sessions, restore_sessions
from .core.execution_state import ExecutionStateGuard
from .core.launcher import LaunchResult, open_with_default
from .core.models import AUDIO_EXTENSIONS, Task, VIDEO_EXTENSIONS
from .ui.player_window import PlayerWindow

logger = logging.getLogger(__name__)


class PlaybackService(QObject):
    started = Signal(str, str)  # task_id, task_name
    finished = Signal(str, str, bool)  # task_id, task_name, completed
    error_occurred = Signal(str, str)  # task_id, message
    state_changed = Signal()

    def __init__(
        self,
        *,
        notify: Callable[[str, str, str], None] | None = None,
        launcher: Callable[[str], LaunchResult] = open_with_default,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._notify = notify
        self._launcher = launcher
        self._queue: deque[Task] = deque()
        self._current: Task | None = None
        self._busy = False
        self._quitting = False
        self._player: PlayerWindow | None = None
        self._paths: list[str] = []
        self._index = 0
        self._loop = False
        self._mute_states: list[SessionMuteState] = []
        self._mute_active = False
        self._guard = ExecutionStateGuard()
        self._advance_timer = QTimer(self)
        self._advance_timer.setSingleShot(True)
        self._advance_timer.timeout.connect(self._advance_or_finish)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def busy(self) -> bool:
        return self._busy

    @property
    def current_task(self) -> Task | None:
        return self._current

    def run_task(self, task: Task) -> LaunchResult:
        if self._quitting:
            return LaunchResult(False, "程序正在退出")
        if self._busy:
            self._queue.append(task)
            logger.info("TASK QUEUED id=%s name=%r position=%d", task.id, task.name, len(self._queue))
            return LaunchResult(True, "已加入播放队列", "queued")
        if task.open_method == "builtin":
            return self._start_builtin(task)
        return self._start_default(task)

    def stop_all(self) -> None:
        self._quitting = True
        self._advance_timer.stop()
        self._queue.clear()
        if self._current is not None:
            self._stop_current_player()
            self._restore_environment(force=True)
            self._current = None
        self._busy = False
        self.state_changed.emit()

    # ------------------------------------------------------------------
    # Default association mode
    # ------------------------------------------------------------------

    def _start_default(self, task: Task) -> LaunchResult:
        self._begin_common(task)
        self._paths = task.all_paths()
        self._index = 0
        first = self._open_default_index()
        if not first.ok:
            self._finish(task, completed=False, message=first.message)
            return first
        logger.info("DEFAULT TASK START id=%s name=%r files=%d", task.id, task.name, len(self._paths))
        self.started.emit(task.id, task.name)
        if len(self._paths) == 1:
            QTimer.singleShot(150, self._advance_or_finish)
        else:
            self._schedule_default_next()
        return LaunchResult(True, f"已交给默认程序（{len(self._paths)} 个文件）", "opened")

    def _open_default_index(self) -> LaunchResult:
        if self._index >= len(self._paths):
            return LaunchResult(True, "done")
        path = self._paths[self._index]
        result = self._launcher(path)
        logger.info(
            "DEFAULT OPEN index=%d/%d path=%r result=%s error=%r",
            self._index + 1,
            len(self._paths),
            path,
            "opened" if result.ok else "failed",
            result.message,
        )
        return result

    def _schedule_default_next(self) -> None:
        task = self._current
        if task is None or self._quitting:
            return
        interval = max(0, int(task.playlist_interval_seconds))
        self._advance_timer.start(interval * 1000)

    def _advance_default(self) -> None:
        task = self._current
        if task is None:
            return
        self._index += 1
        if self._index >= len(self._paths):
            self._finish(task, completed=True, message="已依次打开全部文件")
            return
        result = self._open_default_index()
        if not result.ok:
            self._notify_safe("打开失败", f"{task.name}\n{result.message}", "danger")
            self._finish(task, completed=False, message=result.message, notify=False)
            return
        if self._index >= len(self._paths) - 1:
            QTimer.singleShot(150, self._advance_or_finish)
        else:
            self._schedule_default_next()

    # ------------------------------------------------------------------
    # Built-in player mode
    # ------------------------------------------------------------------

    def _start_builtin(self, task: Task) -> LaunchResult:
        if not task.is_media:
            return LaunchResult(False, "内置播放器只支持音频/视频文件", "open_failed")
        self._begin_common(task)
        self._paths = task.all_paths()
        self._index = 0
        self._loop = bool(task.loop_playlist)
        try:
            player = PlayerWindow()
        except Exception as exc:
            logger.exception("Could not create player window")
            self._finish(task, completed=False, message=f"播放器初始化失败: {exc}")
            return LaunchResult(False, f"播放器初始化失败: {exc}", "open_failed")
        self._player = player
        player.closed_by_user.connect(self._on_player_closed)
        player.end_of_media.connect(self._on_end_of_media)
        player.media_error.connect(self._on_player_error)
        player.loop_changed.connect(self._on_loop_changed)
        player.set_loop(self._loop)
        player.set_initial_volume(task.initial_volume, task.fade_in_seconds)
        screen = self._select_screen(task.display_name)
        player.show_on_screen(screen, task.fullscreen)
        self._play_builtin_index()
        logger.info(
            "BUILTIN TASK START id=%s name=%r files=%d screen=%r fullscreen=%s",
            task.id,
            task.name,
            len(self._paths),
            screen.name() if screen else "",
            task.fullscreen,
        )
        self.started.emit(task.id, task.name)
        return LaunchResult(True, "内置播放器已开始播放", "playing")

    def _play_builtin_index(self) -> None:
        task = self._current
        player = self._player
        if task is None or player is None:
            return
        if not (0 <= self._index < len(self._paths)):
            self._finish(task, completed=True, message="播放列表结束")
            return
        path = self._paths[self._index]
        suffix = Path(path).suffix.lower().lstrip(".")
        is_video = suffix in VIDEO_EXTENSIONS
        player.set_track_title(Path(path).name)
        player.set_playlist_position(self._index, len(self._paths))
        try:
            player.play_file(path, is_video=is_video)
        except Exception as exc:
            logger.exception("Built-in playback could not start")
            self._on_player_error(f"无法开始播放: {exc}")
            return
        logger.info(
            "BUILTIN TRACK index=%d/%d path=%r kind=%s",
            self._index + 1,
            len(self._paths),
            path,
            "video" if is_video else "audio",
        )

    def _on_end_of_media(self) -> None:
        task = self._current
        if task is None or self._quitting:
            return
        if self._index + 1 < len(self._paths):
            self._index += 1
            self._advance_timer.start(max(0, task.playlist_interval_seconds) * 1000)
            return
        if self._loop:
            self._index = 0
            self._advance_timer.start(max(0, task.playlist_interval_seconds) * 1000)
            return
        self._finish(task, completed=True, message="播放结束")

    def _advance_or_finish(self) -> None:
        if self._quitting or self._current is None:
            return
        if self._player is not None:
            self._play_builtin_index()
        else:
            self._advance_default()

    def _on_loop_changed(self, enabled: bool) -> None:
        self._loop = bool(enabled)
        logger.info("Loop changed at runtime: %s", enabled)

    def _on_player_closed(self) -> None:
        task = self._current
        if task is None:
            return
        player = self._player
        self._player = None
        if player is not None:
            player.deleteLater()
        logger.info("Player closed by user: task=%s", task.id)
        self._finish(task, completed=False, message="用户关闭了播放器", notify=False)

    def _on_player_error(self, message: str) -> None:
        task = self._current
        if task is None:
            return
        logger.error("Playback error: task=%s message=%r", task.id, message)
        self.error_occurred.emit(task.id, message)
        self._notify_safe("播放失败", f"{task.name}\n{message}", "danger")
        self._finish(task, completed=False, message=message, notify=False)

    # ------------------------------------------------------------------
    # Environment, completion, queue
    # ------------------------------------------------------------------

    def _begin_common(self, task: Task) -> None:
        self._busy = True
        self._current = task
        self._mute_states = []
        self._mute_active = False
        if task.mute_system:
            result = mute_other_sessions()
            self._mute_states = result.states
            self._mute_active = result.ok and bool(result.states)
            logger.info("System mute before playback: %s", result.message)
        if task.prevent_screensaver:
            self._guard.acquire()
        self.state_changed.emit()

    def _restore_environment(self, *, force: bool = False) -> None:
        task = self._current
        if self._mute_active and (force or task is None or task.restore_audio):
            restore_sessions(self._mute_states)
        self._mute_states = []
        self._mute_active = False
        self._guard.release()

    def _finish(self, task: Task, *, completed: bool, message: str, notify: bool = True) -> None:
        if self._current is not task and self._current is not None:
            return
        self._advance_timer.stop()
        self._stop_current_player()
        self._restore_environment()
        self._current = None
        self._paths = []
        self._index = 0
        if completed and task.notify_on_complete and notify:
            suffix = f" · {len(task.all_paths())} 个文件" if len(task.all_paths()) > 1 else ""
            self._notify_safe("播放完成", f"{task.name}{suffix}\n{message}", "success")
        logger.info(
            "PLAYBACK FINISH task=%s name=%r completed=%s message=%r",
            task.id,
            task.name,
            completed,
            message,
        )
        self.finished.emit(task.id, task.name, completed)
        self._busy = False
        self.state_changed.emit()
        self._start_next_queued()

    def _stop_current_player(self) -> None:
        player = self._player
        self._player = None
        if player is not None:
            try:
                player.shutdown()
            except Exception:
                logger.exception("Could not shut down player")
            player.deleteLater()

    def _start_next_queued(self) -> None:
        if self._quitting or not self._queue:
            return
        task = self._queue.popleft()
        logger.info("Starting queued task id=%s name=%r", task.id, task.name)
        if task.open_method == "builtin":
            self._start_builtin(task)
        else:
            self._start_default(task)

    def _notify_safe(self, title: str, message: str, tone: str) -> None:
        logger.info("PLAYBACK NOTIFY [%s] %s | %s", tone, title, message)
        if self._notify is None:
            return
        try:
            self._notify(title, message, tone)
        except Exception:
            logger.exception("Playback notification failed")

    def _select_screen(self, display_name: str):
        screens = QGuiApplication.screens()
        if not screens:
            return None
        wanted = (display_name or "").strip()
        if wanted:
            for screen in screens:
                if screen.name() == wanted:
                    return screen
            logger.warning("Requested screen %r not found; using primary", wanted)
        primary = QGuiApplication.primaryScreen()
        return primary or screens[0]
