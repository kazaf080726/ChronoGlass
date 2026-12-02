"""Live P0-B check: the real scheduler launches a real file via ShellExecute.

A tiny .cmd test file writes a marker when Windows runs it through its default
association. This proves the actual OS launch path without depending on a
particular Notepad/Office installation.
"""
from __future__ import annotations

import ctypes
import os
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


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="chronoglass_live_"))
    data = tmp / "data"
    logs = tmp / "logs"
    marker = tmp / "opened-marker.txt"
    test_cmd = tmp / "ChronoGlass P0-B open test.cmd"
    test_cmd.write_text(
        "@echo off\r\n"
        f'echo P0B-DEFAULT-PROGRAM-OPENED > "{marker}"\r\n',
        encoding="utf-8-sig",
    )
    now = datetime.now().replace(microsecond=0)
    at = (now + timedelta(seconds=7)).time()
    missing_path = tmp / "不存在的验收媒体.mp4"
    config = AppConfig(
        tasks=[
            Task(
                name="P0-B 默认程序实机打开",
                path=str(test_cmd),
                at=at,
                repeat="once",
                advance_seconds=0,
                grace_seconds=120,
                start_date=date.today(),
                end_date=date.today(),
                weekdays={date.today().weekday()},
            ),
            Task(
                name="P0-B 触发前文件缺失",
                path=str(missing_path),
                at=at,
                repeat="once",
                advance_seconds=0,
                grace_seconds=120,
                start_date=date.today(),
                end_date=date.today(),
                weekdays={date.today().weekday()},
            ),
        ]
    )
    store = ConfigStore(data)
    store.save(config, reason="live acceptance seed")

    env = os.environ.copy()
    env["CHRONOGLASS_DATA_DIR"] = str(data)
    env["CHRONOGLASS_LOG_DIR"] = str(logs)
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    proc = subprocess.Popen(
        [str(pythonw), "main.py"],
        cwd=str(ROOT),
        env=env,
        creationflags=CREATE_NO_WINDOW,
    )
    try:
        time.sleep(2)
        print(f"app pid={proc.pid} marker_before={marker.exists()}", flush=True)
        deadline = time.time() + 15
        while time.time() < deadline and not marker.exists():
            time.sleep(0.25)
        time.sleep(0.5)
        log_path = logs / "chronoglass.log"
        log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
        print(f"marker_after={marker.exists()}", flush=True)
        print(f"log_has_opened={'result=opened' in log_text}", flush=True)
        print(f"log_has_missing={'result=missing_file' in log_text}", flush=True)
        print(f"process_alive={proc.poll() is None}", flush=True)
        out = ROOT / "docs" / "p0b_live_open.log"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            "ChronoGlass P0-B live default-program launch\n"
            f"timestamp: {datetime.now().isoformat(timespec='seconds')}\n"
            f"test_file: {test_cmd}\n"
            f"marker_path: {marker}\n"
            f"marker_created: {marker.exists()}\n"
            f"scheduler_opened_log: {'result=opened' in log_text}\n"
            f"scheduler_missing_file_log: {'result=missing_file' in log_text}\n"
            f"app_process_alive_after_trigger: {proc.poll() is None}\n\n"
            "--- app log tail ---\n"
            + "\n".join(log_text.splitlines()[-30:]),
            encoding="utf-8",
        )
        print(f"report={out}", flush=True)
        ok = marker.exists() and "result=opened" in log_text and "result=missing_file" in log_text
        return 0 if ok else 1
    finally:
        if proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        # The .cmd association may leave a short-lived cmd.exe; nothing to close.
        time.sleep(0.3)


if __name__ == "__main__":
    raise SystemExit(main())
