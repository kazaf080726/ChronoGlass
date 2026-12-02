"""P0-A interaction smoke test.

Run:
    .venv\\Scripts\\python.exe scripts\\smoke_test_p0a.py

It exercises the visual prototype's real interactions: filtering, pause/resume,
new task validation, saving and deleting through the Acrylic editor, theme
switch, performance switch and the in-window glass toast.  It does not test the
P0 scheduling engine (not part of P0-A).
"""
from __future__ import annotations

import sys
import tempfile
import traceback
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chronoglass.ui.icons import make_app_icon
from chronoglass.ui.main_window import ChronoGlassMainWindow
from chronoglass.ui.theme import (
    app_font,
    build_stylesheet,
    is_dark,
    performance_mode,
    set_mode,
    set_performance_mode,
)

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASS.append(name)
        print(f"[PASS] {name} {detail}", flush=True)
    else:
        FAIL.append(name)
        print(f"[FAIL] {name} {detail}", flush=True)


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(app_font())
    app.setWindowIcon(make_app_icon())
    set_mode("dark")
    set_performance_mode(False)
    app.setStyleSheet(build_stylesheet())
    window = ChronoGlassMainWindow()
    window.show()
    QTest.qWait(500)

    check("主窗口创建", window.isVisible())
    check("初始 4 个任务", len(window._tasks) == 4, f"actual={len(window._tasks)}")
    check("初始 4 张任务卡", len(window._cards) == 4, f"actual={len(window._cards)}")

    # Filter ---------------------------------------------------------
    window._filter_control.set_current("paused")
    QTest.qWait(80)
    check("筛选已暂停显示 1 个", len(window._cards) == 1, f"actual={len(window._cards)}")
    window._filter_control.set_current("enabled")
    QTest.qWait(80)
    check("筛选已启用显示 3 个", len(window._cards) == 3, f"actual={len(window._cards)}")
    window._filter_control.set_current("all")
    QTest.qWait(80)

    # Pause all ------------------------------------------------------
    window.toggle_pause_all()
    QTest.qWait(80)
    check("全部暂停状态", window._paused_all is True)
    check("暂停后环状态", window._ring._paused is True)
    window.toggle_pause_all()
    QTest.qWait(80)
    check("恢复调度状态", window._paused_all is False)

    # New task: validation and save ---------------------------------
    window.open_editor(None)
    QTest.qWait(250)
    editor = window._editor
    check("编辑器打开", editor is not None and editor.isVisible())
    if editor is None:
        raise RuntimeError("editor did not open")

    # Drag-and-drop into the file zone (real Qt drag/drop events).
    dropped_file = Path(tempfile.gettempdir()) / "chronoglass_drop_test.mp4"
    dropped_file.write_bytes(b"not a real video; file-zone test only")
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(dropped_file))])
    drag_enter = QDragEnterEvent(
        QPoint(12, 12),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(editor._file_zone, drag_enter)
    drop = QDropEvent(
        QPointF(12, 12),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(editor._file_zone, drop)
    QTest.qWait(60)
    check(
        "拖放文件到文件区",
        Path(editor._file_zone.path()) == dropped_file,
        editor._file_zone.path(),
    )

    editor._name_edit.setText("")
    editor._save()
    check("空名称被拦截", "名字" in editor._error.text(), editor._error.text())
    check("空名称时编辑器未关闭", editor.isVisible())
    editor._name_edit.setText("自动化验收 · 晚间视频")
    editor._file_zone.set_path(str(dropped_file))
    editor._time_edit.setText("20:15:30")
    editor._weekdays.set_selected_days({0, 2, 4})
    editor._repeat_combo.setCurrentIndex(0)
    editor._advance_minutes.setValue(1)
    editor._advance_seconds.setValue(5)
    editor._grace_minutes.setValue(10)
    editor._save()
    QTest.qWait(200)
    check("保存后任务数 +1", len(window._tasks) == 5, f"actual={len(window._tasks)}")
    saved = next((task for task in window._tasks if task.name == "自动化验收 · 晚间视频"), None)
    check("保存字段正确", saved is not None and saved.at.strftime("%H:%M:%S") == "20:15:30")
    check("保存提前量正确", saved is not None and saved.advance_seconds == 65)
    check("保存星期正确", saved is not None and saved.weekdays == {0, 2, 4})
    check("保存文件路径正确", saved is not None and saved.path == str(dropped_file))
    try:
        dropped_file.unlink()
    except OSError:
        pass

    # Edit -----------------------------------------------------------
    target = saved
    if target is not None:
        window.open_editor(target)
        QTest.qWait(250)
        editor2 = window._editor
        check("编辑弹窗打开", editor2 is not None)
        if editor2 is not None:
            editor2._name_edit.setText("自动化验收 · 已编辑")
            editor2._save()
            QTest.qWait(200)
            check("编辑替换不增加数量", len(window._tasks) == 5, f"actual={len(window._tasks)}")
            check("编辑名称已更新", any(task.name == "自动化验收 · 已编辑" for task in window._tasks))

    # Delete ---------------------------------------------------------
    edited = next((task for task in window._tasks if task.name == "自动化验收 · 已编辑"), None)
    if edited is not None:
        window.open_editor(edited)
        QTest.qWait(250)
        editor3 = window._editor
        if editor3 is not None:
            editor3._confirm_delete()
            check("删除需要二次确认", editor3.isVisible())
            editor3._confirm_delete()
            QTest.qWait(200)
            check("删除后回到 4 个任务", len(window._tasks) == 4, f"actual={len(window._tasks)}")

    # Theme ----------------------------------------------------------
    original_mode = "dark" if is_dark() else "light"
    window.toggle_theme()
    QTest.qWait(150)
    check("主题切换生效", (not is_dark()) if original_mode == "dark" else is_dark())
    window.toggle_theme()
    QTest.qWait(100)

    # Performance switch --------------------------------------------
    window._perf_switch.setChecked(True)
    QTest.qWait(100)
    check("高性能模式开启", performance_mode() is True)
    window._perf_switch.setChecked(False)
    QTest.qWait(100)
    check("高性能模式关闭", performance_mode() is False)

    # Toast ----------------------------------------------------------
    window.show_toast("自动化验收", "玻璃 Toast 已显示", "success")
    QTest.qWait(300)
    check("玻璃 Toast 可见", window._toast.isVisible())
    check("Toast 淡入完全", window._toast._opacity.opacity() > 0.95, f"opacity={window._toast._opacity.opacity():.2f}")
    window._toast.hide_animated()
    QTest.qWait(260)
    check("Toast 可淡出", not window._toast.isVisible())
    window.show_toast("自动化验收", "第二次 Toast 不会被旧动画误隐藏", "accent")
    QTest.qWait(300)
    check("第二次 Toast 可见", window._toast.isVisible())
    check("第二次 Toast 不透明", window._toast._opacity.opacity() > 0.95)
    window._toast.hide()

    # Responsive layout ---------------------------------------------
    window.resize(760, 430)
    QTest.qWait(250)
    check("窄窗口侧栏折叠", window._sidebar._compact is True)
    check("窄窗口隐藏右栏", not window._right_rail.isVisible())
    window.resize(1260, 790)
    QTest.qWait(250)
    check("恢复宽窗口布局", not window._sidebar._compact)

    # Cleanup --------------------------------------------------------
    window.close()
    QTest.qWait(100)
    app.quit()
    log_path = ROOT / "docs" / "p0a_smoke_test.log"
    with log_path.open("w", encoding="utf-8") as handle:
        handle.write(f"ChronoGlass P0-A smoke test\n")
        handle.write(f"timestamp: {datetime.now().isoformat(timespec='seconds')}\n")
        handle.write(f"result: {len(PASS)} passed, {len(FAIL)} failed\n\n")
        for name in PASS:
            handle.write(f"[PASS] {name}\n")
        for name in FAIL:
            handle.write(f"[FAIL] {name}\n")
    print(f"\nRESULT: {len(PASS)} passed, {len(FAIL)} failed", flush=True)
    print(f"log: {log_path}", flush=True)
    if FAIL:
        for name in FAIL:
            print(f"  failed: {name}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        raise SystemExit(2)
