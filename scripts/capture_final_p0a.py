"""Generate the final P0-A visual evidence images on a controlled stage."""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QLinearGradient, QPainter, QRadialGradient
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chronoglass.ui.icons import make_app_icon
from chronoglass.ui.main_window import ChronoGlassMainWindow
from chronoglass.ui.painting import noise_pixmap
from chronoglass.ui.theme import app_font, build_stylesheet, set_mode, set_performance_mode

OUT = ROOT / "docs" / "images"
OUT.mkdir(parents=True, exist_ok=True)

user32 = ctypes.windll.user32
EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
SW_MINIMIZE = 6
SW_RESTORE = 9
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080


class CaptureStage(QWidget):
    """A quiet, presentation-only background so screenshots show the product."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        screen = QGuiApplication.primaryScreen().geometry()
        self.setGeometry(screen)
        self._light = False
        self._noise = noise_pixmap()

    def set_light(self, light: bool) -> None:
        self._light = light
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        if self._light:
            gradient.setColorAt(0, QColor("#EEF3FB"))
            gradient.setColorAt(0.55, QColor("#E4ECF7"))
            gradient.setColorAt(1, QColor("#DDE7F5"))
        else:
            gradient.setColorAt(0, QColor("#060A11"))
            gradient.setColorAt(0.55, QColor("#0A111B"))
            gradient.setColorAt(1, QColor("#070B12"))
        painter.fillRect(rect, gradient)
        blobs = (
            ("#173C78", QPointF(rect.width() * 0.20, rect.height() * 0.18), rect.width() * 0.42, 58 if not self._light else 20),
            ("#0E4B45", QPointF(rect.width() * 0.82, rect.height() * 0.28), rect.width() * 0.34, 42 if not self._light else 16),
            ("#39204E", QPointF(rect.width() * 0.68, rect.height() * 0.88), rect.width() * 0.42, 34 if not self._light else 12),
        )
        for color, center, radius, alpha in blobs:
            radial = QRadialGradient(center, radius)
            c = QColor(color)
            c.setAlpha(alpha)
            radial.setColorAt(0, c)
            c2 = QColor(color)
            c2.setAlpha(0)
            radial.setColorAt(1, c2)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(radial)
            painter.drawEllipse(center, radius, radius * 0.72)
        painter.setOpacity(0.032 if not self._light else 0.02)
        painter.drawTiledPixmap(self.rect(), self._noise)
        painter.setOpacity(1.0)


def window_rect(hwnd: int) -> QRect:
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return QRect(rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)


def process_id(hwnd: int) -> int:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def class_name(hwnd: int) -> str:
    buffer = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buffer, 256)
    return buffer.value


def minimize_covering(target: QRect, our_pid: int) -> list[int]:
    handles: list[int] = []
    shell_classes = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW"}

    def callback(hwnd, _lparam):
        try:
            if not user32.IsWindowVisible(hwnd):
                return True
            if process_id(hwnd) == our_pid:
                return True
            if class_name(hwnd) in shell_classes:
                return True
            if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
                return True
            rect = window_rect(hwnd)
            if rect.width() < 120 or rect.height() < 80:
                return True
            if not rect.intersects(target):
                return True
            if user32.IsIconic(hwnd):
                return True
            user32.ShowWindow(hwnd, SW_MINIMIZE)
            handles.append(hwnd)
        except Exception:
            pass
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    return handles


def restore_windows(handles: list[int]) -> None:
    for hwnd in handles:
        try:
            user32.ShowWindow(hwnd, SW_RESTORE)
        except Exception:
            pass


def set_topmost(hwnd: int) -> None:
    try:
        user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
        user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def crop_screen(widget, name: str, margin: int = 24) -> None:
    screen = QGuiApplication.primaryScreen()
    full = screen.grabWindow(0)
    rect = widget.frameGeometry()
    x = max(0, rect.x() - margin)
    y = max(0, rect.y() - margin)
    w = min(screen.geometry().width() - x, rect.width() + margin * 2)
    h = min(screen.geometry().height() - y, rect.height() + margin * 2)
    full.copy(x, y, w, h).save(str(OUT / name), "PNG")
    print(f"captured {name} {w}x{h}", flush=True)


def grab_widget(widget, name: str) -> None:
    pix = widget.grab()
    pix.save(str(OUT / name), "PNG")
    print(f"captured {name} {pix.width()}x{pix.height()}", flush=True)


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(app_font())
    app.setWindowIcon(make_app_icon())
    set_mode("dark")
    set_performance_mode(False)
    app.setStyleSheet(build_stylesheet())

    stage = CaptureStage()
    stage.show()
    stage.lower()
    QTest.qWait(120)

    window = ChronoGlassMainWindow()
    window.show()
    window.raise_()
    window.activateWindow()
    QTest.qWait(700)
    our_pid = int(ctypes.windll.kernel32.GetCurrentProcessId())
    set_topmost(int(window.winId()))
    hidden: list[list[int]] = [minimize_covering(window.frameGeometry(), our_pid)]
    QTest.qWait(300)

    # Dark main, hover and toast.
    crop_screen(window, "p0a_main_dark.png")
    grab_widget(window, "p0a_main_dark_client.png")

    # All-paused state.
    window.toggle_pause_all()
    QTest.qWait(280)
    window._toast.hide()
    QTest.qWait(100)
    crop_screen(window, "p0a_main_dark_paused.png")
    window.toggle_pause_all()
    QTest.qWait(280)
    window._toast.hide()
    QTest.qWait(100)

    first_card = next(iter(window._cards.values()))
    first_card._animate_hover(1.0)
    QTest.qWait(300)
    crop_screen(window, "p0a_main_dark_hover.png")
    first_card._animate_hover(0.0)
    QTest.qWait(180)

    window.show_toast("任务已保存", "项目汇报 · Q4 路线图已加入调度", "success", duration=5000)
    QTest.qWait(350)
    crop_screen(window, "p0a_main_dark_toast.png")
    window._toast.hide()
    QTest.qWait(100)

    # Dark editor.
    window.open_editor(None)
    QTest.qWait(500)
    editor = window._editor
    if editor is None:
        print("ERROR: editor did not open", flush=True)
        return 2
    editor._name_edit.setText("周一晨会 · 项目汇报")
    editor._file_zone.set_path(r"D:\Presentations\Q4-产品路线图.pptx")
    editor._time_edit.setText("18:30:00")
    editor._weekdays.set_selected_days({0, 1, 2, 3, 4})
    editor._advance_minutes.setValue(0)
    editor._advance_seconds.setValue(30)
    editor._grace_minutes.setValue(5)
    set_topmost(int(editor.winId()))
    hidden.append(minimize_covering(editor.frameGeometry(), our_pid))
    QTest.qWait(300)
    crop_screen(editor, "p0a_editor_dark.png", margin=26)
    grab_widget(editor, "p0a_editor_dark_client.png")
    editor.reject()
    QTest.qWait(300)

    # Light theme, clean and with a toast.
    stage.set_light(True)
    window.toggle_theme()
    QTest.qWait(500)
    window._toast.hide()
    QTest.qWait(150)
    set_topmost(int(window.winId()))
    hidden.append(minimize_covering(window.frameGeometry(), our_pid))
    QTest.qWait(300)
    crop_screen(window, "p0a_main_light.png")
    grab_widget(window, "p0a_main_light_client.png")
    window.show_toast("已切换到浅色主题", "Mica 与界面 token 已同步。", "success", duration=5000)
    QTest.qWait(350)
    crop_screen(window, "p0a_main_light_toast.png")
    window._toast.hide()
    QTest.qWait(100)

    # Light editor.
    window.open_editor(None)
    QTest.qWait(500)
    editor_light = window._editor
    if editor_light is not None:
        editor_light._name_edit.setText("周三晚间 · 英语听力")
        editor_light._file_zone.set_path(r"D:\Media\English\weekly-listening.mp3")
        editor_light._time_edit.setText("21:10:00")
        editor_light._weekdays.set_selected_days({0, 2, 4})
        editor_light._advance_minutes.setValue(0)
        editor_light._advance_seconds.setValue(45)
        set_topmost(int(editor_light.winId()))
        hidden.append(minimize_covering(editor_light.frameGeometry(), our_pid))
        QTest.qWait(300)
        crop_screen(editor_light, "p0a_editor_light.png", margin=26)
        grab_widget(editor_light, "p0a_editor_light_client.png")
        editor_light.reject()
        QTest.qWait(300)

    for handles in hidden:
        restore_windows(handles)
    stage.close()
    window.close()
    QTest.qWait(200)
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
