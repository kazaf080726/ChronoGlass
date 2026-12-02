"""Background workers for update checks and downloads."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from ..core import updater
from ..version import __version__

logger = logging.getLogger(__name__)


class UpdateCheckWorker(QThread):
    completed = Signal(object)  # UpdateCheck
    failed = Signal(str)

    def __init__(self, config: object, parent=None) -> None:
        super().__init__(parent)
        self._config = config

    def run(self) -> None:
        try:
            result = updater.check_for_update(self._config, __version__)
            self.completed.emit(result)
        except Exception as exc:
            logger.exception("Update check failed")
            self.failed.emit(str(exc))


class UpdateDownloadWorker(QThread):
    progress = Signal(int, int)
    completed = Signal(object)  # PreparedUpdate
    failed = Signal(str)

    def __init__(self, release: updater.ReleaseInfo, install: Path, parent=None) -> None:
        super().__init__(parent)
        self._release = release
        self._install = install

    def run(self) -> None:
        try:
            updates = updater.updates_dir(self._install)
            download = updater.download_release(
                self._release,
                updates / "downloads",
                progress=lambda current, total: self.progress.emit(current, total),
            )
            staging = updater.stage_update(download.path, self._install, version=self._release.version)
            script = updater.prepare_updater(
                self._install,
                staging,
                __version__,
                self._release.version,
            )
            self.completed.emit(
                updater.PreparedUpdate(
                    release=self._release,
                    zip_path=download.path,
                    staging=staging,
                    script=script,
                )
            )
        except Exception as exc:
            logger.exception("Update download/stage failed")
            self.failed.emit(str(exc))
