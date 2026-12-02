"""P1 loop + user-close controls test."""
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
NOTIFICATIONS: list[tuple[str, str, str]] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(name)
    print(("[PASS] " if condition else "[FAIL] ") + name + (" " + str(detail) if detail else ""), flush=True)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="chronoglass_p1_controls_"))
    store = ConfigStore(tmp / "data")
    store.save(AppConfig(), reason="seed")
    wav = ROOT / "acceptance" / "P0-B 测试音频.wav"
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setFont(app_font())
    app.setWindowIcon(make_app_icon())
    set_mode("dark")
    app.setStyleSheet(build_stylesheet())
    window = ChronoGlassMainWindow(store, store.load())
    window.show()
    window._playback._notify = lambda title, message, tone: NOTIFICATIONS.append((title, message, tone))
    task = Task(
        name="P1 循环与关闭",
        path=str(wav),
        files=[str(wav)],
        at=time(23, 59),
        repeat="daily",
        open_method="builtin",
        initial_volume=20,
        loop_playlist=True,
        playlist_interval_seconds=0,
        mute_system=True,
        prevent_screensaver=True,
        restore_audio=True,
        notify_on_complete=True,
    )
    state = {"started": False}

    def start() -> None:
        result = window._playback.run_task(task)
        state["started"] = result.ok
        check("循环任务启动", result.ok, result)

    def after_one_loop() -> None:
        player = window._playback._player
        check("循环中播放器仍存在", player is not None and player.isVisible())
        check("循环未误判完成", window._playback.current_task is not None)
        check("循环开关为开", window._playback._loop)
        if player is not None:
            check("循环中仍在播放", player._player.playbackState().name == "PlayingState", player._player.playbackState())
            player.close()

    def after_close() -> None:
        check("用户关闭后释放", window._playback.current_task is None and not window._playback.busy)
        check("用户关闭恢复静音", not window._playback._mute_active)
        check("用户关闭释放屏保", not window._playback._guard.active)
        check("用户关闭不误报完成", not any(item[0] == "播放完成" for item in NOTIFICATIONS), NOTIFICATIONS)
        out = ROOT / "docs" / "p1_controls_test.log"
        out.write_text(
            f"P1 controls test\nresult: {len(PASS)} passed, {len(FAIL)} failed\n\n"
            + "\n".join("[PASS] " + name for name in PASS)
            + "\n"
            + "\n".join("[FAIL] " + name for name in FAIL),
            encoding="utf-8",
        )
        print(f"RESULT: {len(PASS)} passed, {len(FAIL)} failed", flush=True)
        window._quit_app()

    QTimer.singleShot(100, start)
    # The WAV is 2s; EndOfMedia at ~2s and the loop restarts almost immediately.
    QTimer.singleShot(3200, after_one_loop)
    QTimer.singleShot(3700, after_close)
    app.exec()
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
