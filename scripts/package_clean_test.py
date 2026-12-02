"""Clean-directory acceptance test for the Nuitka standalone build.

The app is launched with a sanitized PATH (no Python), from a copied dist
folder.  A local WAV+MP4 playlist verifies QtMultimedia, pycaw, WinRT toast and
portable data/log paths.
"""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chronoglass.core.config_store import ConfigStore
from chronoglass.core.models import AppConfig, Task

CREATE_NO_WINDOW = 0x08000000


def visible_titles(pid: int) -> list[str]:
    titles: list[str] = []
    try:
        import win32gui
        import win32process

        def callback(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd):
                return True
            _thread, window_pid = win32process.GetWindowThreadProcessId(hwnd)
            if window_pid == pid:
                text = win32gui.GetWindowText(hwnd)
                if text:
                    titles.append(text)
            return True

        win32gui.EnumWindows(callback, None)
    except Exception as exc:
        print(f"window enumeration failed: {exc}", flush=True)
    return titles


def main() -> int:
    dist = ROOT / "build" / "ChronoGlass.dist"
    exe = dist / "ChronoGlass.exe"
    if not exe.is_file():
        print(f"missing packaged exe: {exe}", flush=True)
        return 1
    clean = Path(tempfile.mkdtemp(prefix="chronoglass_package_clean_"))
    print(f"clean_dir={clean}", flush=True)
    shutil.copytree(dist, clean, dirs_exist_ok=True)
    shutil.copy2(ROOT / "acceptance" / "P0-B 测试音频.wav", clean / "test-audio.wav")
    shutil.copy2(ROOT / "acceptance" / "P0-B测试视频.mp4", clean / "test-video.mp4")
    wav = clean / "test-audio.wav"
    video = clean / "test-video.mp4"
    now = datetime.now().replace(microsecond=0)
    config = AppConfig(
        hotkeys_enabled=False,
        autostart=False,
        tasks=[
            Task(
                name="打包版干净目录验收",
                path=str(wav),
                files=[str(wav), str(video)],
                at=(now + timedelta(seconds=8)).time(),
                repeat="once",
                grace_seconds=120,
                start_date=date.today(),
                end_date=date.today(),
                weekdays={date.today().weekday()},
                open_method="builtin",
                initial_volume=20,
                playlist_interval_seconds=1,
                mute_system=True,
                prevent_screensaver=True,
                restore_audio=True,
                notify_on_complete=True,
            )
        ],
    )
    ConfigStore(clean / "data").save(config, reason="package clean test seed")
    env = os.environ.copy()
    env["PATH"] = r"C:\Windows\System32;C:\Windows"
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    env["CHRONOGLASS_INSTANCE_KEY"] = f"package-clean-{clean.name}"
    proc = subprocess.Popen(
        [str(clean / "ChronoGlass.exe")],
        cwd=str(clean),
        env=env,
        creationflags=CREATE_NO_WINDOW,
    )
    checks: dict[str, object] = {}
    try:
        deadline = time.time() + 8
        titles: list[str] = []
        while time.time() < deadline:
            titles = visible_titles(proc.pid)
            if proc.poll() is not None or any("ChronoGlass" in title for title in titles):
                break
            time.sleep(0.35)
        checks["app_process_alive"] = proc.poll() is None
        checks["window_visible"] = any("ChronoGlass" in title for title in titles)
        checks["window_titles"] = titles
        checks["no_python_descendant"] = not any(
            child.name().lower().startswith("python") for child in _children(proc.pid)
        )
        time.sleep(20)
        log = clean / "logs" / "chronoglass.log"
        text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
        checks["data_next_to_exe"] = (clean / "data" / "config.json").is_file()
        checks["log_next_to_exe"] = log.is_file()
        checks["builtin_started"] = "BUILTIN TASK START" in text
        checks["track1"] = "BUILTIN TRACK index=1/2" in text
        checks["track2"] = "BUILTIN TRACK index=2/2" in text
        checks["finished"] = "PLAYBACK FINISH" in text and "completed=True" in text
        checks["audio_mute_restored"] = "Restored audio sessions" in text
        checks["screensaver_released"] = "Screensaver/sleep inhibition released" in text
        checks["completion_notify"] = "播放完成" in text and "NOTIFY [success]" in text
        checks["process_alive_after_playback"] = proc.poll() is None
        out = ROOT / "docs" / "packaging_clean_test.log"
        out.write_text(
            "ChronoGlass packaged clean-directory test\n"
            f"timestamp: {datetime.now().isoformat(timespec='seconds')}\n"
            f"dist: {dist}\nclean_dir: {clean}\nexe: {clean / 'ChronoGlass.exe'}\n"
            + "\n".join(f"{key}: {value}" for key, value in checks.items())
            + "\n\n--- app log tail ---\n"
            + "\n".join(text.splitlines()[-50:]),
            encoding="utf-8",
        )
        for key, value in checks.items():
            print(f"{key}={value}", flush=True)
        print(f"report={out}", flush=True)
        ok_keys = [
            "app_process_alive",
            "window_visible",
            "no_python_descendant",
            "data_next_to_exe",
            "log_next_to_exe",
            "builtin_started",
            "track1",
            "track2",
            "finished",
            "audio_mute_restored",
            "screensaver_released",
            "completion_notify",
            "process_alive_after_playback",
        ]
        return 0 if all(checks.get(key) for key in ok_keys) else 1
    finally:
        if proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        time.sleep(0.5)


def _children(pid: int):
    try:
        import psutil

        return psutil.Process(pid).children(recursive=True)
    except Exception:
        return []


if __name__ == "__main__":
    raise SystemExit(main())
