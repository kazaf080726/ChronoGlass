"""P0-B integration smoke test.

This exercises the real main window, config store, scheduler, editor precheck
and persistence with a temporary data directory.  File launching is stubbed so
the test never opens unrelated desktop applications; the actual default-program
launch is verified separately in the acceptance run.
"""
from __future__ import annotations

import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chronoglass.core.config_store import ConfigStore
from chronoglass.core.launcher import LaunchResult
from chronoglass.core.log_setup import setup_logging
from chronoglass.core.models import AppConfig
from chronoglass.ui.icons import make_app_icon
from chronoglass.ui.main_window import ChronoGlassMainWindow
from chronoglass.ui.theme import app_font, build_stylesheet, set_mode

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
    tmp = Path(tempfile.mkdtemp(prefix="chronoglass_p0b_"))
    data_dir = tmp / "data"
    logs_dir = tmp / "logs"
    setup_logging(logs_dir, console=True)
    store = ConfigStore(data_dir)
    store.save(AppConfig(), reason="smoke seed")

    media = tmp / "P0-B 验收测试.txt"
    media.write_text("ChronoGlass P0-B acceptance test\n", encoding="utf-8")
    missing = tmp / "已拆除的测试文件.mp4"

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setFont(app_font())
    app.setWindowIcon(make_app_icon())
    set_mode("dark")
    app.setStyleSheet(build_stylesheet())

    window = ChronoGlassMainWindow(store, store.load())
    launched: list[str] = []

    def fake_launcher(path: str) -> LaunchResult:
        launched.append(path)
        return LaunchResult(True, "stub-open-ok")

    window._scheduler.launcher = fake_launcher
    window.show()
    QTest.qWait(500)
    check("主窗口启动", window.isVisible())
    check("托盘初始化", window._tray is not None)
    check("调度器已启动", window._scheduler is not None and window._scheduler.is_running())
    check(
        "托盘菜单下一次触发",
        window._next_action is not None and "下一次触发" in window._next_action.text(),
        window._next_action.text() if window._next_action else "",
    )

    # Save precheck: editor stays open, task is not persisted, callback fires.
    precheck_events: list[tuple[str, str]] = []
    window.open_editor(None)
    QTest.qWait(300)
    editor = window._editor
    check("编辑器打开", editor is not None)
    if editor is None:
        raise RuntimeError("editor did not open")
    editor.save_precheck_failed.connect(lambda name, path: precheck_events.append((name, path)))
    editor._name_edit.setText("预检失败任务")
    editor._file_zone.set_path(str(missing))
    editor._time_edit.setText((datetime.now() + timedelta(minutes=1)).strftime("%H:%M:%S"))
    editor._repeat_combo.setCurrentIndex(1)  # daily
    editor._advance_seconds.setValue(0)
    editor._save()
    QTest.qWait(150)
    check("保存预检拦截缺失文件", len(window._tasks) == 0)
    check("保存预检弹窗未关闭", editor.isVisible())
    check("保存预检回调触发", len(precheck_events) == 1)
    check("保存预检提示存在", "不存在" in editor._error.text(), editor._error.text())

    # Fix and save a valid, soon-due task. The scheduler uses a stubbed launcher.
    editor._name_edit.setText("P0-B 集成测试")
    editor._file_zone.set_path(str(media))
    editor._time_edit.setText((datetime.now() + timedelta(seconds=2)).strftime("%H:%M:%S"))
    editor._start_date.setDate(editor._start_date.date().currentDate())
    editor._end_date.setDate(editor._end_date.date().currentDate().addDays(1))
    editor._grace_minutes.setValue(1)
    editor._repeat_combo.setCurrentIndex(1)  # daily
    launched.clear()
    editor._test_open()
    QTest.qWait(120)
    check("编辑器测试打开立即执行", launched == [str(media)], f"launched={launched}")
    launched.clear()
    editor._save()
    QTest.qWait(300)
    check("任务保存到内存", len(window._tasks) == 1)
    saved = window._tasks[0] if window._tasks else None
    check("任务保存到配置", saved is not None and store.load().tasks and store.load().tasks[0].name == "P0-B 集成测试")

    # Wait for the scheduler tick (500ms cadence) and the due time.
    QTest.qWait(3200)
    check("调度器实际触发文件", launched == [str(media)], f"launched={launched}")
    check("触发后写入 state.json", (data_dir / "state.json").exists())

    log_text = (logs_dir / "chronoglass.log").read_text(encoding="utf-8", errors="replace")
    check("日志记录计划/实际/结果", "scheduled=" in log_text and "actual=" in log_text and "result=opened" in log_text)

    # Test-open path uses the same scheduler service.
    launched.clear()
    window._test_task(saved.id if saved else "")
    QTest.qWait(100)
    check("测试打开立即执行", launched == [str(media)], f"launched={launched}")

    # Edit through the real dialog and verify persistence.
    current = window._tasks[0] if window._tasks else None
    if current is not None:
        window.open_editor(current)
        QTest.qWait(250)
        edit_dialog = window._editor
        if edit_dialog is not None:
            edit_dialog._name_edit.setText("P0-B 集成测试 · 已编辑")
            edit_dialog._save()
            QTest.qWait(250)
            check("编辑任务持久化", store.load().tasks[0].name == "P0-B 集成测试 · 已编辑")

    # Pause/resume persisted.
    window.toggle_pause_all()
    QTest.qWait(200)
    check("全部暂停已持久化", store.load().paused is True)
    check("托盘暂停文字同步", window._pause_action.text() == "恢复调度")
    window.toggle_pause_all()
    QTest.qWait(200)
    check("恢复调度已持久化", store.load().paused is False)
    check("托盘恢复文字同步", window._pause_action.text() == "全部暂停")

    # Config backup count.
    backups = store.backup_paths()
    check("自动备份最多 3 版", len(backups) <= 3, f"actual={len(backups)}")

    # Config export/import through the real UI methods.
    export_file = tmp / "P0-B-export.json"
    old_save = QFileDialog.getSaveFileName
    old_open = QFileDialog.getOpenFileName
    try:
        QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(export_file), "JSON"))
        window.export_config()
        QTest.qWait(100)
        check("UI 导出配置文件", export_file.exists())
        window._tasks = []
        window._save_config("test clear for import")
        check("清空后配置无任务", len(store.load().tasks) == 0)
        QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(export_file), "JSON"))
        window.import_config()
        QTest.qWait(300)
        check(
            "UI 导入配置恢复任务",
            len(window._tasks) == 1 and window._tasks[0].name == "P0-B 集成测试 · 已编辑",
        )
        check("导入后配置持久化", len(store.load().tasks) == 1)
    finally:
        QFileDialog.getSaveFileName = old_save
        QFileDialog.getOpenFileName = old_open

    # Close-to-tray behavior.
    window.close()
    QTest.qWait(150)
    check("关闭窗口隐藏到托盘", not window.isVisible() and window._tray is not None)

    # A second config load sees the persisted task, modelling a restart.
    reloaded = ConfigStore(data_dir).load()
    check(
        "重启后任务仍存在",
        len(reloaded.tasks) == 1 and reloaded.tasks[0].name == "P0-B 集成测试 · 已编辑",
    )
    if reloaded.tasks:
        window._on_task_delete(reloaded.tasks[0].id)
        QTest.qWait(200)
        check("删除任务持久化", len(store.load().tasks) == 0)

    window._quit_app()
    QTest.qWait(300)
    log_path = ROOT / "docs" / "p0b_smoke_test.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8") as handle:
        handle.write("ChronoGlass P0-B integration smoke test\n")
        handle.write(f"timestamp: {datetime.now().isoformat(timespec='seconds')}\n")
        handle.write(f"temp: {tmp}\n")
        handle.write(f"result: {len(PASS)} passed, {len(FAIL)} failed\n\n")
        for name in PASS:
            handle.write(f"[PASS] {name}\n")
        for name in FAIL:
            handle.write(f"[FAIL] {name}\n")
    print(f"\nRESULT: {len(PASS)} passed, {len(FAIL)} failed", flush=True)
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
