"""Exercise the .cmd update helper's rollback path with fake executables."""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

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
    tmp = Path(tempfile.mkdtemp(prefix="chronoglass_update_rollback_"))
    install = tmp / "install"
    staging = install / "updates" / "staging-0.3.1"
    staging.mkdir(parents=True)
    (install / "data").mkdir()
    (install / "logs").mkdir()
    old_exe = shutil.copy2(Path(r"C:\Windows\System32\whoami.exe"), install / "ChronoGlass.exe")
    old_hash = hashlib.sha256((install / "ChronoGlass.exe").read_bytes()).hexdigest()
    (install / "data" / "config.json").write_text("PRESERVE-DATA", encoding="utf-8")
    (install / "logs" / "old.log").write_text("PRESERVE-LOG", encoding="utf-8")
    # The new "exe" exits immediately and never writes a startup marker.
    shutil.copy2(Path(r"C:\Windows\System32\whoami.exe"), staging / "ChronoGlass.exe")
    (staging / "new-file.txt").write_text("new", encoding="utf-8")
    script = updater.prepare_updater(install, staging, "0.3.0", "0.3.1")
    text = script.read_text(encoding="utf-8")
    text = text.replace(f'set "OLD_PID={__import__("os").getpid()}"', 'set "OLD_PID=999999"')
    script.write_text(text, encoding="utf-8", newline="")
    completed = subprocess.run(
        [str(Path(r"C:\Windows\System32\cmd.exe")), "/d", "/c", str(script)],
        cwd=str(install),
        capture_output=True,
        text=True,
        timeout=60,
    )
    result = updater.read_last_result(install)
    check("更新器执行", completed.returncode in (0, 1), completed.returncode)
    check("结果文件存在", result is not None, result)
    check("回滚结果", result and result.get("status") == "failed", result)
    check("回滚 exe 恢复", hashlib.sha256((install / "ChronoGlass.exe").read_bytes()).hexdigest() == old_hash)
    check("data 保留", (install / "data" / "config.json").read_text(encoding="utf-8") == "PRESERVE-DATA")
    check("logs 保留", (install / "logs" / "old.log").read_text(encoding="utf-8") == "PRESERVE-LOG")
    check("备份存在", (install / "updates" / "backup-0.3.0").is_dir())
    check("更新器日志", (install / "updates" / "updater.log").is_file())
    out = ROOT / "docs" / "update_rollback_test.log"
    out.write_text(
        "ChronoGlass update helper rollback test\n"
        f"result: {len(PASS)} passed\n"
        f"helper_exit: {completed.returncode}\n"
        f"last_result: {result}\n"
        f"updater_log:\n"
        + (install / "updates" / "updater.log").read_text(encoding="utf-8", errors="replace"),
        encoding="utf-8",
    )
    print(f"RESULT: {len(PASS)} passed", flush=True)
    print(f"report={out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
