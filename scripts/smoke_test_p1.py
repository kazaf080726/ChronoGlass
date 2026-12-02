"""P1 editor / playlist / conflict-mode UI test."""
from __future__ import annotations

import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chronoglass.core.config_store import ConfigStore
from chronoglass.core.models import AppConfig
from chronoglass.ui.icons import make_app_icon
from chronoglass.ui.main_window import ChronoGlassMainWindow
from chronoglass.ui.theme import app_font, build_stylesheet, set_mode

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(name)
    print(("[PASS] " if condition else "[FAIL] ") + name + (" " + str(detail) if detail else ""), flush=True)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="chronoglass_p1_ui_"))
    store = ConfigStore(tmp / "data")
    store.save(AppConfig(), reason="seed")
    wav = ROOT / "acceptance" / "P0-B 测试音频.wav"
    video = ROOT / "acceptance" / "P0-B测试视频.mp4"
    text = ROOT / "acceptance" / "P0-B 测试文件.txt"
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setFont(app_font())
    app.setWindowIcon(make_app_icon())
    set_mode("dark")
    app.setStyleSheet(build_stylesheet())
    window = ChronoGlassMainWindow(store, store.load())
    window.show()
    QTest.qWait(400)

    window.open_editor(None)
    QTest.qWait(300)
    editor = window._editor
    check("P1 编辑器打开", editor is not None)
    if editor is None:
        window._quit_app()
        return 1
    editor._name_edit.setText("P1 播放列表验收")
    editor._file_zone.set_paths([str(wav), str(video)])
    editor._time_edit.setText((datetime.now() + timedelta(minutes=20)).strftime("%H:%M:%S"))
    editor._repeat_combo.setCurrentIndex(1)  # daily
    editor._open_method.set_current("builtin")
    editor._volume_spin.setValue(35)
    editor._fade_spin.setValue(2)
    editor._interval_spin.setValue(2)
    editor._priority_spin.setValue(4)
    editor._loop_check.setChecked(True)
    editor._mute_check.setChecked(True)
    editor._screensaver_check.setChecked(True)
    editor._restore_check.setChecked(True)
    editor._notify_check.setChecked(True)
    editor._fullscreen_check.setChecked(False)
    editor._save()
    QTest.qWait(300)
    check("P1 任务保存", len(window._tasks) == 1)
    task = window._tasks[0] if window._tasks else None
    if task is None:
        window._quit_app()
        return 1
    check("播放列表持久化", task.all_paths() == [str(wav), str(video)], task.all_paths())
    check("内置播放方式", task.open_method == "builtin", task.open_method)
    check("音量/淡入持久化", task.initial_volume == 35 and task.fade_in_seconds == 2)
    check("间隔/优先级持久化", task.playlist_interval_seconds == 2 and task.priority == 4)
    check("循环/静音/屏保持久化", task.loop_playlist and task.mute_system and task.prevent_screensaver)
    check("卡片显示播放列表", "2" in window._cards[task.id]._file._text, window._cards[task.id]._file._text)
    reloaded = ConfigStore(tmp / "data").load()
    check("配置 schema 3", reloaded.schema_version == 3, reloaded.schema_version)
    check("重启后播放列表", reloaded.tasks[0].all_paths() == [str(wav), str(video)])

    window.open_editor(task)
    QTest.qWait(250)
    editor2 = window._editor
    check("P1 编辑器回填", editor2 is not None)
    if editor2 is not None:
        check("回填内置播放", editor2._open_method.current_key() == "builtin")
        check("回填音量", editor2._volume_spin.value() == 35)
        check("回填播放列表", editor2._file_zone.paths() == [str(wav), str(video)])
        check("内置播放器选项启用", editor2._volume_spin.isEnabled())
        editor2.reject()
        QTest.qWait(150)

    # Built-in rejects a non-media file.
    window.open_editor(None)
    QTest.qWait(250)
    editor3 = window._editor
    if editor3 is not None:
        editor3._name_edit.setText("非媒体内置测试")
        editor3._file_zone.set_path(str(text))
        editor3._open_method.set_current("builtin")
        editor3._save()
        QTest.qWait(150)
        check("非媒体拒绝内置", "内置播放器" in editor3._error.text(), editor3._error.text())
        editor3.reject()
        QTest.qWait(100)

    # Conflict mode tray/config integration.
    window._on_conflict_mode_changed("priority")
    QTest.qWait(150)
    check("冲突模式已保存", store.load().conflict_mode == "priority")
    action = window._conflict_actions.get("priority")
    check("冲突菜单优先项勾选", action is not None and action.isChecked())
    window._on_conflict_mode_changed("queue")
    QTest.qWait(100)
    check("冲突模式恢复排队", store.load().conflict_mode == "queue")

    check("全局热键已注册", window._hotkey_manager is not None and window._hotkey_manager.registered)
    check(
        "热键备用组合提示",
        window._hotkey_manager is not None and (not window._hotkey_manager.used_fallback or "Shift" in window._hotkey_manager.pause_label),
        window._hotkey_manager.pause_label if window._hotkey_manager else "",
    )

    out = ROOT / "docs" / "p1_ui_test.log"
    out.write_text(
        f"P1 UI test\nresult: {len(PASS)} passed, {len(FAIL)} failed\n\n"
        + "\n".join("[PASS] " + name for name in PASS)
        + "\n"
        + "\n".join("[FAIL] " + name for name in FAIL),
        encoding="utf-8",
    )
    print(f"RESULT: {len(PASS)} passed, {len(FAIL)} failed", flush=True)
    window._quit_app()
    QTest.qWait(300)
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
