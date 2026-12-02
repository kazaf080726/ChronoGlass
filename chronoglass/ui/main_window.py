"""The main ChronoGlass window used by the P0-A visual prototype.

The shell uses qtframelesskit (Mica + native rounded corners) when available.
If the library or DWM path fails, the window falls back to a regular Qt window
instead of crashing; the same content is then drawn without native backdrop.
"""

from __future__ import annotations

import logging
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from ..core import autostart as autostart_service
from ..core import updater
from ..core.config_store import ConfigError, ConfigStore
from ..core.hotkeys import HotkeyManager
from ..core.launcher import LaunchResult, open_with_default, validate_target
from ..core.models import AppConfig, Task
from ..core.notifications import Notifier
from ..core.occurrences import first_upcoming, upcoming_occurrence, within_grace
from ..core.scheduler import Scheduler
from ..core.state_store import StateStore
from ..playback_service import PlaybackService
from ..platform_info import detect_platform
from ..version import APP_TITLE, __version__
from .icons import draw_icon, make_app_icon
from .painting import paint_surface, paint_window_body
from .prototype_data import format_countdown
from .theme import (
    build_stylesheet,
    is_dark,
    make_font,
    mode as theme_mode,
    performance_mode,
    qcolor,
    set_mode,
    set_performance_mode,
    theme,
)
from .update_dialog import UpdateDialog
from .update_worker import UpdateCheckWorker
from .widgets import (
    BrandMark,
    CountdownRing,
    ElidedLabel,
    GlassButton,
    GlassCard,
    GlassToast,
    GlassWindowBody,
    IconButton,
    IconText,
    ModalBackdrop,
    SegmentedControl,
    StatusPill,
    ToggleSwitch,
    apply_theme_recursive,
    muted_label,
)

logger = logging.getLogger(__name__)

try:  # optional native shell; failure is handled at runtime
    if os.environ.get("CHRONOGLASS_FORCE_QT_FALLBACK") == "1":
        raise RuntimeError("forced Qt fallback via CHRONOGLASS_FORCE_QT_FALLBACK")
    from qtframelesskit import FramelessMicaMainWindow, WindowCornerPreference

    QTFK_AVAILABLE = True
    QTFK_IMPORT_ERROR = ""
except Exception as exc:  # pragma: no cover - exercised by the fallback probe
    FramelessMicaMainWindow = QMainWindow  # type: ignore[assignment,misc]
    WindowCornerPreference = None  # type: ignore[assignment]
    QTFK_AVAILABLE = False
    QTFK_IMPORT_ERROR = str(exc)
    logger.warning("qtframelesskit unavailable, using Qt fallback: %s", exc)

_NATIVE_BASE = FramelessMicaMainWindow if QTFK_AVAILABLE else QMainWindow


class StatusDot(QWidget):
    def __init__(self, tone: str = "success", parent: QWidget | None = None, size: int = 8) -> None:
        super().__init__(parent)
        self._tone = tone
        self._size = size
        self.setFixedSize(size + 4, size + 4)

    def set_tone(self, tone: str) -> None:
        self._tone = tone
        self.update()

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = theme()
        color = QColor(
            {
                "success": t.success,
                "warning": t.warning,
                "danger": t.danger,
                "accent": t.accent,
                "faint": t.faint,
            }.get(self._tone, t.success)
        )
        glow = QColor(color)
        glow.setAlpha(48)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QRectF(1, 1, self._size + 2, self._size + 2))
        painter.setBrush(color)
        painter.drawEllipse(QRectF(2, 2, self._size, self._size))


class NavButton(QAbstractButton):
    def __init__(self, key: str, label: str, icon: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.key = key
        self._label = label
        self._icon = icon
        self._compact = False
        self._hover = False
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedHeight(42)
        self.setAccessibleName(label)

    def set_compact(self, compact: bool) -> None:
        self._compact = compact
        self.update()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hover = False
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(48 if self._compact else 184, 42)

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = theme()
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        checked = self.isChecked()
        if checked:
            painter.setPen(QPen(qcolor(t.accent, 40), 1.0))
            painter.setBrush(qcolor(t.accent, 22 if t.is_dark else 36))
            painter.drawRoundedRect(rect, 10.0, 10.0)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(qcolor(t.accent, 230))
            painter.drawRoundedRect(QRectF(rect.left() + 1, rect.top() + 11, 2.5, rect.height() - 22), 1.25, 1.25)
        elif self._hover:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(qcolor(t.field, 18 if t.is_dark else 90))
            painter.drawRoundedRect(rect, 10.0, 10.0)
        color = qcolor(t.text if checked or self._hover else t.muted)
        if self._compact:
            draw_icon(painter, self._icon, QRectF((self.width() - 18) / 2, (self.height() - 18) / 2, 18, 18), color, 1.65)
        else:
            draw_icon(painter, self._icon, QRectF(14, 12, 18, 18), color, 1.65)
            painter.setFont(make_font(12, QFont.Weight.DemiBold if checked else QFont.Weight.Medium))
            painter.setPen(color)
            painter.drawText(
                QRectF(43, 0, max(1, self.width() - 58), self.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self._label,
            )
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(qcolor(t.accent, 160), 1.0, Qt.PenStyle.DashLine))
            painter.drawRoundedRect(rect.adjusted(2, 2, -2, -2), 8.0, 8.0)


class Sidebar(QWidget):
    nav_requested = Signal(str)
    pause_toggled = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(216)
        self._compact = False
        self._nav_buttons: dict[str, NavButton] = {}
        self._labels_to_hide: list[QWidget] = []
        self._paused = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(17, 22, 17, 18)
        layout.setSpacing(18)

        brand = QHBoxLayout()
        brand.setContentsMargins(4, 0, 0, 0)
        brand.setSpacing(12)
        mark = BrandMark(42)
        text_box = QVBoxLayout()
        text_box.setContentsMargins(0, 2, 0, 0)
        text_box.setSpacing(1)
        brand_name = QLabel("ChronoGlass")
        brand_name.setFont(make_font(15, QFont.Weight.DemiBold, display=True))
        brand_sub = QLabel("时序播放器 · P1")
        brand_sub.setObjectName("Caption")
        text_box.addWidget(brand_name)
        text_box.addWidget(brand_sub)
        brand.addWidget(mark)
        brand.addLayout(text_box, 1)
        layout.addLayout(brand)
        self._labels_to_hide.extend([brand_name, brand_sub])

        section = QLabel("工作台")
        section.setObjectName("Caption")
        layout.addWidget(section)
        self._labels_to_hide.append(section)

        nav_layout = QVBoxLayout()
        nav_layout.setContentsMargins(0, 0, 0, 0)
        nav_layout.setSpacing(4)
        for key, label, icon in (
            ("tasks", "任务中心", "clock"),
            ("today", "今日时间线", "calendar"),
            ("settings", "设置", "settings"),
            ("logs", "日志", "file"),
        ):
            button = NavButton(key, label, icon, self)
            button.clicked.connect(lambda _checked=False, k=key: self._on_nav(k))
            nav_layout.addWidget(button)
            self._nav_buttons[key] = button
        layout.addLayout(nav_layout)
        self.set_active("tasks")

        layout.addStretch(1)

        tip = QWidget()
        tip_layout = QVBoxLayout(tip)
        tip_layout.setContentsMargins(2, 0, 2, 0)
        tip_layout.setSpacing(8)
        tip_kicker = QLabel("P1 / PLAYBACK CORE")
        tip_kicker.setObjectName("Caption")
        tip_title = QLabel("内置播放与播放列表已接入")
        tip_title.setFont(make_font(13, QFont.Weight.DemiBold))
        tip_body = QLabel("默认程序、播放列表、音量淡入、全屏与冲突策略。")
        tip_body.setObjectName("Muted")
        tip_body.setWordWrap(True)
        tip_layout.addWidget(tip_kicker)
        tip_layout.addWidget(tip_title)
        tip_layout.addWidget(tip_body)
        layout.addWidget(tip)
        self._labels_to_hide.extend([tip, tip_kicker, tip_title, tip_body])

        self._pause_button = GlassButton("全部暂停", variant="secondary", icon="pause", height=42)
        self._pause_button.setToolTip("暂停全部任务的触发")
        self._pause_button.clicked.connect(self.pause_toggled)
        layout.addWidget(self._pause_button)

        status_row = QHBoxLayout()
        status_row.setContentsMargins(4, 0, 0, 0)
        status_row.setSpacing(7)
        self._status_dot = StatusDot("success")
        self._status_label = QLabel("调度运行中")
        self._status_label.setObjectName("Caption")
        status_row.addWidget(self._status_dot)
        status_row.addWidget(self._status_label, 1)
        layout.addLayout(status_row)
        self._labels_to_hide.append(self._status_label)

    def _on_nav(self, key: str) -> None:
        if key == "tasks":
            self.set_active("tasks")
        else:
            # Keep the visual focus on the page that exists in P0-A.
            self.set_active("tasks")
        self.nav_requested.emit(key)

    def set_active(self, key: str) -> None:
        for nav_key, button in self._nav_buttons.items():
            button.setChecked(nav_key == key)

    def set_paused(self, paused: bool) -> None:
        self._paused = paused
        self._pause_button.setText("恢复调度" if paused else "全部暂停")
        self._pause_button.set_icon("play" if paused else "pause")
        self._pause_button.set_variant("primary" if paused else "secondary")
        if paused:
            self._pause_button.setToolTip("恢复全部任务的触发")
        else:
            self._pause_button.setToolTip("暂停全部任务的触发")
        self._status_label.setText("全部暂停" if paused else "调度运行中")
        self._status_dot.set_tone("warning" if paused else "success")

    def set_compact(self, compact: bool) -> None:
        if compact == self._compact:
            return
        self._compact = compact
        self.setFixedWidth(80 if compact else 216)
        self.layout().setContentsMargins(12 if compact else 17, 22, 12 if compact else 17, 18)
        for widget in self._labels_to_hide:
            widget.setVisible(not compact)
        for button in self._nav_buttons.values():
            button.set_compact(compact)
        self._pause_button.setText("" if compact else ("恢复调度" if self._paused else "全部暂停"))
        if compact:
            self._pause_button.setFixedWidth(46)
            self._pause_button.setToolTip("全部暂停 / 恢复")
        else:
            self._pause_button.setMinimumWidth(0)
            self._pause_button.setMaximumWidth(16777215)

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        t = theme()
        rect = QRectF(self.rect())
        painter.fillRect(rect, qcolor(t.field, 8 if t.is_dark else 62))
        painter.setPen(QPen(qcolor(t.text, 22 if t.is_dark else 40), 1.0))
        painter.drawLine(int(rect.right()) - 1, 0, int(rect.right()) - 1, int(rect.height()))
        painter.setPen(Qt.PenStyle.NoPen)
        glow = QColor(t.accent)
        glow.setAlpha(16 if t.is_dark else 10)
        painter.setBrush(glow)
        painter.drawEllipse(QRectF(-80, -140, 310, 320))


class TaskCard(GlassCard):
    edit_requested = Signal(str)
    test_requested = Signal(str)
    skip_requested = Signal(str)
    toggle_requested = Signal(str)

    def __init__(self, task: Task, parent: QWidget | None = None) -> None:
        super().__init__(parent, radius=12, shadow=True, hoverable=True)
        self.task = task
        self.setMinimumHeight(206)
        self.setMaximumHeight(232)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._content.setSpacing(8)
        self._status = StatusPill("已启用", "success")
        self._ext = StatusPill(task.extension, "neutral", dot=False)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        top.addWidget(self._status)
        top.addStretch(1)
        top.addWidget(self._ext)
        self._content.addLayout(top)

        self._name = ElidedLabel(task.name)
        self._name.setFont(make_font(16, QFont.Weight.DemiBold, display=True))
        self._name.setObjectName("CardTitle")
        self._content.addWidget(self._name)

        meta = QHBoxLayout()
        meta.setContentsMargins(0, 0, 0, 0)
        meta.setSpacing(12)
        self._time = IconText("clock", task.scheduled_label(), tone="muted")
        self._days = IconText("calendar", f"{task.weekdays_text} · {task.advance_label()}", tone="muted")
        meta.addWidget(self._time)
        meta.addWidget(self._days)
        meta.addStretch(1)
        self._content.addLayout(meta)

        self._file = IconText("file", task.filename, tone="faint")
        self._file.setToolTip("\n".join(task.all_paths()))
        self._content.addWidget(self._file)

        self._content.addStretch(1)
        foot = QHBoxLayout()
        foot.setContentsMargins(0, 0, 0, 0)
        foot.setSpacing(4)
        self._next = QLabel("下一次 --:--")
        self._next.setObjectName("Caption")
        foot.addWidget(self._next, 1)
        self._test_btn = IconButton("play", tooltip="立即测试播放 / 打开", tone="accent")
        self._edit_btn = IconButton("edit", tooltip="编辑任务", tone="muted")
        self._skip_btn = IconButton("skip", tooltip="临时跳过下一次", tone="muted")
        self._toggle_btn = IconButton("pause", tooltip="临时禁用任务", tone="muted")
        for button in (self._test_btn, self._edit_btn, self._skip_btn, self._toggle_btn):
            foot.addWidget(button)
        self._content.addLayout(foot)

        self._test_btn.clicked.connect(lambda: self.test_requested.emit(self.task.id))
        self._edit_btn.clicked.connect(lambda: self.edit_requested.emit(self.task.id))
        self._skip_btn.clicked.connect(lambda: self.skip_requested.emit(self.task.id))
        self._toggle_btn.clicked.connect(lambda: self.toggle_requested.emit(self.task.id))
        self.setToolTip("双击打开任务编辑器")
        self.refresh_dynamic()

    def mouseDoubleClickEvent(self, event: QEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.edit_requested.emit(self.task.id)
        super().mouseDoubleClickEvent(event)

    def refresh_dynamic(self, now: datetime | None = None, paused_all: bool = False) -> None:
        now = now or datetime.now()
        tone, label = task_status(self.task, now, paused_all)
        self._status.set_data(label, tone)
        self._ext.set_data(self.task.extension, "neutral")
        self._name.set_full_text(self.task.name)
        self._time.set_text(self.task.scheduled_label())
        self._days.set_text(f"{self.task.weekdays_text} · {self.task.advance_label()}")
        self._file.set_text(self.task.filename)
        self._file.setToolTip("\n".join(self.task.all_paths()))
        next_occurrence = upcoming_occurrence(self.task, now)
        next_time = next_occurrence.trigger if next_occurrence else None
        if not self.task.enabled:
            self._next.setText("已暂停 · 不参与调度")
            self._toggle_btn.set_icon("play")
            self._toggle_btn.setToolTip("启用任务")
        elif self.task.skip_next:
            self._next.setText("下一次已跳过")
            self._toggle_btn.set_icon("pause")
            self._toggle_btn.setToolTip("临时禁用任务")
        elif paused_all:
            self._next.setText("全局暂停中")
            self._toggle_btn.set_icon("pause")
            self._toggle_btn.setToolTip("临时禁用任务")
        elif not self.task.file_exists:
            self._next.setText("文件缺失 · 触发前会再次检查")
            self._toggle_btn.set_icon("pause")
            self._toggle_btn.setToolTip("临时禁用任务")
        else:
            countdown = format_countdown(next_time, now)
            self._next.setText(f"下一次 {countdown} 后")
            self._toggle_btn.set_icon("pause")
            self._toggle_btn.setToolTip("临时禁用任务")
        if tone == "danger":
            self.set_accent_glow(theme().danger)
        elif tone == "accent":
            self.set_accent_glow(theme().accent)
        else:
            self.set_accent_glow(None)
        self.update()


def task_status(task: Task, now: datetime | None = None, paused_all: bool = False) -> tuple[str, str]:
    now = now or datetime.now()
    if not task.enabled:
        return "faint", "已暂停"
    if paused_all:
        return "warning", "全局暂停"
    if task.skip_next:
        return "warning", "跳过下一次"
    if not task.file_exists:
        return "danger", "文件缺失"
    occurrence = upcoming_occurrence(task, now)
    if occurrence is not None and occurrence.trigger - now <= timedelta(minutes=30):
        return "accent", "即将触发"
    return "success", "已启用"


class TodayRow(QWidget):
    def __init__(
        self,
        task: Task,
        parent: QWidget | None = None,
        *,
        paused_all: bool = False,
    ) -> None:
        super().__init__(parent)
        self.task = task
        self.setFixedHeight(50)
        self._tone, self._label = task_status(task, paused_all=paused_all)

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = theme()
        rect = QRectF(self.rect())
        painter.setFont(make_font(12, QFont.Weight.DemiBold))
        painter.setPen(qcolor(t.muted if not self.task.enabled else t.text))
        painter.drawText(
            QRectF(0, 7, 52, 22),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self.task.at.strftime("%H:%M"),
        )
        dot_color = QColor(
            {
                "accent": t.accent,
                "success": t.success,
                "warning": t.warning,
                "danger": t.danger,
                "faint": t.faint,
            }.get(self._tone, t.muted)
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(dot_color)
        painter.drawEllipse(QRectF(65, 11, 6, 6))
        painter.setPen(QPen(qcolor(t.text, 18 if t.is_dark else 32), 1.0))
        painter.drawLine(68, 19, 68, 50)
        title_font = make_font(12, QFont.Weight.Medium)
        painter.setFont(title_font)
        painter.setPen(qcolor(t.text if self.task.enabled else t.faint))
        painter.drawText(
            QRectF(82, 4, max(1, self.width() - 86), 20),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            QFontMetrics(title_font).elidedText(self.task.name, Qt.TextElideMode.ElideRight, max(1, self.width() - 86)),
        )
        painter.setFont(make_font(10))
        painter.setPen(qcolor(t.muted))
        painter.drawText(
            QRectF(82, 25, max(1, self.width() - 86), 16),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._label,
        )


class ChronoGlassMainWindow(_NATIVE_BASE):
    def __init__(
        self,
        store: ConfigStore | None = None,
        config: AppConfig | None = None,
        *,
        autostart_mode: bool = False,
    ) -> None:
        self._qtfk = QTFK_AVAILABLE
        if QTFK_AVAILABLE:
            super().__init__(isAlt=False)
        else:
            super().__init__()
        self._platform = detect_platform()
        self._store = store or ConfigStore()
        self._config = config or self._store.load()
        self._tasks: list[Task] = list(self._config.tasks)
        self._paused_all = bool(self._config.paused)
        self._autostart_mode = bool(autostart_mode)
        self._filter = "all"
        self._cards: dict[str, TaskCard] = {}
        self._columns = 0
        self._editor = None
        self._first_show = True
        self._quitting = False
        self._tray: QSystemTrayIcon | None = None
        self._tray_menu: QMenu | None = None
        self._notifier: Notifier | None = None
        self._scheduler: Scheduler | None = None
        self._playback: PlaybackService | None = None
        self._hotkey_manager: HotkeyManager | None = None
        self._update_action: QAction | None = None
        self._update_dialog: UpdateDialog | None = None
        self._auto_update_worker: UpdateCheckWorker | None = None
        self._next_action: QAction | None = None
        self._autostart_action: QAction | None = None
        self._playback_action: QAction | None = None
        self._hotkey_action: QAction | None = None
        self._conflict_actions: dict[str, QAction] = {}
        set_mode(self._config.theme)
        set_performance_mode(bool(self._config.performance_mode))

        self.setWindowTitle(APP_TITLE)
        try:
            self.setWindowIcon(make_app_icon())
        except Exception:
            pass
        self.setMinimumSize(760, 430)
        screen = QGuiApplication.primaryScreen()
        available = screen.availableGeometry() if screen else QRect(0, 0, 1280, 800)
        width = min(1260, max(760, available.width() - 70))
        height = min(790, max(430, available.height() - 58))
        self.resize(width, height)
        self.move(
            available.center().x() - self.width() // 2,
            available.center().y() - self.height() // 2,
        )

        self._build_ui()
        try:
            self._perf_switch.blockSignals(True)
            self._perf_switch.setChecked(bool(self._config.performance_mode))
            self._perf_switch.blockSignals(False)
        except Exception:
            pass
        self._sidebar.set_paused(self._paused_all)
        self._footer_status.setText("全部暂停" if self._paused_all else "调度运行中")
        self._footer_dot.set_tone("warning" if self._paused_all else "success")
        if QTFK_AVAILABLE:
            try:
                self.setWindowIcon(make_app_icon())
            except Exception:
                pass
            try:
                self.allowDetectingTheme(False)
            except Exception:
                pass
            try:
                if WindowCornerPreference is not None:
                    self.setWindowCornerPreference(WindowCornerPreference.ROUND)
            except Exception:
                logger.exception("Could not apply native corner preference")
            try:
                self.setDarkTheme(self._config.theme != "light")
            except Exception:
                logger.exception("Could not apply DWM chrome theme")
            try:
                # Qt's dialog/child windows need the parent to clip children,
                # otherwise DWM can leave stale pixels behind the modal editor.
                import win32con
                import win32gui

                hwnd = int(self.winId())
                style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
                win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE, style | win32con.WS_CLIPCHILDREN)
                win32gui.SetWindowPos(
                    hwnd,
                    None,
                    0,
                    0,
                    0,
                    0,
                    win32con.SWP_NOMOVE
                    | win32con.SWP_NOSIZE
                    | win32con.SWP_NOZORDER
                    | win32con.SWP_FRAMECHANGED,
                )
            except Exception:
                logger.exception("Could not set WS_CLIPCHILDREN")
        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(1000)
        self._tick_timer.timeout.connect(self._on_slow_tick)
        self._tick_timer.start()
        self._refresh_filter_and_cards()
        self._refresh_countdown()
        QTimer.singleShot(0, self._apply_responsive)
        self._shortcut_new = QShortcut(QKeySequence("Ctrl+N"), self)
        self._shortcut_new.activated.connect(self.open_new_task)
        self._setup_runtime()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root = GlassWindowBody()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        self._sidebar = Sidebar(root)
        self._sidebar.nav_requested.connect(self._on_nav_requested)
        self._sidebar.pause_toggled.connect(self.toggle_pause_all)
        root_layout.addWidget(self._sidebar)

        main_area = QWidget(root)
        main_layout = QVBoxLayout(main_area)
        main_layout.setContentsMargins(28, 22, 28, 15)
        main_layout.setSpacing(16)
        self._main_layout = main_layout
        root_layout.addWidget(main_area, 1)
        self._main_area = main_area

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(16)
        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(3)
        self._date_label = QLabel(self._date_text())
        self._date_label.setObjectName("Caption")
        title = QLabel("任务中心")
        title.setObjectName("PageTitle")
        subtitle = QLabel("把正确的声音，放在正确的时间。")
        subtitle.setObjectName("PageSubtitle")
        self._page_title = title
        self._page_subtitle = subtitle
        title_box.addWidget(self._date_label)
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)

        quick = QHBoxLayout()
        quick.setContentsMargins(0, 0, 0, 0)
        quick.setSpacing(10)
        self._prototype_pill = StatusPill("P1 · 内置播放", "accent")
        quick.addWidget(self._prototype_pill)
        self._perf_hint = QLabel("高性能")
        self._perf_hint.setObjectName("Caption")
        quick.addWidget(self._perf_hint)
        self._perf_switch = ToggleSwitch(checked=False)
        self._perf_switch.setToolTip("减少动画、光晕和背景流动，适合低配机器")
        self._perf_switch.toggled.connect(self._on_performance_toggled)
        quick.addWidget(self._perf_switch)
        self._theme_button = IconButton(
            "sun" if is_dark() else "moon",
            tooltip="切换到浅色主题" if is_dark() else "切换到深色主题",
            size=34,
            icon_size=17,
        )
        self._theme_button.clicked.connect(self.toggle_theme)
        quick.addWidget(self._theme_button)
        header.addLayout(quick)
        main_layout.addLayout(header)

        content = QHBoxLayout()
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(18)
        main_layout.addLayout(content, 1)
        self._content_layout = content

        center = QWidget()
        center_layout = QVBoxLayout(center)
        center_layout.setContentsMargins(0, 0, 0, 0)
        center_layout.setSpacing(12)
        content.addWidget(center, 1)
        self._center = center

        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(0, 0, 0, 0)
        toolbar.setSpacing(10)
        self._filter_control = SegmentedControl([("all", "全部"), ("enabled", "已启用"), ("paused", "已暂停")])
        self._filter_control.setFixedWidth(238)
        self._filter_control.currentChanged.connect(self._on_filter_changed)
        toolbar.addWidget(self._filter_control)
        self._task_count = QLabel("")
        self._task_count.setObjectName("Caption")
        toolbar.addWidget(self._task_count)
        toolbar.addStretch(1)
        self._new_button = GlassButton("新建任务", variant="primary", icon="plus", height=40, min_width=122)
        self._new_button.clicked.connect(self.open_new_task)
        toolbar.addWidget(self._new_button)
        center_layout.addLayout(toolbar)

        self._task_scroll = QScrollArea()
        self._task_scroll.setWidgetResizable(True)
        self._task_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._task_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._task_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self._task_container = QWidget()
        self._task_container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._task_grid = QGridLayout(self._task_container)
        self._task_grid.setContentsMargins(0, 0, 4, 8)
        self._task_grid.setSpacing(14)
        self._task_grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._task_scroll.setWidget(self._task_container)
        center_layout.addWidget(self._task_scroll, 1)

        self._tip_card = GlassCard(radius=12, shadow=False, hoverable=False)
        self._tip_card.setFixedHeight(78)
        tip_layout = QHBoxLayout()
        tip_layout.setContentsMargins(0, 0, 0, 0)
        tip_layout.setSpacing(14)
        tip_kicker = IconText("sparkles", "小提示", tone="accent", font_size=12)
        tip_kicker.setFixedWidth(76)
        tip_text = QVBoxLayout()
        tip_text.setContentsMargins(0, 0, 0, 0)
        tip_text.setSpacing(2)
        tip_title = QLabel("把文件拖进来，剩下的交给时间。")
        tip_title.setFont(make_font(13, QFont.Weight.DemiBold))
        tip_body = QLabel("到点交给 Windows 默认程序或内置播放器；失败会写日志并通知。")
        tip_body.setObjectName("Caption")
        tip_text.addWidget(tip_title)
        tip_text.addWidget(tip_body)
        tip_layout.addWidget(tip_kicker)
        tip_layout.addLayout(tip_text, 1)
        tip_layout.addWidget(StatusPill("Ctrl+N 新建", "neutral", dot=False))
        self._tip_card.content_layout.addLayout(tip_layout)
        center_layout.addWidget(self._tip_card)

        self._right_rail = QWidget()
        self._right_rail.setFixedWidth(300)
        right_layout = QVBoxLayout(self._right_rail)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(14)
        content.addWidget(self._right_rail)

        self._next_card = GlassCard(radius=14, shadow=True, hoverable=False)
        self._next_card.set_accent_glow(theme().accent)
        self._next_card.setMinimumHeight(330)
        next_layout = self._next_card.content_layout
        next_layout.setSpacing(8)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(8)
        head_title = QLabel("下一次触发")
        head_title.setObjectName("SectionTitle")
        head.addWidget(head_title)
        head.addStretch(1)
        self._next_badge = StatusPill("今天", "accent", dot=False)
        head.addWidget(self._next_badge)
        next_layout.addLayout(head)
        ring_row = QHBoxLayout()
        ring_row.setContentsMargins(0, 2, 0, 0)
        ring_row.addStretch(1)
        self._ring = CountdownRing()
        ring_row.addWidget(self._ring)
        ring_row.addStretch(1)
        next_layout.addLayout(ring_row)
        self._next_task_label = QLabel("准备中")
        self._next_task_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._next_task_label.setFont(make_font(13, QFont.Weight.DemiBold))
        self._next_task_label.setWordWrap(True)
        next_layout.addWidget(self._next_task_label)
        self._next_meta = QLabel("")
        self._next_meta.setObjectName("Caption")
        self._next_meta.setAlignment(Qt.AlignmentFlag.AlignCenter)
        next_layout.addWidget(self._next_meta)
        self._next_advance = QLabel("")
        self._next_advance.setObjectName("Caption")
        self._next_advance.setAlignment(Qt.AlignmentFlag.AlignCenter)
        next_layout.addWidget(self._next_advance)
        next_layout.addStretch(1)
        right_layout.addWidget(self._next_card)

        self._today_card = GlassCard(radius=14, shadow=True, hoverable=False)
        self._today_card.setFixedHeight(244)
        today_layout = self._today_card.content_layout
        today_layout.setSpacing(6)
        today_head = QHBoxLayout()
        today_head.setContentsMargins(0, 0, 0, 0)
        today_title = QLabel("今日任务")
        today_title.setObjectName("SectionTitle")
        today_head.addWidget(today_title)
        today_head.addStretch(1)
        self._today_count = QLabel("3 项")
        self._today_count.setObjectName("Caption")
        today_head.addWidget(self._today_count)
        today_layout.addLayout(today_head)
        self._today_list = QVBoxLayout()
        self._today_list.setContentsMargins(0, 0, 0, 0)
        self._today_list.setSpacing(0)
        today_layout.addLayout(self._today_list)
        right_layout.addWidget(self._today_card)
        right_layout.addStretch(1)

        footer = QHBoxLayout()
        footer.setContentsMargins(2, 0, 2, 0)
        footer.setSpacing(8)
        self._footer_dot = StatusDot("success", size=7)
        footer.addWidget(self._footer_dot)
        self._footer_status = QLabel("调度运行中")
        self._footer_status.setObjectName("Caption")
        footer.addWidget(self._footer_status)
        separator = QLabel("·")
        separator.setObjectName("Caption")
        footer.addWidget(separator)
        self._footer_platform = QLabel(self._platform.version_text)
        self._footer_platform.setObjectName("Caption")
        footer.addWidget(self._footer_platform)
        footer.addStretch(1)
        footer_mode = QLabel("本地配置 · 自动备份")
        footer_mode.setObjectName("Caption")
        footer.addWidget(footer_mode)
        main_layout.addLayout(footer)

        self._root = root
        self._toast = GlassToast(root)
        self._editor_backdrop = ModalBackdrop(root)
        self._editor_backdrop.hide()

        if QTFK_AVAILABLE:
            central = self.centralWidget()
            if central is not None and central.layout() is not None:
                central.layout().setContentsMargins(0, 0, 0, 0)
                central.layout().setSpacing(0)
                central.layout().addWidget(root, 1)
            else:
                self.setCentralWidget(root)
        else:
            self.setCentralWidget(root)
            self.setStyleSheet(
                f"QMainWindow {{ background: {theme().window_top}; }}"
            )

    # ------------------------------------------------------------------
    # Runtime services: tray, scheduler, persistence, autostart
    # ------------------------------------------------------------------

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            logger.warning("System tray unavailable; closing the window will quit")
            self._tray = None
            return
        self._tray = QSystemTrayIcon(make_app_icon(), self)
        self._tray.setToolTip(APP_TITLE)
        menu = QMenu()
        self._tray_menu = menu
        show_action = QAction("显示主窗口", self)
        show_action.triggered.connect(self.show_main)
        menu.addAction(show_action)
        self._pause_action = QAction("全部暂停", self)
        self._pause_action.triggered.connect(self.toggle_pause_all)
        menu.addAction(self._pause_action)
        self._next_action = QAction("下一次触发：--", self)
        self._next_action.setEnabled(False)
        menu.addAction(self._next_action)
        self._playback_action = QAction("播放状态：空闲", self)
        self._playback_action.setEnabled(False)
        menu.addAction(self._playback_action)
        self._update_action = QAction("检查更新…", self)
        self._update_action.triggered.connect(self.open_update_dialog)
        menu.addAction(self._update_action)
        self._conflict_menu = QMenu("同时到点的任务", menu)
        self._conflict_group = QActionGroup(self)
        self._conflict_group.setExclusive(True)
        self._conflict_actions: dict[str, QAction] = {}
        for key, label in (("queue", "排队依次执行"), ("priority", "只执行优先级最高")):
            action = QAction(label, self)
            action.setCheckable(True)
            action.setData(key)
            action.triggered.connect(lambda checked=False, mode=key: self._on_conflict_mode_changed(mode))
            self._conflict_group.addAction(action)
            self._conflict_menu.addAction(action)
            self._conflict_actions[key] = action
        menu.addMenu(self._conflict_menu)
        self._hotkey_action = QAction("全局热键 Ctrl+Alt+P / R", self)
        self._hotkey_action.setCheckable(True)
        self._hotkey_action.triggered.connect(self._on_toggle_hotkeys)
        menu.addAction(self._hotkey_action)
        menu.addSeparator()
        logs_action = QAction("打开日志目录", self)
        logs_action.triggered.connect(self.open_logs_dir)
        menu.addAction(logs_action)
        config_action = QAction("打开配置目录", self)
        config_action.triggered.connect(self.open_config_dir)
        menu.addAction(config_action)
        export_action = QAction("导出配置…", self)
        export_action.triggered.connect(self.export_config)
        menu.addAction(export_action)
        import_action = QAction("导入配置…", self)
        import_action.triggered.connect(self.import_config)
        menu.addAction(import_action)
        menu.addSeparator()
        self._autostart_action = QAction("开机自启", self)
        self._autostart_action.setCheckable(True)
        self._autostart_action.triggered.connect(self._on_toggle_autostart)
        menu.addAction(self._autostart_action)
        menu.addSeparator()
        exit_action = QAction("退出 ChronoGlass", self)
        exit_action.triggered.connect(self._quit_app)
        menu.addAction(exit_action)
        self._tray.setContextMenu(menu)
        self._tray.activated.connect(self._on_tray_activated)
        self._tray.show()
        self._autostart_enabled = autostart_service.is_autostart_enabled()
        self._autostart_action.setChecked(self._autostart_enabled)

    def _setup_runtime(self) -> None:
        self._state_store = StateStore(self._store.data_dir)
        self._setup_tray()
        self._notifier = Notifier(self._tray)
        self._playback = PlaybackService(
            notify=self._notify,
            launcher=self._launch_default_file,
            parent=self,
        )
        self._playback.started.connect(self._on_playback_started)
        self._playback.finished.connect(self._on_playback_finished)
        self._playback.error_occurred.connect(self._on_playback_error)
        self._playback.state_changed.connect(self._update_tray_state)
        self._scheduler = Scheduler(
            lambda: self._config,
            self._state_store,
            runner=self._playback.run_task,
            on_task_changed=self._on_scheduler_task_changed,
            parent=self,
        )
        self._scheduler.fired.connect(self._on_scheduler_fired)
        self._scheduler.handled.connect(self._on_scheduler_handled)
        self._scheduler.next_changed.connect(self._on_scheduler_next_changed)
        self._scheduler.notification.connect(self._on_scheduler_notification)
        self._scheduler.state_changed.connect(self._update_tray_state)
        self._sync_conflict_hotkey_actions()
        self._setup_hotkeys()
        if self._config.autostart:
            self._ensure_autostart()
        delay = self._config.autostart_delay_seconds if self._autostart_mode else 0
        self._scheduler.start(delay)
        self._update_tray_state()
        QTimer.singleShot(6000, self._auto_check_updates)
        logger.info(
            "Runtime ready: tasks=%d paused=%s autostart=%s delay=%ss tray=%s playback=%s hotkeys=%s",
            len(self._tasks),
            self._paused_all,
            self._config.autostart,
            delay,
            self._tray is not None,
            self._playback is not None,
            self._hotkey_manager.registered if self._hotkey_manager else False,
        )

    def _launch_default_file(self, path: str) -> LaunchResult:
        if self._scheduler is not None:
            return self._scheduler.launcher(path)
        return open_with_default(path)

    def _sync_conflict_hotkey_actions(self) -> None:
        if self._conflict_actions:
            action = self._conflict_actions.get(self._config.conflict_mode)
            if action is not None:
                action.blockSignals(True)
                action.setChecked(True)
                action.blockSignals(False)
        if self._hotkey_action is not None:
            self._hotkey_action.blockSignals(True)
            self._hotkey_action.setChecked(bool(self._config.hotkeys_enabled))
            self._hotkey_action.blockSignals(False)

    def _setup_hotkeys(self) -> None:
        self._hotkey_manager = HotkeyManager(self)
        self._hotkey_manager.pause_requested.connect(self._pause_from_hotkey)
        self._hotkey_manager.resume_requested.connect(self._resume_from_hotkey)
        if not self._config.hotkeys_enabled:
            logger.info("Global hotkeys disabled by config")
            return
        ok, message = self._hotkey_manager.register(int(self.winId()))
        if not ok:
            logger.error("Hotkey registration failed: %s", message)
            self._config.hotkeys_enabled = False
            self._save_config("hotkeys unavailable")
            self._sync_conflict_hotkey_actions()
            self._notify("全局热键不可用", message, "warning")
            return
        self._update_hotkey_label()
        logger.info("Global hotkeys ready: %s", message)
        if self._hotkey_manager.used_fallback:
            self._notify("全局热键使用备用组合", message, "warning")

    def _update_hotkey_label(self) -> None:
        if self._hotkey_action is None or self._hotkey_manager is None:
            return
        self._hotkey_action.setText(
            f"全局热键 {self._hotkey_manager.pause_label} / {self._hotkey_manager.resume_label}"
        )

    def _on_toggle_hotkeys(self, checked: bool) -> None:
        if checked:
            ok, message = self._hotkey_manager.register(int(self.winId()))
            if not ok:
                self._config.hotkeys_enabled = False
                self._sync_conflict_hotkey_actions()
                self._save_config("hotkeys failed")
                self._notify("全局热键不可用", message, "warning")
                return
            self._config.hotkeys_enabled = True
            self._update_hotkey_label()
            self._save_config("hotkeys enabled")
            self._notify(
                "全局热键已启用",
                f"{self._hotkey_manager.pause_label} 暂停，{self._hotkey_manager.resume_label} 恢复。",
                "warning" if self._hotkey_manager.used_fallback else "success",
            )
        else:
            self._hotkey_manager.unregister()
            self._config.hotkeys_enabled = False
            self._save_config("hotkeys disabled")
            self._notify("全局热键已关闭", "托盘菜单仍可暂停 / 恢复。", "accent")

    def _pause_from_hotkey(self) -> None:
        if self._paused_all:
            return
        logger.info("Hotkey: pause all")
        self.toggle_pause_all()

    def _resume_from_hotkey(self) -> None:
        if not self._paused_all:
            return
        logger.info("Hotkey: resume all")
        self.toggle_pause_all()

    def _on_conflict_mode_changed(self, mode: str) -> None:
        if mode not in ("queue", "priority"):
            return
        self._config.conflict_mode = mode
        action = self._conflict_actions.get(mode)
        if action is not None:
            action.blockSignals(True)
            action.setChecked(True)
            action.blockSignals(False)
        self._save_config("conflict mode")
        label = "排队依次执行" if mode == "queue" else "只执行优先级最高"
        self._notify("冲突处理已更新", label, "success")
        if self.isVisible():
            self.show_toast("冲突处理已更新", label, "success")

    def _auto_check_updates(self) -> None:
        if self._quitting or not bool(getattr(self._config, "update_auto_check", True)):
            return
        if self._auto_update_worker is not None:
            return
        worker = UpdateCheckWorker(self._config, self)
        self._auto_update_worker = worker
        worker.completed.connect(self._on_auto_update_checked)
        worker.failed.connect(self._on_auto_update_failed)
        worker.finished.connect(self._on_auto_update_finished)
        worker.start()

    def _on_auto_update_checked(self, result: object) -> None:
        if not isinstance(result, updater.UpdateCheck):
            return
        if not result.available or result.release is None:
            logger.info("Auto update check: %s", result.message)
            return
        release = result.release
        if release.version == str(getattr(self._config, "update_skipped_version", "")):
            logger.info("Update %s skipped by config", release.version)
            return
        self._update_action.setText(f"发现新版本 {release.version}…")
        message = f"当前 {__version__}，最新 {release.version}。点击托盘菜单检查更新。"
        self._notify("发现 ChronoGlass 新版本", message, "accent")
        if self.isVisible():
            self.show_toast("发现新版本", f"ChronoGlass {release.version}", "accent", duration=5000)
        logger.info("Auto update available: %s", release.version)

    def _on_auto_update_failed(self, message: str) -> None:
        logger.warning("Auto update check failed: %s", message)

    def _on_auto_update_finished(self) -> None:
        worker = self._auto_update_worker
        self._auto_update_worker = None
        if worker is not None:
            worker.deleteLater()

    def open_update_dialog(self) -> None:
        if self._update_dialog is not None and self._update_dialog.isVisible():
            self._update_dialog.raise_()
            self._update_dialog.activateWindow()
            return
        dialog = UpdateDialog(self._config, updater.install_dir(), self)
        dialog.config_changed.connect(lambda: self._save_config("update settings"))
        dialog.apply_requested.connect(self._apply_update)
        dialog.finished.connect(self._on_update_dialog_finished)
        self._update_dialog = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _on_update_dialog_finished(self, _result: int) -> None:
        self._update_dialog = None

    def _apply_update(self, script_path: str) -> None:
        install = updater.install_dir()
        script = Path(script_path)
        if not updater.can_self_update() or not script.is_file():
            self._notify("无法执行更新", "当前不是打包安装目录，或不支持自更新。", "danger")
            return
        try:
            self._save_config("before update")
            updater.launch_updater(script, install, parent_pid=os.getpid())
        except Exception as exc:
            logger.exception("Could not launch updater")
            self._notify("更新启动失败", str(exc), "danger")
            return
        if self._hotkey_manager is not None:
            self._hotkey_manager.unregister()
        if self._playback is not None:
            self._playback.stop_all()
        if self._scheduler is not None:
            self._scheduler.stop()
        self._quitting = True
        logger.info("Updater launched; quitting for update. install=%s script=%s", install, script)
        if self._update_dialog is not None:
            self._update_dialog.hide()
        if self._tray is not None:
            self._tray.hide()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _on_playback_started(self, task_id: str, task_name: str) -> None:
        if self._playback_action is not None:
            self._playback_action.setText(f"播放中：{task_name}")
        logger.info("Playback started: id=%s name=%r", task_id, task_name)

    def _on_playback_finished(self, task_id: str, task_name: str, completed: bool) -> None:
        if self._playback_action is not None:
            self._playback_action.setText(f"播放完成：{task_name}" if completed else f"播放结束：{task_name}")
        self._refresh_cards_dynamic()
        logger.info("Playback finished: id=%s completed=%s", task_id, completed)

    def _on_playback_error(self, task_id: str, message: str) -> None:
        logger.error("Playback error signal: id=%s message=%r", task_id, message)
        self._notify("播放失败", message, "danger")

    def _ensure_autostart(self) -> None:
        result = autostart_service.enable_autostart()
        self._autostart_enabled = result.ok
        if self._autostart_action is not None:
            self._autostart_action.blockSignals(True)
            self._autostart_action.setChecked(result.ok)
            self._autostart_action.blockSignals(False)
        if not result.ok:
            logger.error("Autostart repair failed: %s", result.error)
            self._notify("开机自启未能启用", result.error or "注册表或启动文件夹写入失败", "danger")

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_main()

    def show_main(self) -> None:
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.raise_()
        self.activateWindow()

    def _on_slow_tick(self) -> None:
        self._refresh_countdown()
        self._refresh_cards_dynamic()
        self._update_tray_state()

    def _update_tray_state(self) -> None:
        if self._tray is None:
            return
        self._pause_action.setText("恢复调度" if self._paused_all else "全部暂停")
        occurrence = self._scheduler.next_occurrence() if self._scheduler else first_upcoming(self._tasks, datetime.now())
        if self._paused_all:
            next_text = "已暂停"
        elif occurrence is None:
            next_text = "暂无"
        else:
            task = next((item for item in self._tasks if item.id == occurrence.task_id), None)
            name = f" · {task.name}" if task else ""
            next_text = f"{occurrence.trigger:%m-%d %H:%M:%S}{name}"
        self._next_action.setText(f"下一次触发：{next_text}")
        playback_text = "播放状态：空闲"
        if self._playback is not None and self._playback.current_task is not None:
            playback_text = f"播放中：{self._playback.current_task.name}"
        if self._playback_action is not None:
            self._playback_action.setText(playback_text)
        self._tray.setToolTip(f"ChronoGlass · 下一次：{next_text}")
        if self._autostart_action is not None:
            self._autostart_action.blockSignals(True)
            self._autostart_action.setChecked(bool(getattr(self, "_autostart_enabled", False)))
            self._autostart_action.blockSignals(False)

    def _on_toggle_autostart(self, checked: bool) -> None:
        if checked:
            result = autostart_service.enable_autostart()
            if not result.ok:
                logger.error("Enable autostart failed: %s", result.error)
                autostart_service.disable_autostart()
                self._autostart_enabled = False
                if self._autostart_action is not None:
                    self._autostart_action.blockSignals(True)
                    self._autostart_action.setChecked(False)
                    self._autostart_action.blockSignals(False)
                self._config.autostart = False
                self._save_config("autostart failure")
                self._notify("开机自启启用失败", result.error or "双保险写入失败", "danger")
                return
            self._autostart_enabled = True
            self._config.autostart = True
            self._save_config("autostart enabled")
            self._notify("开机自启已启用", "注册表 Run + 启动文件夹快捷方式均已写入。", "success")
        else:
            autostart_service.disable_autostart()
            self._autostart_enabled = False
            self._config.autostart = False
            self._save_config("autostart disabled")
            self._notify("开机自启已关闭", "两处启动项均已移除。", "success")

    def _on_scheduler_notification(self, title: str, message: str, tone: str) -> None:
        logger.info("Scheduler notification: %s | %s", title, message)
        if self._notifier is not None:
            self._notifier.notify(title, message, tone)
        if self.isVisible():
            self.show_toast(title, message.replace("\n", " · "), tone, duration=3200)

    def _on_scheduler_fired(self, task_id: str, occurrence_key: str, ok: bool, message: str) -> None:
        self._refresh_cards_dynamic()
        if self.isVisible():
            task = self._task_by_id(task_id)
            name = task.name if task else "任务"
            self.show_toast(
                "已打开" if ok else "打开失败",
                f"{name} · {message}" if ok else message,
                "success" if ok else "danger",
                duration=3000,
            )

    def _on_scheduler_handled(self, task_id: str) -> None:
        self._refresh_filter_and_cards()
        self._update_tray_state()

    def _on_scheduler_next_changed(self, _value: object) -> None:
        self._update_tray_state()

    def _on_scheduler_task_changed(self, task: Task, reason: str) -> None:
        for index, existing in enumerate(self._tasks):
            if existing.id == task.id:
                self._tasks[index] = task
                break
        self._save_config(f"scheduler: {reason}")
        self._refresh_filter_and_cards()
        self._update_tray_state()

    def _sync_config_from_ui(self) -> None:
        self._config.tasks = list(self._tasks)
        self._config.paused = self._paused_all
        self._config.theme = theme_mode()
        self._config.performance_mode = performance_mode()

    def _save_config(self, reason: str = "ui") -> bool:
        self._sync_config_from_ui()
        try:
            self._store.save(self._config, reason=reason)
            return True
        except (ConfigError, ValueError) as exc:
            logger.exception("Config save failed")
            if self._notifier is not None:
                self._notifier.notify("配置保存失败", str(exc), "danger")
            return False

    def _notify(self, title: str, message: str, tone: str = "accent") -> None:
        logger.info("NOTIFY [%s] %s | %s", tone, title, message)
        if self._notifier is not None:
            self._notifier.notify(title, message, tone)

    def _on_save_precheck_failed(self, name: str, path: str) -> None:
        logger.warning("SAVE PRECHECK name=%r path=%r result=missing_file", name, path)
        self._notify(
            "保存预检失败",
            f"{name}\n文件不存在：{path}\n请恢复文件或重新选择后再保存。",
            "danger",
        )
        if self.isVisible():
            self.show_toast("保存预检失败", "文件不存在，任务未保存。", "danger")

    def open_logs_dir(self) -> None:
        from ..platform_info import logs_root

        target = logs_root()
        target.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def open_config_dir(self) -> None:
        self._store.data_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._store.data_dir)))

    def export_config(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 ChronoGlass 配置", "ChronoGlass-config.json", "JSON 配置 (*.json)"
        )
        if not path:
            return
        try:
            self._sync_config_from_ui()
            target = self._store.export_to(path, self._config)
            self.show_toast("配置已导出", str(target), "success")
            logger.info("Config exported from UI: %s", target)
        except Exception as exc:
            logger.exception("Config export failed")
            self._notify("配置导出失败", str(exc), "danger")
            self.show_toast("配置导出失败", str(exc), "danger")

    def import_config(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "导入 ChronoGlass 配置", "", "JSON 配置 (*.json);;所有文件 (*.*)"
        )
        if not path:
            return
        try:
            config = self._store.import_from(path)
        except Exception as exc:
            logger.exception("Config import failed")
            self._notify("配置导入失败", str(exc), "danger")
            self.show_toast("配置导入失败", str(exc), "danger")
            return
        self._apply_imported_config(config)
        self._notify("配置已导入", f"已恢复 {len(self._tasks)} 个任务。", "success")
        logger.info("Config imported and applied: %s", path)

    def _apply_imported_config(self, config: AppConfig) -> None:
        self._config = config
        self._tasks = list(config.tasks)
        self._paused_all = bool(config.paused)
        set_mode(config.theme)
        set_performance_mode(config.performance_mode)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(build_stylesheet())
        if self._qtfk:
            try:
                self.setDarkTheme(config.theme != "light")
            except Exception:
                logger.exception("Could not apply imported theme")
        try:
            self._perf_switch.blockSignals(True)
            self._perf_switch.setChecked(config.performance_mode)
            self._perf_switch.blockSignals(False)
        except Exception:
            pass
        self._theme_button.set_icon("sun" if config.theme == "dark" else "moon")
        self._sidebar.set_paused(self._paused_all)
        self._footer_status.setText("全部暂停" if self._paused_all else "调度运行中")
        self._footer_dot.set_tone("warning" if self._paused_all else "success")
        self._filter = "all"
        self._filter_control.set_current("all", emit=False)
        self._sync_conflict_hotkey_actions()
        if self._hotkey_manager is not None:
            if config.hotkeys_enabled and not self._hotkey_manager.registered:
                ok, message = self._hotkey_manager.register(int(self.winId()))
                if not ok:
                    self._config.hotkeys_enabled = False
                    self._sync_conflict_hotkey_actions()
                    logger.warning("Imported config hotkey registration failed: %s", message)
                else:
                    self._update_hotkey_label()
            elif not config.hotkeys_enabled:
                self._hotkey_manager.unregister()
        self._refresh_filter_and_cards()
        self._refresh_countdown()
        self._update_tray_state()
        self._autostart_enabled = autostart_service.is_autostart_enabled()
        if self._autostart_action is not None:
            self._autostart_action.blockSignals(True)
            self._autostart_action.setChecked(self._autostart_enabled)
            self._autostart_action.blockSignals(False)

    def _quit_app(self) -> None:
        self._quitting = True
        self._save_config("exit")
        if self._hotkey_manager is not None:
            self._hotkey_manager.unregister()
        if self._playback is not None:
            self._playback.stop_all()
        if self._scheduler is not None:
            self._scheduler.stop()
        if self._tray is not None:
            self._tray.hide()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    # ------------------------------------------------------------------
    # Basic window behaviour
    # ------------------------------------------------------------------

    def _date_text(self) -> str:
        now = datetime.now()
        weekday = "一二三四五六日"[now.weekday()]
        return f"{now.year} 年 {now.month} 月 {now.day} 日 · 周{weekday}"

    def showEvent(self, event: QEvent) -> None:  # noqa: N802
        super().showEvent(event)
        if self._first_show:
            self._first_show = False
            QTimer.singleShot(0, self._animate_show)

    def _animate_show(self) -> None:
        if performance_mode():
            return
        try:
            final = self.geometry()
            inset_x = max(8, int(final.width() * 0.012))
            inset_y = max(6, int(final.height() * 0.012))
            start = final.adjusted(inset_x, inset_y, -inset_x, -inset_y)
            self.setWindowOpacity(0.0)
            self.setGeometry(start)
            opacity = QPropertyAnimation(self, b"windowOpacity", self)
            opacity.setDuration(240)
            opacity.setStartValue(0.0)
            opacity.setEndValue(1.0)
            opacity.setEasingCurve(QEasingCurve.Type.OutCubic)
            geometry = QPropertyAnimation(self, b"geometry", self)
            geometry.setDuration(240)
            geometry.setStartValue(start)
            geometry.setEndValue(final)
            geometry.setEasingCurve(QEasingCurve.Type.OutCubic)
            group = QParallelAnimationGroup(self)
            group.addAnimation(opacity)
            group.addAnimation(geometry)
            self._show_animation = group
            group.start()
        except Exception:
            logger.exception("Window fade/scale-in failed")
            self.setWindowOpacity(1.0)

    def resizeEvent(self, event: QEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "_editor_backdrop"):
            self._editor_backdrop.setGeometry(self._root.rect())
        if hasattr(self, "_toast") and self._toast.isVisible():
            self._toast.move(
                max(16, (self._root.width() - self._toast.width()) // 2),
                max(16, self._root.height() - self._toast.height() - 24),
            )
        if hasattr(self, "_task_scroll"):
            QTimer.singleShot(0, self._apply_responsive)

    def _apply_responsive(self) -> None:
        if not hasattr(self, "_right_rail"):
            return
        compact = self.width() < 1020
        narrow = self.width() < 900
        short = self.height() < 560
        self._sidebar.set_compact(compact)
        show_rail = self.width() >= 1150 and self.height() >= 560
        self._right_rail.setVisible(show_rail)
        self._today_card.setVisible(show_rail and self.height() >= 760)
        self._tip_card.setVisible(self.height() >= 700)
        self._prototype_pill.setVisible(self.width() >= 980)
        self._perf_hint.setVisible(self.width() >= 900)
        self._date_label.setVisible(not short)
        self._page_subtitle.setVisible(not short)
        if self._main_layout is not None:
            if short:
                self._main_layout.setContentsMargins(20, 12, 20, 8)
                self._main_layout.setSpacing(10)
            else:
                self._main_layout.setContentsMargins(28, 22, 28, 15)
                self._main_layout.setSpacing(16)
        columns = 2 if (self._task_scroll.viewport().width() >= 590 and self.width() >= 900) else 1
        if columns != self._columns:
            self._columns = columns
            self._refresh_filter_and_cards()
        self._update_header_subtitle()

    def _on_nav_requested(self, key: str) -> None:
        if key != "tasks":
            label = {"today": "今日时间线", "settings": "设置", "logs": "日志"}.get(key, key)
            self.show_toast("页面将在 UI 阶段接入", f"{label}页面会在后续 UI 完善阶段接入。", "accent")
        self._sidebar.set_active("tasks")

    # ------------------------------------------------------------------
    # Theme / performance / pause
    # ------------------------------------------------------------------

    def toggle_theme(self) -> None:
        new_mode = "light" if is_dark() else "dark"
        set_mode(new_mode)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(build_stylesheet())
        if self._qtfk:
            try:
                self.setDarkTheme(new_mode == "dark")
            except Exception:
                logger.exception("DWM theme switch failed")
        self._theme_button.set_icon("sun" if new_mode == "dark" else "moon")
        self._theme_button.setToolTip("切换到浅色主题" if new_mode == "dark" else "切换到深色主题")
        apply_theme_recursive(self)
        self._refresh_filter_and_cards()
        self._refresh_countdown()
        self._config.theme = new_mode
        self._save_config("theme")
        self.show_toast(
            "已切换到浅色主题" if new_mode == "light" else "已切换到深色主题",
            "Mica 与界面 token 已同步。",
            "success",
        )

    def _on_performance_toggled(self, enabled: bool) -> None:
        set_performance_mode(enabled)
        self._root.update()
        apply_theme_recursive(self)
        self._config.performance_mode = enabled
        self._save_config("performance mode")
        self.show_toast(
            "高性能模式已开启" if enabled else "高性能模式已关闭",
            "已降低光晕与动画开销。" if enabled else "已恢复液态玻璃动态效果。",
            "warning" if enabled else "success",
        )

    def toggle_pause_all(self) -> None:
        now = datetime.now()
        if not self._paused_all:
            self._paused_all = True
            self._config.paused = True
            self._config.paused_since = now.isoformat(timespec="seconds")
            self._save_config("pause all")
            if self._scheduler is not None:
                # Mark occurrences that are already due while paused, so a
                # resume does not replay them.
                self._scheduler.process_at(now)
            self._notify("全部任务已暂停", "暂停期间到点的任务不会补播。", "warning")
        else:
            if self._scheduler is not None:
                # Process once more while paused to consume anything that
                # became due just before the resume click.
                self._scheduler.process_at(now)
            self._paused_all = False
            self._config.paused = False
            self._config.paused_since = None
            self._save_config("resume all")
            self._notify("调度已恢复", "下一次触发倒计时已恢复。", "success")
        self._sidebar.set_paused(self._paused_all)
        self._prototype_pill.set_data("P1 · 实时调度" if not self._paused_all else "P1 · 已暂停", "accent" if not self._paused_all else "warning")
        self._footer_status.setText("全部暂停" if self._paused_all else "调度运行中")
        self._footer_dot.set_tone("warning" if self._paused_all else "success")
        self._refresh_countdown()
        self._refresh_cards_dynamic()
        self._update_tray_state()
        self.show_toast(
            "全部任务已暂停" if self._paused_all else "调度已恢复",
            "暂停期间到点的任务不会在恢复后补播。" if self._paused_all else "下一次触发倒计时已恢复。",
            "warning" if self._paused_all else "success",
        )

    # ------------------------------------------------------------------
    # Task listing
    # ------------------------------------------------------------------

    def _tasks_for_filter(self) -> list[Task]:
        if self._filter == "enabled":
            return [task for task in self._tasks if task.enabled]
        if self._filter == "paused":
            return [task for task in self._tasks if not task.enabled]
        return list(self._tasks)

    def _on_filter_changed(self, key: str) -> None:
        self._filter = key
        self._refresh_filter_and_cards()

    def _refresh_filter_and_cards(self) -> None:
        visible = self._tasks_for_filter()
        self._task_count.setText(f"{len(visible)} / {len(self._tasks)} 个任务")
        while self._task_grid.count():
            item = self._task_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._cards.clear()
        columns = max(1, self._columns)
        for index, task in enumerate(visible):
            card = TaskCard(task, self._task_container)
            card.edit_requested.connect(self.edit_task_by_id)
            card.test_requested.connect(self._test_task)
            card.skip_requested.connect(self._skip_task)
            card.toggle_requested.connect(self._toggle_task)
            card.refresh_dynamic(paused_all=self._paused_all)
            row, col = divmod(index, columns)
            self._task_grid.addWidget(card, row, col)
            self._cards[task.id] = card
        for col in range(columns):
            self._task_grid.setColumnStretch(col, 1)
        if not visible:
            empty_text = (
                "还没有任务。\n点击右上角「新建任务」，设置第一个定时播放。"
                if not self._tasks
                else "这个筛选下暂时没有任务。"
            )
            empty = QLabel(empty_text)
            empty.setObjectName("Muted")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setMinimumHeight(160)
            empty.setWordWrap(True)
            self._task_grid.addWidget(empty, 0, 0, 1, columns)
        self._refresh_countdown()
        self._refresh_today_list()
        self._update_header_subtitle()

    def _refresh_cards_dynamic(self) -> None:
        now = datetime.now()
        for card in self._cards.values():
            card.refresh_dynamic(now, self._paused_all)

    def _refresh_countdown(self) -> None:
        now = datetime.now()
        occurrence = first_upcoming(self._tasks, now)
        next_task = self._task_by_id(occurrence.task_id) if occurrence is not None else None
        if occurrence is None or next_task is None:
            self._ring.set_values(0, 3600, paused=self._paused_all)
            self._next_task_label.setText("没有待触发任务")
            self._next_meta.setText("新建一个任务，让时间开始工作")
            self._next_advance.setText("")
            self._next_badge.set_data("已暂停" if self._paused_all else "待安排", "warning" if self._paused_all else "faint")
        else:
            remaining = max(0, int((occurrence.trigger - now).total_seconds()))
            self._ring.set_values(
                remaining,
                3600,
                task=next_task.name,
                paused=self._paused_all,
            )
            self._next_task_label.setText(next_task.name)
            self._next_meta.setText(f"{next_task.weekdays_text} · {next_task.scheduled_label()}")
            self._next_advance.setText(next_task.advance_label())
            tone = "warning" if self._paused_all else "accent"
            badge = "已暂停" if self._paused_all else ("今天" if occurrence.trigger.date() == now.date() else "即将")
            self._next_badge.set_data(badge, tone)
        for card in self._cards.values():
            card.refresh_dynamic(now, self._paused_all)
        self._update_header_subtitle()

    def _refresh_today_list(self) -> None:
        while self._today_list.count():
            item = self._today_list.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        ordered = sorted(self._tasks, key=lambda task: task.at)[:3]
        for task in ordered:
            self._today_list.addWidget(TodayRow(task, paused_all=self._paused_all))
        self._today_count.setText(f"{len(ordered)} 项")

    def _update_header_subtitle(self) -> None:
        active = sum(1 for task in self._tasks if task.enabled)
        now = datetime.now()
        occurrence = first_upcoming(self._tasks, now)
        if occurrence is not None:
            extra = f"下一次 {occurrence.trigger.strftime('%H:%M:%S')}"
        else:
            extra = "今天没有更多触发"
        if self.width() < 900 or self.height() < 560:
            self._date_label.setText(f"{now.month} 月 {now.day} 日 · 周{'一二三四五六日'[now.weekday()]} · {active} 个启用")
        else:
            self._date_label.setText(f"{self._date_text()}   ·   {active} 个启用任务   ·   {extra}")

    # ------------------------------------------------------------------
    # Task actions
    # ------------------------------------------------------------------

    def _task_by_id(self, task_id: str) -> Task | None:
        return next((task for task in self._tasks if task.id == task_id), None)

    def _test_task(self, task_id: str) -> None:
        task = self._task_by_id(task_id)
        if task is None:
            return
        ok, message = (
            self._scheduler.manual_test(task)
            if self._scheduler is not None
            else (False, "调度服务尚未启动")
        )
        if not ok:
            logger.warning("MANUAL TEST id=%s result=failed error=%r", task.id, message)
            self._notify("测试打开失败", f"{task.name}\n{message}", "danger")
            self.show_toast("测试打开失败", message, "danger")
        else:
            self.show_toast("已测试打开", f"{task.name} · {message}", "success")

    def _test_path_from_editor(self, path: str) -> tuple[bool, str]:
        if self._scheduler is None:
            return False, "调度服务尚未启动"
        ok, message = self._scheduler.manual_test_path(path, label="task editor")
        if not ok:
            logger.warning("EDITOR TEST path=%r result=failed error=%r", path, message)
            self._notify("测试打开失败", message, "danger")
        return ok, message

    def _skip_task(self, task_id: str) -> None:
        task = self._task_by_id(task_id)
        if task is None:
            return
        task.skip_next = not task.skip_next
        self._save_config("skip next")
        self._refresh_filter_and_cards()
        self._update_tray_state()
        self.show_toast(
            "已跳过下一次" if task.skip_next else "已取消跳过",
            task.name,
            "warning" if task.skip_next else "success",
        )

    def _toggle_task(self, task_id: str) -> None:
        task = self._task_by_id(task_id)
        if task is None:
            return
        task.enabled = not task.enabled
        self._save_config("toggle task")
        self._refresh_filter_and_cards()
        self._update_tray_state()
        self.show_toast(
            "任务已启用" if task.enabled else "任务已暂停",
            task.name,
            "success" if task.enabled else "warning",
        )

    def edit_task_by_id(self, task_id: str) -> None:
        task = self._task_by_id(task_id)
        if task is not None:
            self.open_editor(task)

    def open_new_task(self) -> None:
        self.open_editor(None)

    def open_editor(self, task: Task | None) -> None:
        if self._editor is not None:
            try:
                self._editor.raise_()
                self._editor.activateWindow()
            except Exception:
                pass
            return
        try:
            from .task_editor import TaskEditorDialog
        except Exception:
            logger.exception("Could not import task editor")
            self.show_toast("编辑器加载失败", "请查看日志中的异常信息。", "danger")
            return
        self._toast.hide()
        self._editor_backdrop.setGeometry(self._root.rect())
        self._editor_backdrop.show()
        self._editor_backdrop.raise_()
        try:
            dialog = TaskEditorDialog(self, task=task, test_callback=self._test_path_from_editor)
        except Exception:
            logger.exception("Could not create task editor")
            self._editor_backdrop.hide()
            self.show_toast("编辑器加载失败", "原生 Acrylic 弹窗初始化失败。", "danger")
            return
        self._editor = dialog
        dialog.task_saved.connect(self._on_task_saved)
        dialog.delete_requested.connect(self._on_task_delete)
        dialog.save_precheck_failed.connect(self._on_save_precheck_failed)
        dialog.destroyed.connect(self._on_editor_destroyed)
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        self._center_dialog(dialog)
        dialog.show()
        try:
            dialog.raise_()
            dialog.activateWindow()
        except Exception:
            pass

    def _center_dialog(self, dialog: QWidget) -> None:
        screen = QGuiApplication.primaryScreen()
        available = screen.availableGeometry() if screen else QRect(0, 0, 1280, 800)
        width = min(dialog.width(), available.width() - 40)
        height = min(dialog.height(), available.height() - 40)
        dialog.resize(width, height)
        x = available.center().x() - width // 2
        y = available.center().y() - height // 2
        dialog.move(x, y)

    def _on_editor_destroyed(self) -> None:
        self._editor = None
        self._editor_backdrop.hide()

    def _on_task_saved(self, task: object) -> None:
        if not isinstance(task, Task):
            return
        try:
            task.validate()
        except ValueError as exc:
            self._notify("任务保存失败", str(exc), "danger")
            return
        if not task.file_exists:
            self._on_save_precheck_failed(task.name, task.path)
            return
        replaced = False
        for index, existing in enumerate(self._tasks):
            if existing.id == task.id:
                self._tasks[index] = task
                replaced = True
                break
        if not replaced:
            self._tasks.insert(0, task)
        self._sidebar.set_active("tasks")
        self._filter = "all"
        self._filter_control.set_current("all", emit=False)
        if not self._save_config("task saved"):
            return
        self._refresh_filter_and_cards()
        self._refresh_today_list()
        self._update_tray_state()
        self.show_toast("任务已保存", f"{task.name} · 已写入配置", "success")
        logger.info("Task saved: id=%s name=%r path=%r", task.id, task.name, task.path)

    def _on_task_delete(self, task_id: str) -> None:
        self._tasks = [task for task in self._tasks if task.id != task_id]
        if not self._save_config("task deleted"):
            return
        self._refresh_filter_and_cards()
        self._refresh_today_list()
        self._update_tray_state()
        self.show_toast("任务已删除", "配置已更新。", "warning")
        logger.info("Task deleted: id=%s", task_id)

    # ------------------------------------------------------------------
    # Toast and lifecycle
    # ------------------------------------------------------------------

    def show_toast(self, title: str, message: str = "", tone: str = "accent", *, duration: int = 2600) -> None:
        if not hasattr(self, "_toast"):
            return
        self._toast.show_message(title, message, tone, duration=duration)
        self._toast.raise_()

    def closeEvent(self, event: QEvent) -> None:  # noqa: N802
        if self._quitting or self._tray is None:
            self._tick_timer.stop()
            if self._hotkey_manager is not None:
                self._hotkey_manager.unregister()
            if self._playback is not None:
                self._playback.stop_all()
            if self._scheduler is not None:
                self._scheduler.stop()
            self._save_config("window close")
            super().closeEvent(event)
            return
        # Hide to tray, keep the scheduler alive.
        self.hide()
        event.ignore()
        if not getattr(self, "_hide_notice_shown", False):
            self._hide_notice_shown = True
            self._notify(
                "ChronoGlass 仍在后台运行",
                "窗口已隐藏到托盘，定时任务仍会继续。右键托盘图标可暂停或退出。",
                "accent",
            )
        logger.info("Window hidden to tray; scheduler continues")
