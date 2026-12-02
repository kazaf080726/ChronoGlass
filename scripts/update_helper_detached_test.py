"""Detached helper test: file-based waits, backup/copy, success marker, data keep."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chronoglass.core import updater

PASS: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASS.append(name)
        print(f"[PASS] {name} {detail}", flush=True)
    else:
        print(f"[FAIL] {name} {detail}", flush=True)
        raise AssertionError(name)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="chronoglass_update_helper_detached_"))
    install = tmp / "install"
    staging = install / "updates" / "staging-0.4.1"
    staging.mkdir(parents=True)
    (install / "data").mkdir()
    (install / "logs").mkdir()
    shutil.copy2(Path(r"C:\Windows\System32\whoami.exe"), install / "ChronoGlass.exe")
    old_hash = hashlib.sha256((install / "ChronoGlass.exe").read_bytes()).hexdigest()
    (install / "data" / "preserve.txt").write_text("DATA", encoding="utf-8")
    (install / "logs" / "old.log").write_text("LOG", encoding="utf-8")
    # Compile a long-lived fake app so the helper's process check can wait for
    # the simulated startup marker.
    source = tmp / "fake_app.cs"
    source.write_text(
        "using System; using System.Threading; "
        "class P { static void Main(string[] args) { Thread.Sleep(20000); } }",
        encoding="utf-8",
    )
    csc = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
    subprocess.run(
        [str(csc), "/nologo", "/target:winexe", f"/out:{staging / 'ChronoGlass.exe'}", str(source)],
        check=True,
        capture_output=True,
    )
    # A real process that lives long enough for the helper's parent wait.
    old = subprocess.Popen(
        ["powershell", "-NoProfile", "-Command", "Start-Sleep -Seconds 4"],
        creationflags=0x08000000,
    )
    script = updater.prepare_updater(install, staging, "0.4.0", "0.4.1")
    text = script.read_text(encoding="utf-8").replace(
        f'set "OLD_PID={os.getpid()}"', f'set "OLD_PID={old.pid}"'
    )
    script.write_text(text, encoding="utf-8", newline="")

    def write_marker() -> None:
        time.sleep(7)
        (install / "updates" / "startup_ok.json").write_text('{"version":"0.4.1"}', encoding="utf-8")

    threading.Thread(target=write_marker, daemon=True).start()
    helper = subprocess.Popen(
        [os.environ["COMSPEC"], "/d", "/c", str(script)],
        cwd=str(install),
        creationflags=0x08000000 | 0x00000008 | 0x00000200,
    )
    deadline = time.time() + 40
    result = None
    while time.time() < deadline:
        time.sleep(0.5)
        result = updater.read_last_result(install)
        if result is not None:
            break
        if helper.poll() is not None and result is None:
            break
    old.wait(timeout=10)
    check("helper 退出", helper.poll() is not None, helper.returncode)
    check("结果 success", result is not None and result.get("status") == "success", result)
    check("data 保留", (install / "data" / "preserve.txt").read_text(encoding="utf-8") == "DATA")
    check("logs 保留", (install / "logs" / "old.log").read_text(encoding="utf-8") == "LOG")
    check("备份存在", (install / "updates" / "backup-0.4.0").is_dir())
    check("exe 已更新", hashlib.sha256((install / "ChronoGlass.exe").read_bytes()).hexdigest() != old_hash)
    out = ROOT / "docs" / "update_helper_detached_test.log"
    out.write_text(
        "ChronoGlass detached helper test\n"
        f"result: {len(PASS)} passed\n"
        f"last_result: {result}\n"
        f"updater_log:\n"
        + (install / "updates" / "updater.log").read_text(encoding="utf-8", errors="replace"),
        encoding="utf-8",
    )
    print(f"RESULT: {len(PASS)} passed", flush=True)
    print(f"report={out}", flush=True)
    if helper.poll() is None:
        helper.kill()
    for proc in psutil.process_iter(["pid", "exe"]):
        try:
            if proc.info.get("exe") and Path(proc.info["exe"]).resolve() == (install / "ChronoGlass.exe").resolve():
                proc.kill()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
