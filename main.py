"""ChronoGlass P0-B entry point.

Usage:
    python main.py              # normal, show the main window
    python main.py --autostart  # silent tray start with the configured delay

The Windows 11 26H2-specific DWM/backdrop calls live in the UI layer; this
module handles logging, single-instance behaviour, config load and app startup.
"""

from __future__ import annotations

import argparse
import ctypes
import logging
import os
import sys
import traceback

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QMessageBox

from chronoglass.core import updater
from chronoglass.core.config_store import ConfigStore
from chronoglass.core.log_setup import setup_logging
from chronoglass.core.single_instance import SingleInstance
from chronoglass.platform_info import detect_platform, logs_root, try_enable_per_monitor_v2
from chronoglass.ui.icons import make_app_icon
from chronoglass.ui.theme import (
    app_font,
    build_stylesheet,
    set_mode,
    set_performance_mode,
)
from chronoglass.version import APP_NAME, APP_TITLE, __version__

logger = logging.getLogger("chronoglass.main")


def _parse_args(argv: list[str]) -> tuple[argparse.Namespace, list[str]]:
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("--autostart", action="store_true", help="start hidden in the tray")
    parser.add_argument("--version", action="store_true", help="print version and exit")
    parser.add_argument("--updated-from", default="", help=argparse.SUPPRESS)
    parser.add_argument("--update-rollback", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--update-test-apply", action="store_true", help=argparse.SUPPRESS)
    args, rest = parser.parse_known_args(argv[1:])
    return args, [argv[0], *rest]


def _install_excepthook(log_path) -> None:
    def handle(exc_type, exc_value, exc_tb) -> None:
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        logger.critical("Unhandled exception:\n%s", text)
        try:
            QMessageBox.critical(
                None,
                "ChronoGlass 发生异常",
                "程序遇到未处理的异常，已写入日志：\n"
                f"{log_path}\n\n{exc_value}",
            )
        except Exception:
            pass
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = handle


def _set_app_user_model_id() -> None:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ChronoGlass.App")
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    args, qt_args = _parse_args(argv)
    if args.version:
        print(f"{APP_NAME} {__version__}")
        return 0

    log_dir = logs_root()
    log_path = setup_logging(log_dir, console=True)
    _install_excepthook(log_path)
    platform = detect_platform()
    logger.info("Starting %s %s", APP_NAME, __version__)
    logger.info(
        "Platform: %s; 26H2=%s composition=%s transparency=%s",
        platform.version_text,
        platform.is_26h2,
        platform.composition,
        platform.transparency,
    )
    logger.info("Log file: %s; autostart_mode=%s", log_path, args.autostart)

    try_enable_per_monitor_v2()
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    _set_app_user_model_id()
    app = QApplication(qt_args)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_TITLE)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("ChronoGlass")
    app.setStyle("Fusion")
    try:
        app.setFont(app_font())
        app.setWindowIcon(make_app_icon())
    except Exception:
        logger.exception("Could not initialize Qt font/icon")
    app.setQuitOnLastWindowClosed(False)

    instance = SingleInstance()
    if not instance.start():
        if not args.autostart:
            instance.notify_existing("show")
            logger.info("Another ChronoGlass instance is running; requested show")
        else:
            logger.info("Another ChronoGlass instance is running; autostart duplicate exits silently")
        return 0

    store = ConfigStore()
    config = store.load()
    set_mode(config.theme)
    set_performance_mode(bool(config.performance_mode))
    app.setStyleSheet(build_stylesheet())

    from chronoglass.ui.main_window import ChronoGlassMainWindow

    try:
        window = ChronoGlassMainWindow(store, config, autostart_mode=bool(args.autostart))
    except Exception:
        logger.exception("Could not create the main window")
        try:
            QMessageBox.critical(
                None,
                "ChronoGlass 启动失败",
                "主窗口初始化失败，程序未启动。\n请把日志文件发给我：\n"
                f"{log_path}",
            )
        except Exception:
            pass
        return 1

    # If there is no tray, the window is the only way to keep the app alive.
    app.setQuitOnLastWindowClosed(window._tray is None)

    def on_instance_message(message: str) -> None:
        logger.info("Received single-instance command: %s", message)
        if message in ("show", "ping"):
            window.show_main()
        elif message == "quit":
            window._quit_app()

    instance.message_received.connect(on_instance_message)

    if args.autostart and window._tray is not None:
        logger.info("Autostart: staying hidden in the system tray")
    else:
        window.show()
        logger.info("Main window shown")
    if window._tray is None:
        logger.warning("System tray unavailable; running as a normal visible window")

    install = updater.install_dir()
    if args.updated_from:
        try:
            updater.mark_startup_ok(install)
            updater.clear_pending(install)
            logger.info("Updated startup confirmed: from=%s to=%s", args.updated_from, __version__)
            QTimer.singleShot(
                1200,
                lambda: window.show_toast(
                    "更新完成",
                    f"已更新到 ChronoGlass {__version__}",
                    "success",
                    duration=4200,
                ),
            )
        except Exception:
            logger.exception("Could not write update startup marker")
    if args.update_rollback:
        result = updater.read_last_result(install) or {}
        try:
            updater.clear_pending(install)
        except Exception:
            pass
        message = str(result.get("message") or "新版本未正常启动")
        logger.error("Update rolled back: %s", result)
        QTimer.singleShot(
            1200,
            lambda: window.show_toast(
                "更新失败，已回滚",
                f"已恢复旧版本。{message}",
                "danger",
                duration=5000,
            ),
        )
        QTimer.singleShot(
            1400,
            lambda: window._notify(
                "ChronoGlass 更新失败",
                f"已自动回滚到 {__version__}。{message}",
                "danger",
            ),
        )

    def _run_update_test_apply() -> None:
        try:
            check = updater.check_for_update(config, __version__)
            if not check.available or check.release is None:
                logger.error("UPDATE TEST: no update: %s", check.message)
                app.exit(2)
                return
            release = check.release
            logger.info("UPDATE TEST: downloading %s %s", release.version, release.asset.name)
            downloads = updater.updates_dir(install) / "downloads"
            downloaded = updater.download_release(release, downloads)
            logger.info("UPDATE TEST: downloaded sha256=%s size=%s", downloaded.sha256, downloaded.size)
            staging = updater.stage_update(downloaded.path, install, version=release.version)
            logger.info("UPDATE TEST: staged %s", staging)
            script = updater.prepare_updater(install, staging, __version__, release.version)
            logger.info("UPDATE TEST: helper %s", script)
            window._quitting = True
            updater.launch_updater(script, install, parent_pid=os.getpid())
            app.quit()
        except Exception:
            logger.exception("UPDATE TEST failed")
            app.exit(2)

    if args.update_test_apply:
        logger.info("UPDATE TEST: armed")
        QTimer.singleShot(1500, _run_update_test_apply)

    exec_result = 1
    try:
        exec_result = app.exec()
    finally:
        instance.close()
        logger.info("ChronoGlass exited with code %s", exec_result)
    return int(exec_result)


if __name__ == "__main__":
    raise SystemExit(main())
