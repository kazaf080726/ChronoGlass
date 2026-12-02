"""Dual autostart registration: HKCU Run + Startup folder shortcut.

Shortcut creation is deliberately done in a short-lived PowerShell process.
Doing WScript.Shell COM work inside the Qt process proved fragile during
automation (an access violation), and a separate process keeps the tray app
isolated from shell COM failures.  If shortcut creation fails, the result is
reported and the caller rolls both entries back.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)
APP_RUN_NAME = "ChronoGlass"
SHORTCUT_NAME = "ChronoGlass.lnk"
CREATE_NO_WINDOW = 0x08000000


@dataclass(frozen=True)
class LaunchSpec:
    runtime: Path
    arguments: str
    working_dir: Path
    command: str


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def is_compiled() -> bool:
    if getattr(sys, "frozen", False) or "__compiled__" in globals():
        return True
    executable = Path(sys.executable).name.lower()
    return not (executable.startswith("python") or executable.startswith("pythonw"))


def _packaged_executable() -> Path | None:
    """Find the actual .exe in a Nuitka/PyInstaller build.

    Nuitka can expose a build-time ``sys.executable`` (sometimes a sibling
    ``python.exe`` path) even though the deployed runtime is ``ChronoGlass.exe``.
    Prefer argv[0]/__main__.__file__/sibling exe candidates and only accept an
    existing non-python .exe.
    """
    if not (getattr(sys, "frozen", False) or "__compiled__" in globals() or is_compiled()):
        return None
    candidates: list[Path] = []
    if sys.argv and sys.argv[0]:
        candidates.append(Path(sys.argv[0]))
    candidates.append(Path(sys.executable))
    main_module = sys.modules.get("__main__")
    main_file = getattr(main_module, "__file__", None)
    if main_file:
        candidates.append(Path(main_file))
    # Last-resort sibling names used by this product.
    for base in list(candidates):
        try:
            candidates.append(base.resolve().with_name(f"{APP_RUN_NAME}.exe"))
        except Exception:
            pass
    seen: set[str] = set()
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except Exception:
            continue
        key = str(resolved).casefold()
        if key in seen:
            continue
        seen.add(key)
        name = resolved.name.lower()
        if (
            resolved.suffix.lower() == ".exe"
            and resolved.is_file()
            and not name.startswith("python")
            and not name.startswith("pythonw")
        ):
            logger.info(
                "Packaged executable resolved: argv0=%r sys.executable=%r main_file=%r -> %s",
                sys.argv[0] if sys.argv else None,
                sys.executable,
                main_file,
                resolved,
            )
            return resolved
    logger.warning(
        "Could not resolve packaged executable: argv0=%r sys.executable=%r main_file=%r",
        sys.argv[0] if sys.argv else None,
        sys.executable,
        main_file,
    )
    return None


def get_launch_spec() -> LaunchSpec:
    packaged = _packaged_executable()
    if packaged is not None:
        return LaunchSpec(
            packaged,
            "--autostart",
            packaged.parent,
            f'"{packaged}" --autostart',
        )
    exe = Path(sys.executable).resolve()
    if exe.name.lower().startswith("python"):
        script = _project_root() / "main.py"
        pythonw = exe.with_name("pythonw.exe")
        runtime = pythonw if pythonw.exists() else exe
        arguments = f'"{script}" --autostart'
        working_dir = script.parent
        return LaunchSpec(runtime, arguments, working_dir, f'"{runtime}" {arguments}')
    working_dir = exe.parent
    return LaunchSpec(exe, "--autostart", working_dir, f'"{exe}" --autostart')


def startup_shortcut_path() -> Path:
    appdata = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    return appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / SHORTCUT_NAME


def _read_run_value(value_name: str) -> str | None:
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_QUERY_VALUE,
        ) as key:
            value, _ = winreg.QueryValueEx(key, value_name)
            return str(value)
    except FileNotFoundError:
        return None


def _write_run_value(value_name: str, command: str) -> None:
    import winreg

    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Run",
        0,
        winreg.KEY_SET_VALUE,
    ) as key:
        winreg.SetValueEx(key, value_name, 0, winreg.REG_SZ, command)


def _delete_run_value(value_name: str) -> None:
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.DeleteValue(key, value_name)
    except FileNotFoundError:
        pass
    except OSError:
        logger.exception("Could not delete autostart Run value")


def _ps_quote(value: object) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def _run_powershell_script(script_text: str, *, timeout: int = 20) -> subprocess.CompletedProcess:
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    with tempfile.NamedTemporaryFile("w", suffix=".ps1", delete=False, encoding="utf-8-sig") as handle:
        handle.write(script_text)
        script_path = Path(handle.name)
    try:
        return subprocess.run(
            [
                str(powershell),
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script_path),
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=CREATE_NO_WINDOW,
        )
    finally:
        try:
            script_path.unlink(missing_ok=True)
        except OSError:
            pass


def _create_shortcut(path: Path, spec: LaunchSpec) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    script = f"""
$ErrorActionPreference = 'Stop'
$ws = New-Object -ComObject WScript.Shell
$s = $ws.CreateShortcut({_ps_quote(path)})
$s.TargetPath = {_ps_quote(spec.runtime)}
$s.Arguments = {_ps_quote(spec.arguments)}
$s.WorkingDirectory = {_ps_quote(spec.working_dir)}
$s.IconLocation = {_ps_quote(str(spec.runtime) + ',0')}
$s.Description = 'ChronoGlass scheduled player'
$s.Save()
Write-Output 'OK'
"""
    completed = _run_powershell_script(script)
    if completed.returncode != 0 or not path.exists():
        raise RuntimeError(
            "启动文件夹快捷方式创建失败: "
            + (completed.stderr or completed.stdout or "unknown PowerShell error")
        )


def _delete_shortcut(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.exception("Could not remove autostart shortcut: %s", path)


def _shortcut_target(path: Path) -> tuple[str, str] | None:
    if not path.exists():
        return None
    script = f"""
$ErrorActionPreference = 'Stop'
$ws = New-Object -ComObject WScript.Shell
$s = $ws.CreateShortcut({_ps_quote(path)})
Write-Output $s.TargetPath
Write-Output $s.Arguments
"""
    completed = _run_powershell_script(script)
    if completed.returncode != 0:
        logger.warning("Could not read shortcut target: %s", completed.stderr)
        return None
    lines = [line.strip() for line in completed.stdout.splitlines() if line.strip()]
    if len(lines) >= 2:
        return lines[0], lines[1]
    return None


@dataclass
class AutostartResult:
    registry_ok: bool = False
    shortcut_ok: bool = False
    command: str = ""
    shortcut_path: str = ""
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.registry_ok and self.shortcut_ok


def enable_autostart(
    *,
    value_name: str = APP_RUN_NAME,
    shortcut_path: Path | None = None,
    spec: LaunchSpec | None = None,
) -> AutostartResult:
    spec = spec or get_launch_spec()
    path = shortcut_path or startup_shortcut_path()
    result = AutostartResult(command=spec.command, shortcut_path=str(path))
    try:
        _write_run_value(value_name, spec.command)
        result.registry_ok = True
    except Exception as exc:
        logger.exception("Could not write HKCU Run autostart")
        result.error = str(exc)
    try:
        _create_shortcut(path, spec)
        result.shortcut_ok = True
    except Exception as exc:
        logger.exception("Could not create Startup shortcut")
        if not result.error:
            result.error = str(exc)
    logger.info(
        "Autostart enable: registry=%s shortcut=%s command=%s",
        result.registry_ok,
        result.shortcut_ok,
        spec.command,
    )
    return result


def disable_autostart(
    *,
    value_name: str = APP_RUN_NAME,
    shortcut_path: Path | None = None,
) -> AutostartResult:
    path = shortcut_path or startup_shortcut_path()
    result = AutostartResult(shortcut_path=str(path))
    try:
        _delete_run_value(value_name)
        result.registry_ok = True
    except Exception as exc:
        result.error = str(exc)
    try:
        _delete_shortcut(path)
        result.shortcut_ok = True
    except Exception as exc:
        if not result.error:
            result.error = str(exc)
    logger.info("Autostart disable: registry=%s shortcut=%s", result.registry_ok, result.shortcut_ok)
    return result


def autostart_details(
    *,
    value_name: str = APP_RUN_NAME,
    shortcut_path: Path | None = None,
) -> dict[str, object]:
    path = shortcut_path or startup_shortcut_path()
    command = _read_run_value(value_name)
    shortcut = _shortcut_target(path)
    return {
        "registry_command": command,
        "registry_ok": bool(command),
        "shortcut_path": str(path),
        "shortcut_exists": path.exists(),
        "shortcut_target": shortcut[0] if shortcut else "",
        "shortcut_arguments": shortcut[1] if shortcut else "",
        "ok": bool(command) and path.exists(),
        "expected": get_launch_spec().command,
    }


def is_autostart_enabled(
    *,
    value_name: str = APP_RUN_NAME,
    shortcut_path: Path | None = None,
) -> bool:
    details = autostart_details(value_name=value_name, shortcut_path=shortcut_path)
    return bool(details["ok"])
