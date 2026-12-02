"""Atomic JSON configuration persistence with automatic 3-version backups."""

from __future__ import annotations

import json
import logging
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from ..platform_info import data_root
from .models import AppConfig

logger = logging.getLogger(__name__)
BACKUP_LIMIT = 3


class ConfigError(Exception):
    pass


class ConfigStore:
    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = Path(data_dir) if data_dir else data_root()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.data_dir / "config.json"
        self.backup_dir = self.data_dir / "backups"
        self.backup_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------

    def load(self) -> AppConfig:
        if not self.config_path.exists():
            logger.info("No config yet; using defaults: %s", self.config_path)
            return AppConfig()
        try:
            return self._read_config(self.config_path)
        except Exception as exc:
            logger.exception("Config load failed: %s", exc)
            corrupt = self.data_dir / f"config.corrupt-{datetime.now():%Y%m%d-%H%M%S}.json"
            try:
                shutil.copy2(self.config_path, corrupt)
                logger.error("Preserved corrupt config at %s", corrupt)
            except Exception:
                logger.exception("Could not preserve corrupt config")
            restored = self._try_restore_newest_backup()
            if restored is not None:
                logger.warning("Restored config from backup")
                return restored
            logger.error("No usable backup; starting with default config")
            return AppConfig()

    def _read_config(self, path: Path) -> AppConfig:
        raw = path.read_text(encoding="utf-8")
        data: Any = json.loads(raw)
        if not isinstance(data, dict):
            raise ConfigError("配置根节点必须是 JSON 对象")
        config = AppConfig.from_dict(data)
        return config

    def _try_restore_newest_backup(self) -> AppConfig | None:
        for path in self.backup_paths(reverse=True):
            try:
                config = self._read_config(path)
                self._write_atomic(self.config_path, config)
                return config
            except Exception:
                logger.exception("Backup unusable: %s", path)
        return None

    # ------------------------------------------------------------------
    # Saving
    # ------------------------------------------------------------------

    def save(self, config: AppConfig, *, reason: str = "update") -> None:
        config.validate()
        try:
            if self.config_path.exists():
                self._backup_current()
            self._write_atomic(self.config_path, config)
            logger.info("Config saved (%s), tasks=%d, paused=%s", reason, len(config.tasks), config.paused)
        except Exception as exc:
            logger.exception("Config save failed")
            raise ConfigError(f"配置保存失败: {exc}") from exc

    def _backup_current(self) -> Path:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        target = self.backup_dir / f"config-{stamp}.json"
        shutil.copy2(self.config_path, target)
        self._prune_backups()
        return target

    def _prune_backups(self) -> None:
        backups = self.backup_paths()
        for old in backups[:-BACKUP_LIMIT]:
            try:
                old.unlink()
            except OSError:
                logger.exception("Could not remove old backup: %s", old)

    def backup_paths(self, reverse: bool = False) -> list[Path]:
        paths = sorted(self.backup_dir.glob("config-*.json"), key=lambda p: p.name)
        return list(reversed(paths)) if reverse else paths

    def _write_atomic(self, path: Path, config: AppConfig) -> None:
        tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        payload = json.dumps(config.to_dict(), ensure_ascii=False, indent=2)
        with tmp.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)

    # ------------------------------------------------------------------
    # Import / export
    # ------------------------------------------------------------------

    def export_to(self, destination: Path | str, config: AppConfig) -> Path:
        config.validate()
        target = Path(destination)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(config.to_dict(), ensure_ascii=False, indent=2)
        tmp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
        tmp.write_text(payload, encoding="utf-8", newline="\n")
        os.replace(tmp, target)
        logger.info("Config exported to %s", target)
        return target

    def import_from(self, source: Path | str) -> AppConfig:
        path = Path(source)
        try:
            config = self._read_config(path)
        except Exception as exc:
            logger.exception("Config import failed: %s", path)
            raise ConfigError(f"导入文件无效: {exc}") from exc
        self.save(config, reason="import")
        logger.info("Config imported from %s", path)
        return config
