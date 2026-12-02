"""Live P1 check: scheduler triggers the built-in player with a playlist."""
from __future__ import annotations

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
    tmp = Path(tempfile.mkdtemp(prefix="chronoglass_p1_live_"))
    data = tmp / "data"
    logs = tmp / "logs"
    wav = ROOT / "acceptance" / "P0-B 测试音频.wav"
    video = ROOT / "acceptance" / "P0-B测试视频.mp4"
    now = datetime.now().replace(microsecond=0)
    at = (now + timedelta(seconds=6)).time()
    config = AppConfig(
        tasks=[
            Task(
                name="P1 实机内置播放",
                path=str(wav),
                files=[str(wav), str(video)],
                at=at,
                repeat="once",
                grace_seconds=120,
                start_date=date.today(),
                end_date=date.today(),
                weekdays={date.today().weekday()},
                open_method="builtin",
                initial_volume=20,
                fade_in_seconds=0,
                playlist_interval_seconds=1,
                mute_system=False,
                prevent_screensaver=False,
                notify_on_complete=True,
            )
        ]
    )
    ConfigStore(data).save(config, reason="live builtin seed")
    env = os.environ.copy()
    env["CHRONOGLASS_DATA_DIR"] = str(data)
    env["CHRONOGLASS_LOG_DIR"] = str(logs)
    env["CHRONOGLASS_INSTANCE_KEY"] = f"test-{tmp.name}"
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    proc = subprocess.Popen(
        [str(pythonw), "main.py"],
        cwd=str(ROOT),
        env=env,
        creationflags=CREATE_NO_WINDOW,
    )
    try:
        time.sleep(14)
        log_path = logs / "chronoglass.log"
        text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
        checks = {
            "scheduler_started": "Scheduler started" in text,
            "builtin_started": "BUILTIN TASK START" in text,
            "track1": "BUILTIN TRACK index=1/2" in text,
            "track2": "BUILTIN TRACK index=2/2" in text,
            "finished": "PLAYBACK FINISH" in text,
            "completed": "completed=True" in text,
            "alive": proc.poll() is None,
        }
        out = ROOT / "docs" / "p1_live_builtin.log"
        out.write_text(
            "ChronoGlass P1 live built-in playback\n"
            f"timestamp: {datetime.now().isoformat(timespec='seconds')}\n"
            f"task_time: {at}\n"
            + "\n".join(f"{key}: {value}" for key, value in checks.items())
            + "\n\n--- app log tail ---\n"
            + "\n".join(text.splitlines()[-40:]),
            encoding="utf-8",
        )
        for key, value in checks.items():
            print(f"{key}={value}")
        print(f"report={out}")
        return 0 if all(checks.values()) else 1
    finally:
        if proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        time.sleep(0.5)


if __name__ == "__main__":
    raise SystemExit(main())
