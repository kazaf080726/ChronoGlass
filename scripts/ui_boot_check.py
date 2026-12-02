"""Quick P0-B UI boot smoke check; expanded later into acceptance tests."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chronoglass.core.config_store import ConfigStore
from chronoglass.core.models import AppConfig, Task
from chronoglass.core.occurrences import upcoming_occurrence
from chronoglass.ui.icons import make_app_icon
from chronoglass.ui.main_window import ChronoGlassMainWindow
from chronoglass.ui.theme import app_font, build_stylesheet, set_mode


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="chronoglass_ui_smoke_"))
    store = ConfigStore(tmp)
    config = AppConfig()
    store.save(config, reason="smoke seed")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setFont(app_font())
    app.setWindowIcon(make_app_icon())
    set_mode(config.theme)
    app.setStyleSheet(build_stylesheet())
    window = ChronoGlassMainWindow(store, config)
    window.show()
    QTest.qWait(800)
    print("tasks", len(window._tasks), "tray", window._tray is not None, "scheduler", window._scheduler is not None)
    print("qtfk_native", window._qtfk)
    print("config", store.config_path.exists())
    print("timer running", window._scheduler._running if window._scheduler else None)
    QTimer.singleShot(800, window._quit_app)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
