"""P1 built-in player live test (real event loop, not QTest.qWait)."""
from __future__ import annotations

import sys
import tempfile
from datetime import time
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chronoglass.core.config_store import ConfigStore
from chronoglass.core.models import AppConfig, Task
from chronoglass.ui.icons import make_app_icon
from chronoglass.ui.main_window import ChronoGlassMainWindow
from chronoglass.ui.theme import app_font, build_stylesheet, set_mode

PASS: list[str] = []
FAIL: list[str] = []
PLAYER = None
NOTIFICATIONS: list[tuple[str, str, str]] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(name)
    print(("[PASS] " if condition else "[FAIL] ") + name + (" " + str(detail) if detail else ""), flush=True)


def main() -> int:
    global PLAYER
    tmp = Path(tempfile.mkdtemp(prefix="chronoglass_p1_player_"))
    store = ConfigStore(tmp / "data")
    store.save(AppConfig(), reason="seed")
    wav = ROOT / "acceptance" / "P0-B 测试音频.wav"
    video = ROOT / "acceptance" / "P0-B测试视频.mp4"
    check("测试音频存在", wav.is_file(), wav)
    check("测试视频存在", video.is_file(), video)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setFont(app_font())
    app.setWindowIcon(make_app_icon())
    set_mode("dark")
    app.setStyleSheet(build_stylesheet())
    window = ChronoGlassMainWindow(store, store.load())
    window.show()

    def notify(title: str, message: str, tone: str) -> None:
        NOTIFICATIONS.append((title, message, tone))
        print(f"NOTIFY {tone} {title}: {message}", flush=True)

    window._playback._notify = notify
    task = Task(
        name="P1 内置播放测试",
        path=str(wav),
        files=[str(wav), str(video)],
        at=time(23, 59, 0),
        repeat="daily",
        open_method="builtin",
        initial_volume=30,
        fade_in_seconds=1,
        playlist_interval_seconds=1,
        loop_playlist=False,
        mute_system=True,
        prevent_screensaver=True,
        restore_audio=True,
        notify_on_complete=True,
        fullscreen=True,
    )

    def stage_early() -> None:
        global PLAYER
        result = window._playback.run_task(task)
        check("内置播放启动", result.ok and result.kind == "playing", result)
        PLAYER = window._playback._player

    def stage_06() -> None:
        player = PLAYER
        check("播放器窗口出现", player is not None and player.isVisible())
        if player is not None:
            check("播放器在播放", player._player.playbackState().name == "PlayingState", player._player.playbackState())
            check("系统其它会话已静音", window._playback._mute_active)
            check("屏保抑制已生效", window._playback._guard.active)
            check("初始音量淡入中", 0.0 < player._audio.volume() <= 0.31, player._audio.volume())
            check("播放列表位置 1/2", "1 / 2" in player._title_label.text(), player._title_label.text())
            check("按任务全屏启动", player.isFullScreen())

    def stage_20() -> None:
        player = PLAYER
        if player is not None:
            check("淡入后达到 30%", abs(player._audio.volume() - 0.30) < 0.03, player._audio.volume())

    def stage_40() -> None:
        player = PLAYER
        if player is not None:
            check("自动切到第二个文件", window._playback._index == 1, window._playback._index)
            check("视频窗口仍可见", player.isVisible())
            player._loop_button.setChecked(True)
            check("循环按钮可控", player.loop_enabled and window._playback._loop)
            player._loop_button.setChecked(False)
            check("任务全屏保持", player.isFullScreen())
            player._fullscreen_button.click()

    def stage_48() -> None:
        player = PLAYER
        if player is not None:
            check("全屏按钮可退出", not player.isFullScreen())

    def stage_85() -> None:
        check("播放结束释放播放器", window._playback._player is None and not window._playback.busy)
        check("播放完成通知", any(item[0] == "播放完成" for item in NOTIFICATIONS), NOTIFICATIONS)
        check("系统静音已恢复", not window._playback._mute_active)
        check("屏保抑制已释放", not window._playback._guard.active)
        out = ROOT / "docs" / "p1_player_test.log"
        out.write_text(
            f"P1 player test\nresult: {len(PASS)} passed, {len(FAIL)} failed\n\n"
            + "\n".join("[PASS] " + name for name in PASS)
            + "\n"
            + "\n".join("[FAIL] " + name for name in FAIL),
            encoding="utf-8",
        )
        print(f"RESULT: {len(PASS)} passed, {len(FAIL)} failed", flush=True)
        window._quit_app()

    QTimer.singleShot(100, stage_early)
    QTimer.singleShot(1200, stage_06)
    QTimer.singleShot(2000, stage_20)
    QTimer.singleShot(4000, stage_40)
    QTimer.singleShot(4800, stage_48)
    QTimer.singleShot(8500, stage_85)
    app.exec()
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
