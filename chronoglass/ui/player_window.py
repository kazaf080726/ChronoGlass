"""The optional built-in audio/video player window (P1)."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .icons import make_app_icon
from .theme import make_font, rgba, theme
from .widgets import IconButton

logger = logging.getLogger(__name__)


class AudioArt(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._title = "音频播放"
        self._subtitle = "ChronoGlass Player"

    def set_text(self, title: str, subtitle: str) -> None:
        self._title = title
        self._subtitle = subtitle
        self.update()

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        painter.fillRect(rect, QColor("#070A10"))
        radius = min(rect.width(), rect.height()) * 0.32
        center = rect.center()
        glow = QRectF(center.x() - radius, center.y() - radius - 30, radius * 2, radius * 2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(123, 155, 255, 45))
        painter.drawEllipse(glow)
        painter.setBrush(QColor(97, 227, 208, 38))
        painter.drawEllipse(glow.adjusted(radius * 0.22, radius * 0.22, -radius * 0.22, -radius * 0.22))
        painter.setBrush(QColor(8, 13, 22, 210))
        painter.drawEllipse(glow.adjusted(radius * 0.38, radius * 0.38, -radius * 0.38, -radius * 0.38))
        painter.setPen(QColor("#F5F8FE"))
        painter.setFont(make_font(24, QFont.Weight.DemiBold, display=True))
        painter.drawText(
            QRectF(rect.left() + 30, center.y() + radius * 0.72, rect.width() - 60, 44),
            Qt.AlignmentFlag.AlignCenter,
            "♪",
        )
        painter.setFont(make_font(15, QFont.Weight.DemiBold))
        painter.drawText(
            QRectF(rect.left() + 40, center.y() + radius * 0.72 + 54, rect.width() - 80, 30),
            Qt.AlignmentFlag.AlignCenter,
            self._title,
        )
        painter.setPen(QColor("#9CAABD"))
        painter.setFont(make_font(11))
        painter.drawText(
            QRectF(rect.left() + 40, center.y() + radius * 0.72 + 86, rect.width() - 80, 24),
            Qt.AlignmentFlag.AlignCenter,
            self._subtitle,
        )


class PlayerWindow(QWidget):
    closed_by_user = Signal()
    end_of_media = Signal()
    media_error = Signal(str)
    loop_changed = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ChronoGlass 播放器")
        self.setWindowIcon(make_app_icon())
        self.setMinimumSize(760, 500)
        self.resize(960, 640)
        self.setStyleSheet("QWidget { background: #070A10; color: #F5F8FE; }")
        self._closing = False
        self._suppress_close_signal = False
        self._fade_timer: QTimer | None = None
        self._fade_elapsed = 0
        self._fade_total = 0
        self._fade_target = 60
        self._position_timer = QTimer(self)
        self._position_timer.setInterval(250)
        self._position_timer.timeout.connect(self._update_position)
        self._seeking = False

        self._player = QMediaPlayer(self)
        self._audio = QAudioOutput(self)
        self._player.setAudioOutput(self._audio)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self._stack = QStackedWidget()
        self._video = QVideoWidget()
        self._video.setStyleSheet("background: #000;")
        self._audio_art = AudioArt()
        self._stack.addWidget(self._video)
        self._stack.addWidget(self._audio_art)
        root.addWidget(self._stack, 1)

        bar = QWidget()
        bar.setFixedHeight(82)
        bar.setStyleSheet(
            "QWidget { background: rgba(8, 13, 22, 242); }"
            "QLabel { color: #F5F8FE; }"
        )
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(16, 8, 16, 8)
        bar_layout.setSpacing(10)
        self._play_button = IconButton("pause", tooltip="播放/暂停（空格）", size=36, icon_size=16)
        self._play_button.clicked.connect(self.toggle_play)
        bar_layout.addWidget(self._play_button)
        self._time_label = QLabel("00:00 / 00:00")
        self._time_label.setFont(make_font(10))
        self._time_label.setMinimumWidth(105)
        bar_layout.addWidget(self._time_label)
        self._seek = QSlider(Qt.Orientation.Horizontal)
        self._seek.setRange(0, 0)
        self._seek.sliderPressed.connect(self._begin_seek)
        self._seek.sliderReleased.connect(self._end_seek)
        self._seek.valueChanged.connect(self._on_seek_value)
        bar_layout.addWidget(self._seek, 1)
        self._title_label = QLabel("")
        self._title_label.setFont(make_font(11, QFont.Weight.DemiBold))
        self._title_label.setMinimumWidth(170)
        self._title_label.setMaximumWidth(300)
        self._title_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        bar_layout.addWidget(self._title_label)
        volume_label = QLabel("音量")
        volume_label.setStyleSheet("color: #9CAABD;")
        bar_layout.addWidget(volume_label)
        self._volume = QSlider(Qt.Orientation.Horizontal)
        self._volume.setRange(0, 100)
        self._volume.setValue(60)
        self._volume.setFixedWidth(90)
        self._volume.valueChanged.connect(self._on_volume)
        bar_layout.addWidget(self._volume)
        self._loop_button = QPushButton("循环")
        self._loop_button.setCheckable(True)
        self._loop_button.setFixedSize(52, 30)
        self._loop_button.setFont(make_font(10))
        self._loop_button.setStyleSheet(
            "QPushButton { border: 1px solid rgba(255,255,255,0.18); border-radius: 8px; "
            "background: rgba(255,255,255,0.06); color: #9CAABD; }"
            "QPushButton:checked { color: #07101E; background: #61E3D0; border-color: #61E3D0; }"
        )
        self._loop_button.toggled.connect(self._on_loop_toggled)
        bar_layout.addWidget(self._loop_button)
        self._fullscreen_button = IconButton("monitor", tooltip="全屏（双击画面 / Esc 退出）", size=32, icon_size=15)
        self._fullscreen_button.clicked.connect(self.toggle_fullscreen)
        bar_layout.addWidget(self._fullscreen_button)
        self._close_button = IconButton("close", tooltip="关闭播放器", size=32, icon_size=14)
        self._close_button.clicked.connect(self.close)
        bar_layout.addWidget(self._close_button)
        root.addWidget(bar)

        self._player.mediaStatusChanged.connect(self._on_media_status)
        self._player.errorOccurred.connect(self._on_error)
        self._player.playbackStateChanged.connect(self._on_playback_state)
        self._player.durationChanged.connect(self._on_duration)
        self._player.positionChanged.connect(self._on_position)
        self._esc = QShortcut(QKeySequence("Esc"), self)
        self._esc.activated.connect(self._escape)
        self._space = QShortcut(QKeySequence("Space"), self)
        self._space.activated.connect(self.toggle_play)
        self._full_shortcut = QShortcut(QKeySequence("F"), self)
        self._full_shortcut.activated.connect(self.toggle_fullscreen)

    # ------------------------------------------------------------------
    # Playback API used by PlaybackService
    # ------------------------------------------------------------------

    @property
    def loop_enabled(self) -> bool:
        return self._loop_button.isChecked()

    def set_loop(self, enabled: bool) -> None:
        self._loop_button.blockSignals(True)
        self._loop_button.setChecked(bool(enabled))
        self._loop_button.blockSignals(False)

    def set_playlist_position(self, index: int, total: int) -> None:
        self._title_label.setText(f"{index + 1} / {total}" if total else "")

    def set_track_title(self, title: str) -> None:
        self.setWindowTitle(f"ChronoGlass 播放器 · {title}")
        self._audio_art.set_text(title, "ChronoGlass · 内置播放器")
        self._title_label.setText(title)

    def play_file(self, path: str, *, is_video: bool) -> None:
        self._stack.setCurrentWidget(self._video if is_video else self._audio_art)
        self._video.setVisible(is_video)
        self._audio_art.setVisible(not is_video)
        source = QUrl.fromLocalFile(str(Path(path)))
        self._player.setSource(source)
        self._player.play()
        self._position_timer.start()

    def stop(self) -> None:
        self._position_timer.stop()
        self._player.stop()
        self._player.setSource(QUrl())

    def shutdown(self) -> None:
        """Close without treating it as the user pressing the close button."""
        self._suppress_close_signal = True
        self.stop()
        self.close()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.isFullScreen():
            self.showNormal()
        self._stop_fade()
        self._position_timer.stop()
        self._player.stop()
        if not self._closing and not self._suppress_close_signal:
            self._closing = True
            self.closed_by_user.emit()
            self._closing = False
        event.accept()

    def set_initial_volume(self, percent: int, fade_seconds: int) -> None:
        self._volume.blockSignals(True)
        self._volume.setValue(max(0, min(100, int(percent))))
        self._volume.blockSignals(False)
        self._audio.setVolume(0.0 if fade_seconds > 0 else max(0, percent) / 100.0)
        if fade_seconds > 0:
            self._fade_to(percent, fade_seconds)

    def _fade_to(self, target: int, seconds: int) -> None:
        self._stop_fade()
        self._fade_target = max(0, min(100, int(target)))
        self._fade_total = max(1, int(seconds * 1000))
        self._fade_elapsed = 0
        self._fade_timer = QTimer(self)
        self._fade_timer.setInterval(50)
        self._fade_timer.timeout.connect(self._fade_step)
        self._fade_timer.start()

    def _fade_step(self) -> None:
        if self._fade_timer is None:
            return
        self._fade_elapsed += 50
        ratio = min(1.0, self._fade_elapsed / self._fade_total)
        value = int(self._fade_target * ratio)
        self._audio.setVolume(value / 100.0)
        self._volume.blockSignals(True)
        self._volume.setValue(value)
        self._volume.blockSignals(False)
        if ratio >= 1.0:
            self._stop_fade()

    def _stop_fade(self) -> None:
        if self._fade_timer is not None:
            self._fade_timer.stop()
            self._fade_timer.deleteLater()
            self._fade_timer = None

    def show_on_screen(self, screen, fullscreen: bool) -> None:
        self.show()
        handle = self.windowHandle()
        if handle is not None and screen is not None:
            handle.setScreen(screen)
        if fullscreen:
            if screen is not None:
                self.setGeometry(screen.geometry())
            self.showFullScreen()
        else:
            if screen is not None:
                geo = screen.availableGeometry()
                self.resize(min(960, geo.width() - 40), min(640, geo.height() - 40))
                self.move(geo.center() - self.rect().center())
            self.showNormal()

    # ------------------------------------------------------------------
    # Controls
    # ------------------------------------------------------------------

    def toggle_play(self) -> None:
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        else:
            self._player.play()

    def toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _escape(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.close()

    def _begin_seek(self) -> None:
        self._seeking = True

    def _end_seek(self) -> None:
        self._player.setPosition(self._seek.value())
        self._seeking = False

    def _on_seek_value(self, value: int) -> None:
        if self._seeking:
            return
        # Programmatic position updates must not cause a seek loop.
        if abs(value - self._player.position()) > 1200:
            self._player.setPosition(value)

    def _on_volume(self, value: int) -> None:
        self._stop_fade()
        self._audio.setVolume(value / 100.0)

    def _on_loop_toggled(self, enabled: bool) -> None:
        self.loop_changed.emit(bool(enabled))

    def _on_media_status(self, status) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self._position_timer.stop()
            self.end_of_media.emit()

    def _on_error(self, error, message: str) -> None:
        if error != QMediaPlayer.Error.NoError:
            logger.error("Player error: %s (%s)", message, error)
            self.media_error.emit(message or str(error))

    def _on_playback_state(self, state) -> None:
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self._play_button.set_icon("pause" if playing else "play")
        self._play_button.setToolTip("暂停（空格）" if playing else "播放（空格）")

    def _on_duration(self, duration: int) -> None:
        self._seek.setRange(0, max(0, duration))
        self._update_time_labels()

    def _on_position(self, position: int) -> None:
        if not self._seeking:
            self._seek.blockSignals(True)
            self._seek.setValue(position)
            self._seek.blockSignals(False)
        self._update_time_labels()

    def _update_position(self) -> None:
        self._update_time_labels()

    def _update_time_labels(self) -> None:
        position = self._player.position()
        duration = self._player.duration()
        self._time_label.setText(f"{self._fmt(position)} / {self._fmt(duration)}")

    @staticmethod
    def _fmt(ms: int) -> str:
        seconds = max(0, int(ms // 1000))
        minutes, secs = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        if hours:
            return f"{hours:02d}:{minutes:02d}:{secs:02d}"
        return f"{minutes:02d}:{secs:02d}"

    # ------------------------------------------------------------------
    # Window events
    # ------------------------------------------------------------------

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._stack.currentWidget() is self._video:
            self.toggle_fullscreen()
        super().mouseDoubleClickEvent(event)
