"""End-to-end update/rollback test using local mock GitHub Releases.

Requires two already-built standalone dist folders:
  --base 0.4.0 package (contains --update-test-apply)
  --update 0.4.1 package
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chronoglass.core.config_store import ConfigStore
from chronoglass.core.models import AppConfig
sys.path.insert(0, str(ROOT / "scripts"))
from mock_update_server import serve
from win32gui import EnumWindows, GetWindowText, IsWindowVisible
from win32process import GetWindowThreadProcessId

PASS: list[str] = []
FAIL: list[str] = []
CREATE_NO_WINDOW = 0x08000000


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(name)
    print(("[PASS] " if condition else "[FAIL] ") + name + (" " + str(detail) if detail else ""), flush=True)


def build_zip(update_dist: Path, output: Path, *, bad_exe: bool = False) -> None:
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
        for path in sorted(update_dist.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(update_dist)
            if rel.parts and rel.parts[0].lower() in {"data", "logs", "updates"}:
                continue
            if bad_exe and rel.as_posix().lower() == "chronoglass.exe":
                # A valid PE that exits immediately: exercises the helper's
                # "new version did not come up" rollback without a Windows
                # invalid-image dialog.
                archive.write(Path(r"C:\Windows\System32\whoami.exe"), rel.as_posix())
            else:
                archive.write(path, rel.as_posix())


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


def run_scenario(
    base_dist: Path,
    update_dist: Path,
    *,
    base_version: str,
    new_version: str,
    bad_exe: bool,
) -> bool:
    label = "rollback" if bad_exe else "success"
    tmp = Path(tempfile.mkdtemp(prefix=f"chronoglass_update_{label}_"))
    install = tmp / "install"
    shutil.copytree(base_dist, install)
    exe = install / "ChronoGlass.exe"
    old_exe_hash = hashlib.sha256(exe.read_bytes()).hexdigest()
    asset = tmp / f"ChronoGlass-{new_version}-win64.zip"
    build_zip(update_dist, asset, bad_exe=bad_exe)
    server, state = serve(asset, new_version, f"Mock {label} update.", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        feed = f"http://127.0.0.1:{state.port}/releases/latest"
        store = ConfigStore(install / "data")
        store.save(
            AppConfig(update_feed_url=feed, update_auto_check=False, autostart=False, hotkeys_enabled=False),
            reason="e2e update seed",
        )
        (install / "data" / "preserve-marker.json").write_text(
            json.dumps({"preserve": True, "label": label}), encoding="utf-8"
        )
        (install / "logs").mkdir(parents=True, exist_ok=True)
        (install / "logs" / "old-marker.log").write_text("PRESERVE-OLD-LOG", encoding="utf-8")
        env = os.environ.copy()
        env["CHRONOGLASS_INSTANCE_KEY"] = f"update-e2e-{label}-{tmp.name}"
        proc = subprocess.Popen(
            [str(exe), "--update-test-apply"],
            cwd=str(install),
            env=env,
            creationflags=CREATE_NO_WINDOW,
        )
        deadline = time.time() + 240
        final_log = ""
        seen = None
        while time.time() < deadline:
            time.sleep(0.5)
            logs = install / "logs" / "chronoglass.log"
            if logs.exists():
                final_log = logs.read_text(encoding="utf-8", errors="replace")
            seen = process_for_exe(exe)
            result_file = install / "updates" / "last_result.json"
            if "UPDATE TEST failed" in final_log:
                break
            if seen is not None and seen.pid != proc.pid:
                if bad_exe and result_file.exists():
                    break
                if (not bad_exe) and (install / "updates" / "startup_ok.json").exists() and result_file.exists():
                    break
            if proc.poll() is not None and result_file.exists() and seen is not None:
                break
        time.sleep(1.5)
        logs_path = install / "logs" / "chronoglass.log"
        final_log = logs_path.read_text(encoding="utf-8", errors="replace") if logs_path.exists() else final_log
        result_file = install / "updates" / "last_result.json"
        result = None
        if result_file.exists():
            raw = result_file.read_bytes()
            try:
                result = json.loads(raw.decode("utf-8"))
            except UnicodeDecodeError:
                result = json.loads(raw.decode("mbcs"))
        check(f"{label} 更新器结果存在", result is not None, result)
        if bad_exe:
            check(f"{label} 回滚结果 failed", result is not None and result.get("status") == "failed", result)
        else:
            check(f"{label} 更新结果 success", result is not None and result.get("status") == "success", result)
        titles = visible_titles(seen.pid) if seen is not None else []
        check(f"{label} 更新后有进程", seen is not None, seen.pid if seen else None)
        check(f"{label} 更新后有窗口", any("ChronoGlass" in title for title in titles), titles)
        if bad_exe:
            check(f"{label} 回滚到 {base_version}", f"Starting ChronoGlass {base_version}" in final_log and "Update rolled back" in final_log)
            check(f"{label} 回滚 exe 恢复", hashlib.sha256(exe.read_bytes()).hexdigest() == old_exe_hash)
        else:
            check(f"{label} 已到 {new_version}", f"Starting ChronoGlass {new_version}" in final_log and "Updated startup confirmed" in final_log)
            check(f"{label} startup marker", (install / "updates" / "startup_ok.json").exists())
        check(f"{label} data 保留", (install / "data" / "preserve-marker.json").is_file())
        check(f"{label} logs 保留", (install / "logs" / "old-marker.log").read_text(encoding="utf-8") == "PRESERVE-OLD-LOG")
        reloaded = ConfigStore(install / "data").load()
        check(f"{label} 配置保留更新源", reloaded.update_feed_url == feed)
        check(f"{label} 备份存在", any((install / "updates").glob(f"backup-{base_version}")))
        if seen is not None:
            stop_process(seen)
        stop_process(psutil.Process(proc.pid)) if proc.poll() is None else None
        out = ROOT / "docs" / f"update_e2e_{label}.log"
        out.write_text(
            f"ChronoGlass update e2e {label}\n"
            f"install: {install}\nfeed: {feed}\nresult: {result}\n"
            f"titles: {titles}\n\n--- log tail ---\n"
            + "\n".join(final_log.splitlines()[-60:]),
            encoding="utf-8",
        )
        print(f"{label}_install={install}\n{label}_report={out}", flush=True)
        return not any(name.startswith((label,)) for name in FAIL)
    finally:
        server.shutdown()
        server.server_close()
        try:
            for proc in psutil.process_iter(["pid", "exe"]):
                if proc.info.get("exe") and Path(proc.info["exe"]).resolve() == exe.resolve():
                    stop_process(proc)
        except Exception:
            pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--base-version", default="0.4.0")
    parser.add_argument("--update", required=True)
    parser.add_argument("--update-version", default="0.4.1")
    parser.add_argument("--rollback-base", required=True)
    parser.add_argument("--rollback-base-version", default="0.4.1")
    parser.add_argument("--rollback-version", default="0.4.2")
    args = parser.parse_args()
    base = Path(args.base)
    update = Path(args.update)
    rollback_base = Path(args.rollback_base)
    # Stop any packaged app first: the helper uses taskkill /IM on rollback.
    for proc in psutil.process_iter(["pid", "name", "exe"]):
        try:
            if proc.info.get("name", "").lower() == "chronoglass.exe":
                stop_process(proc)
        except Exception:
            pass
    run_scenario(
        base,
        update,
        base_version=args.base_version,
        new_version=args.update_version,
        bad_exe=False,
    )
    run_scenario(
        rollback_base,
        update,
        base_version=args.rollback_base_version,
        new_version=args.rollback_version,
        bad_exe=True,
    )
    out = ROOT / "docs" / "update_e2e_test.log"
    out.write_text(
        f"ChronoGlass update e2e\nresult: {len(PASS)} passed, {len(FAIL)} failed\n\n"
        + "\n".join("[PASS] " + name for name in PASS)
        + "\n"
        + "\n".join("[FAIL] " + name for name in FAIL),
        encoding="utf-8",
    )
    print(f"RESULT: {len(PASS)} passed, {len(FAIL)} failed", flush=True)
    print(f"report={out}", flush=True)
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
