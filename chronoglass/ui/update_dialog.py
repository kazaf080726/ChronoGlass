"""Small liquid-glass update dialog (functional version; visual polish later)."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..core import updater
from ..version import APP_TITLE, __version__
from .theme import build_stylesheet, make_font, qcolor, theme, rgba
from .update_worker import UpdateCheckWorker, UpdateDownloadWorker

logger = logging.getLogger(__name__)


class UpdateDialog(QDialog):
    apply_requested = Signal(str)
    config_changed = Signal()

    def __init__(self, config: object, install_dir: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._config = config
        self._install = Path(install_dir)
        self._check_worker: UpdateCheckWorker | None = None
        self._download_worker: UpdateDownloadWorker | None = None
        self._prepared: updater.PreparedUpdate | None = None
        self._check: updater.UpdateCheck | None = None
        self._busy = False
        self.setWindowTitle(f"{APP_TITLE} · 软件更新")
        self.setMinimumWidth(660)
        self.resize(700, 560)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setStyleSheet(
            f"QDialog {{ background: {qcolor(theme().window_top)}; color: {qcolor(theme().text)}; }}"
        )
        self._build_ui()
        self._load_config()

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 18)
        root.setSpacing(12)

        title = QLabel("软件更新")
        title.setFont(make_font(22, QFont.Weight.DemiBold, display=True))
        root.addWidget(title)
        self._version_label = QLabel(f"当前版本 {__version__}")
        self._version_label.setObjectName("Muted")
        root.addWidget(self._version_label)

        source_box = QWidget()
        source_layout = QVBoxLayout(source_box)
        source_layout.setContentsMargins(0, 8, 0, 0)
        source_layout.setSpacing(5)
        source_layout.addWidget(self._small_label("更新来源（固定）"))
        source_label = QLabel(f"github.com/{updater.fixed_repo()}")
        source_label.setFont(make_font(13, QFont.Weight.DemiBold))
        source_layout.addWidget(source_label)
        source_layout.addWidget(
            self._small_label("无需填写来源；检查更新会直接使用上面的官方 Releases 地址。")
        )
        root.addWidget(source_box)

        auto_row = QHBoxLayout()
        self._auto_check = QCheckBox("启动后自动检查更新")
        self._auto_check.toggled.connect(self._on_auto_check_toggled)
        auto_row.addWidget(self._auto_check)
        auto_row.addStretch(1)
        root.addLayout(auto_row)

        action_row = QHBoxLayout()
        self._check_button = QPushButton("检查更新")
        self._check_button.setFixedHeight(38)
        self._check_button.clicked.connect(self._start_check)
        action_row.addWidget(self._check_button)
        self._status = QLabel("尚未检查")
        self._status.setObjectName("Muted")
        self._status.setWordWrap(True)
        action_row.addWidget(self._status, 1)
        root.addLayout(action_row)

        self._progress = QProgressBar()
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._progress.setTextVisible(True)
        self._progress.hide()
        root.addWidget(self._progress)

        self._release_label = QLabel("")
        self._release_label.setFont(make_font(14, QFont.Weight.DemiBold))
        self._release_label.hide()
        root.addWidget(self._release_label)

        self._notes = QTextBrowser()
        self._notes.setOpenExternalLinks(True)
        self._notes.setMinimumHeight(140)
        self._notes.setMaximumHeight(230)
        self._notes.setStyleSheet(
            f"QTextBrowser {{ background: {qcolor(theme().field, 12 if theme().is_dark else 90)};"
            f" border: 1px solid {rgba(theme().text, 28)}; border-radius: 10px;"
            f" color: {qcolor(theme().muted)}; padding: 8px; }}"
        )
        self._notes.hide()
        root.addWidget(self._notes, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self._install_button = QPushButton("下载并安装")
        self._install_button.setObjectName("Primary")
        self._install_button.setFixedHeight(38)
        self._install_button.setEnabled(False)
        self._install_button.clicked.connect(self._start_download)
        buttons.addWidget(self._install_button)
        self._apply_button = QPushButton("立即重启并安装")
        self._apply_button.setObjectName("Primary")
        self._apply_button.setFixedHeight(38)
        self._apply_button.hide()
        self._apply_button.clicked.connect(self._apply_now)
        buttons.addWidget(self._apply_button)
        self._close_button = QPushButton("关闭")
        self._close_button.setFixedHeight(38)
        self._close_button.clicked.connect(self.reject)
        buttons.addWidget(self._close_button)
        root.addLayout(buttons)

    def _small_label(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("Caption")
        label.setWordWrap(True)
        return label

    def _load_config(self) -> None:
        self._auto_check.blockSignals(True)
        self._auto_check.setChecked(bool(getattr(self._config, "update_auto_check", True)))
        self._auto_check.blockSignals(False)
        if not (self._install / "ChronoGlass.exe").is_file():
            self._status.setText("开发模式：可检查和下载，但不能执行覆盖安装。")

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------

    def _on_auto_check_toggled(self, checked: bool) -> None:
        self._config.update_auto_check = bool(checked)
        self.config_changed.emit()

    # ------------------------------------------------------------------
    # Check
    # ------------------------------------------------------------------

    def _start_check(self) -> None:
        if self._busy:
            return
        try:
            self._config.validate()
        except Exception as exc:
            self._status.setText(f"配置不合法：{exc}")
            return
        self._prepared = None
        self._check = None
        self._notes.hide()
        self._release_label.hide()
        self._install_button.setEnabled(False)
        self._apply_button.hide()
        self._set_busy(True)
        self._status.setText("正在连接更新源…")
        worker = UpdateCheckWorker(self._config, self)
        self._check_worker = worker
        worker.completed.connect(self._on_checked)
        worker.failed.connect(self._on_check_failed)
        worker.finished.connect(self._on_check_worker_finished)
        worker.start()

    def _on_check_worker_finished(self) -> None:
        self._set_busy(False)
        if self._check_worker is None:
            return
        self._check_worker.deleteLater()
        self._check_worker = None

    def _on_checked(self, result: object) -> None:
        self._check = result if isinstance(result, updater.UpdateCheck) else None
        if self._check is None:
            self._status.setText("未收到更新信息")
            return
        if not self._check.available:
            self._status.setText(self._check.message)
            return
        release = self._check.release
        if release is None:
            self._status.setText("更新信息不完整")
            return
        self._status.setText(f"发现新版本 {release.version}")
        self._release_label.setText(
            f"新版本 {release.version} · {updater.human_size(release.asset.size)}"
        )
        self._release_label.show()
        notes = release.notes.strip() or "（Release 没有说明）"
        self._notes.setPlainText(notes)
        self._notes.show()
        self._install_button.setText(f"下载并安装 {release.version}")
        self._install_button.setEnabled(True)
        logger.info("Update available: %s -> %s", __version__, release.version)

    def _on_check_failed(self, message: str) -> None:
        self._status.setText(f"检查失败：{message}")
        self._install_button.setEnabled(False)

    # ------------------------------------------------------------------
    # Download / apply
    # ------------------------------------------------------------------

    def _start_download(self) -> None:
        if self._busy or self._check is None or self._check.release is None:
            return
        self._install_button.setEnabled(False)
        self._progress.setValue(0)
        self._progress.show()
        self._status.setText("正在下载并校验 SHA256…")
        self._set_busy(True)
        worker = UpdateDownloadWorker(self._check.release, self._install, self)
        self._download_worker = worker
        worker.progress.connect(self._on_progress)
        worker.completed.connect(self._on_downloaded)
        worker.failed.connect(self._on_download_failed)
        worker.finished.connect(self._on_download_worker_finished)
        worker.start()

    def _on_download_worker_finished(self) -> None:
        self._set_busy(False)
        if self._download_worker is None:
            return
        self._download_worker.deleteLater()
        self._download_worker = None

    def _on_progress(self, current: int, total: int) -> None:
        if total > 0:
            self._progress.setRange(0, total)
            self._progress.setValue(min(current, total))
            self._progress.setFormat(f"%p%  {updater.human_size(current)} / {updater.human_size(total)}")
        else:
            self._progress.setRange(0, 0)

    def _on_downloaded(self, prepared: object) -> None:
        if not isinstance(prepared, updater.PreparedUpdate):
            self._status.setText("下载结果异常")
            return
        self._prepared = prepared
        self._progress.setValue(self._progress.maximum())
        self._status.setText("下载完成，SHA256 校验通过。")
        if (self._install / "ChronoGlass.exe").is_file() and self._install == updater.install_dir():
            self._install_button.hide()
            self._apply_button.show()
            self._apply_button.setEnabled(True)
        else:
            self._status.setText(
                "下载和校验通过（开发模式/非安装目录：未执行覆盖）。"
            )

    def _on_download_failed(self, message: str) -> None:
        self._progress.hide()
        self._status.setText(f"下载失败：{message}")
        self._install_button.setEnabled(True)

    def _apply_now(self) -> None:
        if self._prepared is None or self._busy:
            return
        answer = QMessageBox.question(
            self,
            "立即安装更新",
            "程序将关闭，更新器会保留 data 与 logs，覆盖程序文件，然后启动新版本。\n"
            "如果新版本启动失败，会自动回滚。\n\n现在继续吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.apply_requested.emit(str(self._prepared.script))

    # ------------------------------------------------------------------
    # Busy / close
    # ------------------------------------------------------------------

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._check_button.setEnabled(not busy)
        self._auto_check.setEnabled(not busy)
        self._close_button.setEnabled(not busy)

    def reject(self) -> None:  # noqa: N802
        if self._busy:
            self._status.setText("正在下载/校验，请稍候。")
            return
        super().reject()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._busy:
            self._status.setText("正在下载/校验，请稍候。")
            event.ignore()
            return
        if self._check_worker is not None:
            self._check_worker.quit()
            self._check_worker.wait(1000)
        if self._download_worker is not None:
            self._download_worker.quit()
            self._download_worker.wait(1000)
        event.accept()
