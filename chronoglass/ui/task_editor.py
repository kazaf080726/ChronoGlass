"""Task editor dialog for the P0-A visual prototype.

It is a real top-level Acrylic dialog (qtframelesskit) so the editor and the
tray panel can eventually share the same true background-blur technique.
Validation is real; the "test" action is intentionally a simulated toast in
P0-A because actually launching files belongs to P0-B.
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Callable

from PySide6.QtCore import (
    QDate,
    QEasingCurve,
    QEvent,
    QPropertyAnimation,
    QRegularExpression,
    QRectF,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QFont, QGuiApplication, QKeySequence, QPainter, QRegularExpressionValidator, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .icons import make_app_icon
from .painting import paint_window_body
from ..core.models import Task
from .theme import make_font, rgba, theme
from .widgets import (
    FileDropZone,
    GlassButton,
    GlassCard,
    GlassComboBox,
    GlassToast,
    IconButton,
    IconText,
    SegmentedControl,
    WeekdayPicker,
    field_label,
    make_line_edit,
    muted_label,
    section_title,
)

logger = logging.getLogger(__name__)

try:
    from qtframelesskit import FramelessAcrylicDialog

    QTFK_DIALOG_AVAILABLE = True
    DIALOG_IMPORT_ERROR = ""
except Exception as exc:  # pragma: no cover - fallback probe
    FramelessAcrylicDialog = QDialog  # type: ignore[assignment,misc]
    QTFK_DIALOG_AVAILABLE = False
    DIALOG_IMPORT_ERROR = str(exc)
    logger.warning("qtframelesskit dialog unavailable: %s", exc)

_DIALOG_BASE = FramelessAcrylicDialog if QTFK_DIALOG_AVAILABLE else QDialog


class EditorSurface(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        from .theme import performance_mode

        paint_window_body(
            painter,
            QRectF(self.rect()).adjusted(0, 0, -1, -1),
            theme(),
            0.36,
            window_alpha=255 if performance_mode() else (204 if theme().is_dark else 226),
        )


class TaskEditorDialog(_DIALOG_BASE):
    task_saved = Signal(object)
    delete_requested = Signal(str)
    save_precheck_failed = Signal(str, str)

    def __init__(
        self,
        parent: QWidget | None = None,
        task: Task | None = None,
        *,
        test_callback: Callable[[str], tuple[bool, str]] | None = None,
    ) -> None:
        self._editing = task
        self._delete_armed = False
        self._test_callback = test_callback
        if QTFK_DIALOG_AVAILABLE:
            super().__init__(
                parent=parent,
                hint=[],
                flags=[],
                gradientColor="161C27B8" if theme().is_dark else "F5F8FCD0",
            )
            try:
                self.setTitleBarVisible(False)
            except Exception:
                logger.exception("Could not hide qtframelesskit dialog titlebar")
        else:
            super().__init__(parent)
            self.setWindowTitle("编辑任务" if task else "新建任务")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setMinimumWidth(720)
        self.resize(840, 720)
        try:
            self.setWindowIcon(make_app_icon())
        except Exception:
            pass

        self._toast: GlassToast | None = None
        self._first_show = True
        self._surface: EditorSurface | None = None
        self._build_ui()
        self._populate(task)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self._escape = QShortcut(QKeySequence("Escape"), self)
        self._escape.activated.connect(self.reject)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        surface = EditorSurface()
        self._surface = surface
        outer = QVBoxLayout(surface)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        header = QWidget()
        header.setFixedHeight(86)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(28, 20, 22, 10)
        header_layout.setSpacing(14)
        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(3)
        self._title = QLabel("新建任务")
        self._title.setFont(make_font(23, QFont.Weight.DemiBold, display=True))
        self._subtitle = QLabel("让文件在正确的时间出现。")
        self._subtitle.setObjectName("Muted")
        title_box.addWidget(self._title)
        title_box.addWidget(self._subtitle)
        header_layout.addLayout(title_box, 1)
        self._close_button = IconButton("close", tooltip="关闭", size=34, icon_size=15)
        self._close_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._close_button.clicked.connect(self.reject)
        header_layout.addWidget(self._close_button, 0, Qt.AlignmentFlag.AlignTop)
        outer.addWidget(header)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFixedHeight(1)
        divider.setStyleSheet(f"background: {rgba(theme().text, 20)}; border: none;")
        outer.addWidget(divider)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        form = QWidget()
        form.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        form_outer = QVBoxLayout(form)
        form_outer.setContentsMargins(26, 16, 26, 16)
        form_outer.setSpacing(14)
        columns = QHBoxLayout()
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(22)
        scroll.setWidget(form)
        outer.addWidget(scroll, 1)

        # --- Left: file, name, weekdays --------------------------------
        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(8)
        left.addWidget(section_title("文件与播放列表"))
        left.addWidget(muted_label("可多选；顺序就是播放顺序。", caption=True))
        self._file_zone = FileDropZone()
        self._file_zone.setFixedHeight(112)
        self._file_zone.pathChanged.connect(self._on_file_changed)
        self._file_zone.pathsChanged.connect(self._on_paths_changed)
        left.addWidget(self._file_zone)
        self._file_hint = QLabel("")
        self._file_hint.setObjectName("Caption")
        self._file_hint.setWordWrap(True)
        left.addWidget(self._file_hint)
        playlist_row = QHBoxLayout()
        playlist_row.setContentsMargins(0, 0, 0, 0)
        playlist_row.setSpacing(8)
        self._playlist_summary = QLabel("播放列表：0 个文件")
        self._playlist_summary.setObjectName("Caption")
        playlist_row.addWidget(self._playlist_summary, 1)
        self._clear_files_button = GlassButton("清空列表", variant="ghost", height=28, min_width=76)
        self._clear_files_button.clicked.connect(self._clear_files)
        playlist_row.addWidget(self._clear_files_button)
        left.addLayout(playlist_row)
        left.addSpacing(8)

        left.addWidget(field_label("任务名称"))
        self._name_edit = make_line_edit("例如：周一晨会 · 项目汇报")
        self._name_edit.textChanged.connect(self._clear_error)
        left.addWidget(self._name_edit)
        left.addSpacing(8)

        left.addWidget(field_label("星期（按星期循环时生效）"))
        self._weekdays = WeekdayPicker()
        left.addWidget(self._weekdays)
        self._weekday_hint = muted_label("每天 / 单次模式会忽略星期选择。", caption=True)
        left.addWidget(self._weekday_hint)
        left.addSpacing(8)
        note = GlassCard(radius=10, shadow=False, hoverable=False)
        note.setFixedHeight(102)
        note.content_layout.setSpacing(5)
        note_head = IconText("shield", "执行边界", tone="success", font_size=12)
        note.content_layout.addWidget(note_head)
        note_body = QLabel("到点后由 Windows 默认程序打开所选文件；ChronoGlass 不会复制或修改原文件。")
        note_body.setObjectName("Muted")
        note_body.setWordWrap(True)
        note.content_layout.addWidget(note_body)
        left.addWidget(note)
        left.addStretch(1)
        left.addWidget(muted_label("P1 · 配置自动保存并备份", caption=True))
        form_layout = columns
        form_layout.addLayout(left, 5)

        divider_v = QFrame()
        divider_v.setFrameShape(QFrame.Shape.VLine)
        divider_v.setFixedWidth(1)
        divider_v.setStyleSheet(f"background: {rgba(theme().text, 14)}; border: none;")
        form_layout.addWidget(divider_v)

        # --- Right: trigger, bounds, open method -----------------------
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(10)
        right.addWidget(section_title("时间与触发"))

        self._time_edit = QLineEdit()
        self._time_edit.setPlaceholderText("HH:mm:ss")
        self._time_edit.setMaxLength(8)
        self._time_edit.setToolTip("24 小时制，格式 HH:mm:ss，例如 18:30:00")
        self._time_edit.setValidator(
            QRegularExpressionValidator(
                QRegularExpression(r"^(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d$"), self._time_edit
            )
        )
        self._time_edit.setFixedHeight(42)
        right.addLayout(self._inline_row("触发时间", self._time_edit))

        self._repeat_combo = GlassComboBox()
        self._repeat_combo.addItem("按星期循环", "weekly")
        self._repeat_combo.addItem("每天", "daily")
        self._repeat_combo.addItem("单次", "once")
        self._repeat_combo.setFixedHeight(42)
        self._repeat_combo.currentIndexChanged.connect(self._on_repeat_changed)
        right.addLayout(self._inline_row("循环方式", self._repeat_combo))

        advance_box = QWidget()
        advance_layout = QHBoxLayout(advance_box)
        advance_layout.setContentsMargins(0, 0, 0, 0)
        advance_layout.setSpacing(8)
        self._advance_minutes = QSpinBox()
        self._advance_minutes.setRange(0, 1440)
        self._advance_minutes.setSuffix(" 分")
        self._advance_minutes.setFixedHeight(42)
        self._advance_seconds = QSpinBox()
        self._advance_seconds.setRange(0, 59)
        self._advance_seconds.setSuffix(" 秒")
        self._advance_seconds.setFixedHeight(42)
        advance_layout.addWidget(self._advance_minutes, 1)
        advance_layout.addWidget(self._advance_seconds, 1)
        right.addLayout(self._inline_row("提前量", advance_box))

        right.addWidget(self._divider())
        right.addWidget(section_title("时间边界"))
        self._start_date = self._date_edit()
        right.addLayout(self._inline_row("起始日期", self._start_date))
        self._end_date = self._date_edit()
        right.addLayout(self._inline_row("结束日期", self._end_date))

        self._grace_minutes = QSpinBox()
        self._grace_minutes.setRange(0, 1440)
        self._grace_minutes.setSuffix(" 分钟内")
        self._grace_minutes.setFixedHeight(42)
        right.addLayout(self._inline_row("错过补播", self._grace_minutes))
        right.addWidget(muted_label("窗口内补播；超过窗口跳过并记日志。", caption=True))

        right.addWidget(self._divider())
        right.addWidget(field_label("打开方式"))
        self._open_method = SegmentedControl(
            [("default", "系统默认程序"), ("builtin", "内置播放器")]
        )
        self._open_method.currentChanged.connect(self._on_open_method_changed)
        right.addWidget(self._open_method)
        self._open_method_hint = muted_label(
            "默认程序最兼容；内置播放器支持音量、淡入、循环与全屏。", caption=True
        )
        self._open_method_hint.setWordWrap(True)
        right.addWidget(self._open_method_hint)
        right.addStretch(1)
        form_layout.addLayout(right, 4)
        form_outer.addLayout(columns)

        # --- Playback options -----------------------------------------
        playback_card = GlassCard(radius=12, shadow=False, hoverable=False)
        playback_card.content_layout.setSpacing(9)
        playback_card.content_layout.addWidget(section_title("播放选项"))
        self._playback_note = muted_label(
            "内置播放器独家项：音量、淡入、循环、全屏、指定显示器；默认程序只使用列表顺序与间隔。",
            caption=True,
        )
        self._playback_note.setWordWrap(True)
        playback_card.content_layout.addWidget(self._playback_note)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        self._volume_spin = QSpinBox()
        self._volume_spin.setRange(0, 100)
        self._volume_spin.setSuffix(" %")
        self._volume_spin.setFixedHeight(36)
        self._fade_spin = QSpinBox()
        self._fade_spin.setRange(0, 30)
        self._fade_spin.setSuffix(" 秒")
        self._fade_spin.setFixedHeight(36)
        self._interval_spin = QSpinBox()
        self._interval_spin.setRange(0, 3600)
        self._interval_spin.setSuffix(" 秒")
        self._interval_spin.setFixedHeight(36)
        self._interval_spin.setToolTip("播放列表中相邻两个文件的等待时间")
        self._priority_spin = QSpinBox()
        self._priority_spin.setRange(0, 9)
        self._priority_spin.setFixedHeight(36)
        self._priority_spin.setToolTip("同时到点时，优先级高的先执行；全局策略在托盘菜单选择")
        for col, (label_text, widget) in enumerate(
            (
                ("初始音量", self._volume_spin),
                ("淡入", self._fade_spin),
                ("播放间隔", self._interval_spin),
                ("优先级", self._priority_spin),
            )
        ):
            cell = QVBoxLayout()
            cell.setSpacing(3)
            cell.addWidget(muted_label(label_text, caption=True))
            cell.addWidget(widget)
            grid.addLayout(cell, 0, col)
        playback_card.content_layout.addLayout(grid)

        checks = QGridLayout()
        checks.setContentsMargins(0, 0, 0, 0)
        checks.setHorizontalSpacing(16)
        checks.setVerticalSpacing(6)
        self._loop_check = QCheckBox("循环播放列表")
        self._mute_check = QCheckBox("播放前静音其它应用")
        self._screensaver_check = QCheckBox("播放时阻止屏保/睡眠")
        self._restore_check = QCheckBox("结束后恢复系统静音状态")
        self._notify_check = QCheckBox("播放完成后托盘通知")
        self._fullscreen_check = QCheckBox("内置播放器全屏")
        for index, check in enumerate(
            (
                self._loop_check,
                self._mute_check,
                self._screensaver_check,
                self._restore_check,
                self._notify_check,
                self._fullscreen_check,
            )
        ):
            checks.addWidget(check, index // 3, index % 3)
        playback_card.content_layout.addLayout(checks)

        display_row = QHBoxLayout()
        display_row.setContentsMargins(0, 0, 0, 0)
        display_row.setSpacing(10)
        display_row.addWidget(muted_label("指定显示器", caption=True))
        self._display_combo = QComboBox()
        self._display_combo.setFixedHeight(36)
        self._display_combo.addItem("主显示器（自动）", "")
        for screen in QGuiApplication.screens():
            self._display_combo.addItem(screen.name(), screen.name())
        display_row.addWidget(self._display_combo, 1)
        playback_card.content_layout.addLayout(display_row)
        form_outer.addWidget(playback_card)
        form_outer.addStretch(1)

        # --- Footer ----------------------------------------------------
        footer = QWidget()
        footer.setFixedHeight(90)
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(26, 8, 22, 12)
        footer_layout.setSpacing(4)
        self._error = QLabel("")
        self._error.setObjectName("ErrorText")
        self._error.setFixedHeight(16)
        footer_layout.addWidget(self._error)
        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(8)
        self._delete_button = GlassButton("删除任务", variant="danger", icon="trash", height=38)
        self._delete_button.clicked.connect(self._confirm_delete)
        self._delete_button.hide()
        buttons.addWidget(self._delete_button)
        self._test_button = GlassButton("测试打开", variant="ghost", icon="play", height=38)
        self._test_button.clicked.connect(self._test_open)
        buttons.addWidget(self._test_button)
        buttons.addStretch(1)
        self._cancel_button = GlassButton("取消", variant="ghost", height=38, min_width=72)
        self._cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self._cancel_button)
        self._save_button = GlassButton(
            "保存任务" if self._editing is None else "保存修改",
            variant="primary",
            icon="check",
            height=40,
            min_width=118,
        )
        self._save_button.clicked.connect(self._save)
        buttons.addWidget(self._save_button)
        footer_layout.addLayout(buttons)
        outer.addWidget(footer)

        if QTFK_DIALOG_AVAILABLE:
            self_layout = self.layout()
            if self_layout is not None:
                self_layout.setContentsMargins(0, 0, 0, 0)
                self_layout.setSpacing(0)
                self_layout.addWidget(surface, 1)
            else:
                fallback_layout = QVBoxLayout(self)
                fallback_layout.setContentsMargins(0, 0, 0, 0)
                fallback_layout.addWidget(surface)
        else:
            fallback_layout = QVBoxLayout(self)
            fallback_layout.setContentsMargins(0, 0, 0, 0)
            fallback_layout.addWidget(surface)

    def _inline_row(self, label_text: str, control: QWidget) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        label = field_label(label_text)
        label.setFixedWidth(88)
        row.addWidget(label, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(control, 1)
        return row

    def _date_edit(self) -> QDateEdit:
        edit = QDateEdit()
        edit.setCalendarPopup(True)
        edit.setDisplayFormat("yyyy-MM-dd")
        edit.setFixedHeight(42)
        return edit

    def _divider(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {rgba(theme().text, 16)}; border: none;")
        return line

    # ------------------------------------------------------------------
    # Populate
    # ------------------------------------------------------------------

    def showEvent(self, event: QEvent) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._first_show or self._surface is None:
            return
        self._first_show = False
        from .theme import performance_mode

        if performance_mode():
            return
        effect = QGraphicsOpacityEffect(self._surface)
        effect.setOpacity(0.0)
        self._surface.setGraphicsEffect(effect)
        fade = QPropertyAnimation(effect, b"opacity", self)
        fade.setDuration(190)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_effect = effect
        self._fade_animation = fade
        fade.finished.connect(lambda: self._surface.setGraphicsEffect(None))
        fade.start()
        final = self.pos()
        self.move(final.x(), final.y() + 8)
        slide = QPropertyAnimation(self, b"pos", self)
        slide.setDuration(210)
        slide.setStartValue(self.pos())
        slide.setEndValue(final)
        slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._slide_animation = slide
        slide.start()

    def _populate(self, task: Task | None) -> None:
        if task is None:
            now = datetime.now().replace(microsecond=0)
            next_time = (now + timedelta(minutes=30)).time().replace(microsecond=0)
            self._time_edit.setText(next_time.strftime("%H:%M:%S"))
            self._weekdays.set_selected_days({0, 1, 2, 3, 4})
            today = date.today()
            self._start_date.setDate(QDate(today.year, today.month, today.day))
            end = today + timedelta(days=365)
            self._end_date.setDate(QDate(end.year, end.month, end.day))
            self._advance_minutes.setValue(0)
            self._advance_seconds.setValue(0)
            self._grace_minutes.setValue(5)
            self._repeat_combo.setCurrentIndex(0)
            self._open_method.set_current("default", emit=False)
            self._file_zone.clear()
            self._volume_spin.setValue(60)
            self._fade_spin.setValue(0)
            self._interval_spin.setValue(0)
            self._priority_spin.setValue(0)
            self._loop_check.setChecked(False)
            self._mute_check.setChecked(False)
            self._screensaver_check.setChecked(False)
            self._restore_check.setChecked(True)
            self._notify_check.setChecked(True)
            self._fullscreen_check.setChecked(False)
            self._display_combo.setCurrentIndex(0)
            self._delete_button.hide()
            self._file_hint.setText("拖入一个或多个文件；保存时会逐个检查文件是否存在。")
            self._on_open_method_changed("default")
            self._on_paths_changed([])
            return

        self._title.setText("编辑任务")
        self._subtitle.setText("调整时间边界、播放列表与播放方式。")
        self._name_edit.setText(task.name)
        self._file_zone.set_paths(task.all_paths())
        self._time_edit.setText(task.at.strftime("%H:%M:%S"))
        index = self._repeat_combo.findData(task.repeat)
        if index >= 0:
            self._repeat_combo.setCurrentIndex(index)
        self._weekdays.set_selected_days(task.weekdays)
        self._advance_minutes.setValue(task.advance_seconds // 60)
        self._advance_seconds.setValue(task.advance_seconds % 60)
        self._grace_minutes.setValue(max(0, task.grace_seconds // 60))
        self._start_date.setDate(QDate(task.start_date.year, task.start_date.month, task.start_date.day))
        self._end_date.setDate(QDate(task.end_date.year, task.end_date.month, task.end_date.day))
        self._open_method.set_current(
            task.open_method if task.open_method in ("default", "builtin") else "default",
            emit=False,
        )
        self._volume_spin.setValue(task.initial_volume)
        self._fade_spin.setValue(task.fade_in_seconds)
        self._interval_spin.setValue(task.playlist_interval_seconds)
        self._priority_spin.setValue(task.priority)
        self._loop_check.setChecked(task.loop_playlist)
        self._mute_check.setChecked(task.mute_system)
        self._screensaver_check.setChecked(task.prevent_screensaver)
        self._restore_check.setChecked(task.restore_audio)
        self._notify_check.setChecked(task.notify_on_complete)
        self._fullscreen_check.setChecked(task.fullscreen)
        display_index = self._display_combo.findData(task.display_name)
        if display_index < 0:
            self._display_combo.addItem(task.display_name, task.display_name)
            display_index = self._display_combo.count() - 1
        self._display_combo.setCurrentIndex(display_index)
        self._delete_button.show()
        self._on_repeat_changed(self._repeat_combo.currentIndex())
        self._on_open_method_changed(self._open_method.current_key())
        self._file_hint.setText("文件路径已载入；保存时会逐个检查存在性。")
        self._name_edit.setFocus()
        self._name_edit.selectAll()

    # ------------------------------------------------------------------
    # Interactions
    # ------------------------------------------------------------------

    def _clear_files(self) -> None:
        self._file_zone.clear()
        self._on_paths_changed([])

    def _on_file_changed(self, path: str) -> None:
        if path:
            self._clear_error()

    def _on_paths_changed(self, paths: list) -> None:
        count = len(paths)
        self._playlist_summary.setText(f"播放列表：{count} 个文件")
        self._clear_files_button.setEnabled(count > 0)
        if count > 1:
            self._file_hint.setText("将按列表顺序播放；间隔和播放方式在下方设置。")

    def _on_open_method_changed(self, key: str) -> None:
        builtin = key == "builtin"
        for widget in (
            self._volume_spin,
            self._fade_spin,
            self._loop_check,
            self._mute_check,
            self._screensaver_check,
            self._restore_check,
            self._fullscreen_check,
            self._display_combo,
        ):
            widget.setEnabled(builtin)
        self._interval_spin.setEnabled(True)
        self._priority_spin.setEnabled(True)
        if builtin:
            self._open_method_hint.setText("内置播放器：支持音频/视频、音量/淡入/循环/全屏、指定显示器。")
        else:
            self._open_method_hint.setText("系统默认程序：兼容最广；播放列表会按顺序交给 Windows 打开。")

    def _on_repeat_changed(self, _index: int) -> None:
        enabled = self._repeat_combo.currentData() == "weekly"
        self._weekdays.setEnabled(enabled)
        self._weekday_hint.setEnabled(enabled)

    def _clear_error(self, *_args: object) -> None:
        self._error.setText("")

    def _set_error(self, text: str) -> None:
        self._error.setText(text)

    def _test_open(self) -> None:
        path = self._file_zone.path().strip()
        if not path:
            self._set_error("请先选择一个文件，再测试打开。")
            return
        if not Path(path).is_file():
            error = "文件不存在，无法测试打开。"
            self._set_error(error)
            logger.warning("TEST PRECHECK path=%r result=missing_file", path)
            return
        self._clear_error()
        if self._toast is None:
            self._toast = GlassToast(self)
        if self._test_callback is not None:
            ok, message = self._test_callback(path)
            self._toast.show_message(
                "测试打开成功" if ok else "测试打开失败",
                message,
                "success" if ok else "danger",
                duration=2800,
            )
        else:
            self._toast.show_message(
                "测试打开",
                f"正在用 Windows 默认程序打开：{path.rsplit(chr(92), 1)[-1]}",
                "accent",
                duration=2400,
            )
        self._toast.raise_()

    def _confirm_delete(self) -> None:
        if self._editing is None:
            return
        if not self._delete_armed:
            self._delete_armed = True
            self._delete_button.setText("再次点击确认")
            QTimer.singleShot(3000, self._disarm_delete)
            return
        self.delete_requested.emit(self._editing.id)
        self.accept()

    def _disarm_delete(self) -> None:
        if self._editing is None:
            return
        self._delete_armed = False
        self._delete_button.setText("删除任务")

    def _save(self) -> None:
        name = self._name_edit.text().strip()
        paths = self._file_zone.paths()
        if not name:
            self._set_error("请给任务起一个名字。")
            self._name_edit.setFocus()
            return
        if not paths:
            self._set_error("请选择至少一个要打开的文件。")
            return
        repeat = self._repeat_combo.currentData() or "weekly"
        weekdays = self._weekdays.selected_days()
        if repeat == "weekly" and not weekdays:
            self._set_error("按星期循环至少需要选择一个星期。")
            return
        start = self._start_date.date().toPython()
        end = self._end_date.date().toPython()
        if start > end:
            self._set_error("起始日期不能晚于结束日期。")
            return
        try:
            at = time.fromisoformat(self._time_edit.text().strip())
        except ValueError:
            self._set_error("触发时间格式应为 HH:mm:ss，例如 18:30:00。")
            self._time_edit.setFocus()
            return
        advance = self._advance_minutes.value() * 60 + self._advance_seconds.value()
        grace = self._grace_minutes.value() * 60
        existing = self._editing
        task = Task(
            name=name,
            path=paths[0],
            files=paths,
            at=at,
            weekdays=set(weekdays) if repeat == "weekly" else {0, 1, 2, 3, 4, 5, 6},
            repeat=repeat,
            advance_seconds=advance,
            grace_seconds=grace,
            start_date=start,
            end_date=end,
            enabled=True if existing is None else existing.enabled,
            skip_next=False if existing is None else existing.skip_next,
            priority=self._priority_spin.value(),
            open_method=self._open_method.current_key() or "default",
            initial_volume=self._volume_spin.value(),
            fade_in_seconds=self._fade_spin.value(),
            loop_playlist=self._loop_check.isChecked(),
            playlist_interval_seconds=self._interval_spin.value(),
            mute_system=self._mute_check.isChecked(),
            prevent_screensaver=self._screensaver_check.isChecked(),
            restore_audio=self._restore_check.isChecked(),
            notify_on_complete=self._notify_check.isChecked(),
            fullscreen=self._fullscreen_check.isChecked(),
            display_name=str(self._display_combo.currentData() or ""),
            id="" if existing is None else existing.id,
        )
        if existing is None:
            task.id = uuid.uuid4().hex[:10]
        try:
            task.validate()
        except ValueError as exc:
            self._set_error(str(exc))
            return
        missing = task.missing_paths
        if missing:
            names = "、".join(Path(item).name for item in missing[:3])
            extra = f" 等 {len(missing)} 个" if len(missing) > 3 else ""
            self._set_error(f"保存预检失败：文件不存在（{names}{extra}）。")
            logger.warning(
                "SAVE PRECHECK id=%s name=%r paths=%d missing=%d first=%r result=missing_file",
                task.id,
                task.name,
                len(task.all_paths()),
                len(missing),
                missing[0],
            )
            self.save_precheck_failed.emit(task.name, missing[0])
            return
        self.task_saved.emit(task)
        self.accept()
