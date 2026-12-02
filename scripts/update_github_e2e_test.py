"""Real GitHub Releases E2E: packaged 0.4.0 updates from a public GitHub release."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psutil
from win32gui import EnumWindows, GetWindowText, IsWindowVisible
from win32process import GetWindowThreadProcessId

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chronoglass.core.config_store import ConfigStore
from chronoglass.core.models import AppConfig

PASS: list[str] = []
FAIL: list[str] = []
CREATE_NO_WINDOW = 0x08000000


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(name)
    print(("[PASS] " if condition else "[FAIL] ") + name + (" " + str(detail) if detail else ""), flush=True)


def visible_titles(pid: int) -> list[str]:
    titles: list[str] = []

    def callback(hwnd, _):
        if IsWindowVisible(hwnd):
            _thread, window_pid = GetWindowThreadProcessId(hwnd)
            if window_pid == pid:
                text = GetWindowText(hwnd)
                if text:
                    titles.append(text)
        return True

    EnumWindows(callback, None)
    return titles


def process_for_exe(exe: Path) -> psutil.Process | None:
    for proc in psutil.process_iter(["pid", "name", "exe"]):
        try:
            if proc.info.get("exe") and Path(proc.info["exe"]).resolve() == exe.resolve():
                return proc
        except (psutil.Error, OSError):
            continue
    return None


def stop_process(proc: psutil.Process | None) -> None:
    if proc is None:
        return
    try:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    except Exception:
        pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default=str(ROOT / "packaging" / "update_e2e" / "base-0.4.0"))
    parser.add_argument("--repo", default="kazaf080726/ChronoGlass")
    parser.add_argument("--base-version", default="0.4.1")
    parser.add_argument("--new-version", default="0.4.2")
    args = parser.parse_args()
    base_dist = Path(args.base)
    tmp = Path(tempfile.mkdtemp(prefix="chronoglass_github_update_"))
    install = tmp / "install"
    shutil.copytree(base_dist, install)
    exe = install / "ChronoGlass.exe"
    old_hash = hashlib.sha256(exe.read_bytes()).hexdigest()
    store = ConfigStore(install / "data")
    store.save(
        AppConfig(
            update_repo=args.repo,
            update_feed_url="",
            update_auto_check=False,
            autostart=False,
            hotkeys_enabled=False,
        ),
        reason="github e2e seed",
    )
    (install / "data" / "preserve-marker.json").write_text(
        json.dumps({"preserve": True, "source": "github"}), encoding="utf-8"
    )
    (install / "logs").mkdir(parents=True, exist_ok=True)
    (install / "logs" / "old-marker.log").write_text("PRESERVE-OLD-LOG", encoding="utf-8")

    # Only stop processes belonging to this test; the installed final app is
    # stopped separately by the operator before this run when needed.
    env = os.environ.copy()
    env["CHRONOGLASS_INSTANCE_KEY"] = f"github-e2e-{tmp.name}"
    proc = subprocess.Popen(
        [str(exe), "--update-test-apply"],
        cwd=str(install),
        env=env,
        creationflags=CREATE_NO_WINDOW,
    )
    deadline = time.time() + 300
    final_log = ""
    seen: psutil.Process | None = None
    result = None
    while time.time() < deadline:
        time.sleep(0.5)
        logs = install / "logs" / "chronoglass.log"
        if logs.exists():
            final_log = logs.read_text(encoding="utf-8", errors="replace")
        seen = process_for_exe(exe)
        result_file = install / "updates" / "last_result.json"
        if "UPDATE TEST failed" in final_log:
            break
        if seen is not None and seen.pid != proc.pid and result_file.exists():
            break
        if proc.poll() is not None and result_file.exists() and seen is not None:
            break
    time.sleep(2)
    logs = install / "logs" / "chronoglass.log"
    final_log = logs.read_text(encoding="utf-8", errors="replace") if logs.exists() else final_log
    result_file = install / "updates" / "last_result.json"
    if result_file.exists():
        raw = result_file.read_bytes()
        try:
            result = json.loads(raw.decode("utf-8"))
        except UnicodeDecodeError:
            result = json.loads(raw.decode("mbcs"))
    titles = visible_titles(seen.pid) if seen is not None else []
    check("更新器结果存在", result is not None, result)
    check("更新结果 success", result is not None and result.get("status") == "success", result)
    check("更新后有进程", seen is not None, seen.pid if seen else None)
    check("更新后有窗口", any("ChronoGlass" in title for title in titles), titles)
    check(f"已到 {args.new_version}", f"Starting ChronoGlass {args.new_version}" in final_log and "Updated startup confirmed" in final_log)
    check("startup marker", (install / "updates" / "startup_ok.json").exists())
    check("data 保留", (install / "data" / "preserve-marker.json").is_file())
    check("logs 保留", (install / "logs" / "old-marker.log").read_text(encoding="utf-8") == "PRESERVE-OLD-LOG")
    reloaded = ConfigStore(install / "data").load()
    check("配置保留更新源", reloaded.update_repo == args.repo)
    check("备份存在", any((install / "updates").glob(f"backup-{args.base_version}")))
    check("exe 已更新", hashlib.sha256(exe.read_bytes()).hexdigest() != old_hash)
    if seen is not None:
        stop_process(seen)
    if proc.poll() is None:
        stop_process(psutil.Process(proc.pid))
    out = ROOT / "docs" / "update_github_e2e_test.log"
    out.write_text(
        "ChronoGlass real GitHub Releases E2E\n"
        f"repo: {args.repo}\n"
        f"install: {install}\n"
        f"result: {result}\n"
        f"window_titles: {titles}\n"
        f"passed: {len(PASS)} failed: {len(FAIL)}\n\n"
        + "\n".join("[PASS] " + name for name in PASS)
        + "\n"
        + "\n".join("[FAIL] " + name for name in FAIL)
        + "\n\n--- log tail ---\n"
        + "\n".join(final_log.splitlines()[-80:]),
        encoding="utf-8",
    )
    print(f"RESULT: {len(PASS)} passed, {len(FAIL)} failed", flush=True)
    print(f"report={out}", flush=True)
    print(f"install={install}", flush=True)
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
