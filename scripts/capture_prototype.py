"""Capture iteration helper: main + editor screenshots, no user interaction needed."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QPoint, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chronoglass.ui.icons import make_app_icon
from chronoglass.ui.main_window import ChronoGlassMainWindow
from chronoglass.ui.theme import app_font, build_stylesheet, set_mode

OUT = ROOT / "docs" / "images"
OUT.mkdir(parents=True, exist_ok=True)

try:
    import ctypes

    _user32 = ctypes.windll.user32
except Exception:  # pragma: no cover
    _user32 = None


def set_topmost(widget, topmost: bool = True) -> None:
    if _user32 is None:
        return
    try:
        hwnd = int(widget.winId())
        insert_after = -1 if topmost else -2  # HWND_TOPMOST / HWND_NOTOPMOST
        _user32.SetWindowPos(hwnd, insert_after, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
        _user32.SetForegroundWindow(hwnd)
    except Exception:
        pass



def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(app_font())
    app.setWindowIcon(make_app_icon())
    set_mode("dark")
    app.setStyleSheet(build_stylesheet())
    window = ChronoGlassMainWindow()
    window.show()
    window.raise_()
    window.activateWindow()
    set_topmost(window, True)

    def grab_screen(name: str, widget) -> None:
        screen = QApplication.primaryScreen()
        pix = screen.grabWindow(0)
        rect = widget.frameGeometry()
        margin = 30
        x = max(0, rect.x() - margin)
        y = max(0, rect.y() - margin)
        w = min(screen.geometry().width() - x, rect.width() + margin * 2)
        h = min(screen.geometry().height() - y, rect.height() + margin * 2)
        pix.copy(x, y, w, h).save(str(OUT / name), "PNG")
        print(f"saved {OUT / name} {w}x{h}", flush=True)

    def grab_widget(name: str, widget) -> None:
        pix = widget.grab()
        pix.save(str(OUT / name), "PNG")
        print(f"saved {OUT / name} {pix.width()}x{pix.height()}", flush=True)

    def open_editor() -> None:
        print("opening editor", flush=True)
        window.open_editor(None)

    def capture_main() -> None:
        grab_screen("p0a_main_dark_raw.png", window)
        grab_widget("p0a_main_dark_widget.png", window)

    def capture_editor() -> None:
        editor = window._editor
        if editor is None:
            print("EDITOR IS NONE", flush=True)
        else:
            set_topmost(editor, True)
            print(f"editor geometry={editor.geometry()} visible={editor.isVisible()}", flush=True)
            try:
                print(
                    "time field:",
                    editor._time_edit.text(),
                    editor._time_edit.isVisible(),
                    editor._time_edit.size(),
                    editor._time_edit.palette().color(editor._time_edit.foregroundRole()).name(),
                    flush=True,
                )
            except Exception as exc:
                print("time diagnostic failed", exc, flush=True)
            grab_screen("p0a_editor_dark_raw.png", editor)
            grab_widget("p0a_editor_dark_widget.png", editor)

    QTimer.singleShot(1600, capture_main)
    QTimer.singleShot(2200, open_editor)
    QTimer.singleShot(3500, capture_editor)
    QTimer.singleShot(4300, app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
