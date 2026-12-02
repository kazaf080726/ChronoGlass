"""Record a short P0-A motion preview (GIF) with no desktop distractions."""
from __future__ import annotations

import ctypes
import os
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QRect, QTimer, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from capture_final_p0a import CaptureStage, minimize_covering, restore_windows, set_topmost
from chronoglass.ui.icons import make_app_icon
from chronoglass.ui.main_window import ChronoGlassMainWindow
from chronoglass.ui.theme import app_font, build_stylesheet, set_mode, set_performance_mode

OUT = ROOT / "docs" / "images"
OUT.mkdir(parents=True, exist_ok=True)
TMP = Path(tempfile.mkdtemp(prefix="chronoglass_frames_"))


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
    QTest.qWait(100)
    window = ChronoGlassMainWindow()

    # Determine a fixed crop around where the window will land.
    screen = QGuiApplication.primaryScreen()
    window_rect = window.frameGeometry()
    margin = 26
    crop = QRect(
        max(0, window_rect.x() - margin),
        max(0, window_rect.y() - margin),
        min(screen.geometry().width() - max(0, window_rect.x() - margin), window_rect.width() + margin * 2),
        min(screen.geometry().height() - max(0, window_rect.y() - margin), window_rect.height() + margin * 2),
    )
    our_pid = int(ctypes.windll.kernel32.GetCurrentProcessId())
    minimized = minimize_covering(crop, our_pid)
    QTest.qWait(150)

    frames: list = []
    frame_index = 0
    capture_timer = QTimer()
    capture_timer.setTimerType(Qt.TimerType.PreciseTimer)
    capture_timer.setInterval(100)

    def capture_frame() -> None:
        nonlocal frame_index
        pix = screen.grabWindow(0).copy(crop)
        img = pix.toImage().copy()
        frames.append(img)
        frame_index += 1

    capture_timer.timeout.connect(capture_frame)
    capture_timer.start()

    window.show()
    window.raise_()
    window.activateWindow()
    set_topmost(int(window.winId()))

    first_card = None
    if window._cards:
        first_card = next(iter(window._cards.values()))

    def hover_on() -> None:
        if first_card is not None:
            first_card._animate_hover(1.0)

    def hover_off() -> None:
        if first_card is not None:
            first_card._animate_hover(0.0)

    def open_editor() -> None:
        window.open_editor(None)
        editor = window._editor
        if editor is not None:
            editor._name_edit.setText("周一晨会 · 项目汇报")
            editor._file_zone.set_path(r"D:\Presentations\Q4-产品路线图.pptx")
            editor._time_edit.setText("18:30:00")
            editor._weekdays.set_selected_days({0, 1, 2, 3, 4})
            editor._advance_seconds.setValue(30)
            set_topmost(int(editor.winId()))

    def close_editor() -> None:
        if window._editor is not None:
            window._editor.reject()

    def show_toast() -> None:
        window.show_toast("任务已保存", "项目汇报 · Q4 路线图已加入调度", "success", duration=2200)

    def finish() -> None:
        capture_timer.stop()
        capture_frame()
        QTest.qWait(80)
        restore_windows(minimized)
        stage.close()
        window.close()
        QTest.qWait(100)
        app.quit()

    QTimer.singleShot(900, hover_on)
    QTimer.singleShot(1400, hover_off)
    QTimer.singleShot(1700, open_editor)
    QTimer.singleShot(3100, close_editor)
    QTimer.singleShot(3400, show_toast)
    QTimer.singleShot(4500, finish)

    app.exec()

    paths: list[Path] = []
    try:
        from PIL import Image

        for index, image in enumerate(frames):
            path = TMP / f"frame_{index:03d}.png"
            image.save(str(path), "PNG")
            paths.append(path)
        images = []
        for path in paths:
            with Image.open(path) as img:
                images.append(img.convert("RGB").resize((760, 486), Image.Resampling.LANCZOS))
        if not images:
            raise RuntimeError("no frames captured")
        # 10 fps source -> 5 fps GIF keeps the file small enough to share while
        # preserving the fade, hover, editor and toast sequence.
        sampled = images[::2]
        palette_images = [
            image.convert("P", palette=Image.Palette.ADAPTIVE, colors=128)
            for image in sampled
        ]
        gif_path = OUT / "p0a_motion.gif"
        palette_images[0].save(
            gif_path,
            save_all=True,
            append_images=palette_images[1:],
            duration=200,
            loop=0,
            optimize=True,
            disposal=2,
        )
        print(f"gif: {gif_path} size={gif_path.stat().st_size} frames={len(palette_images)}", flush=True)
    finally:
        for path in paths:
            try:
                path.unlink()
            except OSError:
                pass
        try:
            TMP.rmdir()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
