"""GitHub Releases update engine and Windows .cmd apply helper.

The engine is deliberately UI-free: fetching, SHA256 verification, safe zip
staging and helper generation can be tested without Qt.  The running app uses a
short-lived .cmd helper because Windows cannot overwrite its own executable.
The helper preserves ``data/`` and ``logs/``, backs up the old application,
starts the new exe, waits for a startup marker, and rolls back if the new
version does not come up.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

GITHUB_API = "https://api.github.com"
USER_AGENT = "ChronoGlass-Updater/0.4"
MAX_DOWNLOAD_BYTES = 600 * 1024 * 1024
SIDECAR_SUFFIXES = (".sha256", ".sha256sum")
HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")

from ..version import UPDATE_REPO  # noqa: E402  (fixed public source)


class UpdateError(RuntimeError):
    pass


@dataclass(frozen=True)
class ReleaseAsset:
    name: str
    url: str
    size: int
    digest: str = ""


@dataclass(frozen=True)
class ReleaseInfo:
    version: str
    tag: str
    title: str
    notes: str
    published_at: str
    html_url: str
    asset: ReleaseAsset
    sha256: str
    source: str


@dataclass(frozen=True)
class UpdateCheck:
    available: bool
    current: str
    latest: str
    message: str
    release: ReleaseInfo | None = None


@dataclass
class DownloadResult:
    path: Path
    size: int
    sha256: str


@dataclass(frozen=True)
class PreparedUpdate:
    release: ReleaseInfo
    zip_path: Path
    staging: Path
    script: Path


def install_dir() -> Path:
    """Directory that contains ChronoGlass.exe (project root in dev)."""
    if getattr(sys, "frozen", False) or "__compiled__" in globals():
        return Path(sys.executable).resolve().parent
    name = Path(sys.executable).name.lower()
    if not name.startswith(("python", "pythonw")):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def updates_dir(install: Path | None = None) -> Path:
    target = (install or install_dir()) / "updates"
    target.mkdir(parents=True, exist_ok=True)
    return target


def can_self_update() -> bool:
    if not (getattr(sys, "frozen", False) or "__compiled__" in globals()):
        name = Path(sys.executable).name.lower()
        if name.startswith(("python", "pythonw")):
            return False
    return (install_dir() / "ChronoGlass.exe").is_file()


def parse_version(text: str) -> tuple[int, int, int]:
    value = str(text).strip()
    if value.lower().startswith("v"):
        value = value[1:]
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", value)
    if not match:
        raise UpdateError(f"无法解析版本号: {text}")
    return int(match.group(1)), int(match.group(2)), int(match.group(3) or 0)


def is_newer(latest: str, current: str) -> bool:
    try:
        return parse_version(latest) > parse_version(current)
    except UpdateError:
        return False


def _safe_version(text: str) -> bool:
    return bool(re.fullmatch(r"v?\d+\.\d+(?:\.\d+)?(?:[-+][A-Za-z0-9._-]+)?", str(text).strip()))


def _validate_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme == "https":
        return url
    if parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost", "::1"):
        return url
    raise UpdateError("更新下载地址必须使用 HTTPS（本机测试可使用回环 HTTP）")


def _headers(*, accept: str = "application/vnd.github+json") -> dict[str, str]:
    return {
        "User-Agent": USER_AGENT,
        "Accept": accept,
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _open_url(url: str, timeout: int = 20):
    _validate_url(url)
    request = urllib.request.Request(url, headers=_headers())
    return urllib.request.urlopen(request, timeout=timeout)


def fixed_repo() -> str:
    """Hard-coded public release repository shown read-only in the UI."""
    return UPDATE_REPO


def feed_url_for_config(config: object) -> str:
    # Development/test only: a local mock server can override the public source.
    # Nothing in the UI writes this environment variable.
    test_feed = str(os.environ.get("CHRONOGLASS_UPDATE_FEED_URL", "") or "").strip()
    if test_feed:
        return test_feed
    if bool(getattr(config, "update_include_prerelease", False)):
        return f"{GITHUB_API}/repos/{UPDATE_REPO}/releases?per_page=10"
    return f"{GITHUB_API}/repos/{UPDATE_REPO}/releases/latest"


def _fetch_json(url: str, timeout: int = 20) -> Any:
    try:
        with _open_url(url, timeout) as response:
            raw = response.read(4 * 1024 * 1024 + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UpdateError("更新源返回 404：仓库或 Release 不存在") from exc
        raise UpdateError(f"更新检查失败：HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise UpdateError(f"无法连接更新源：{exc.reason}") from exc
    if len(raw) > 4 * 1024 * 1024:
        raise UpdateError("更新检查响应过大")
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise UpdateError(f"更新源返回的不是合法 JSON：{exc}") from exc


def _fetch_text(url: str, timeout: int = 20, limit: int = 1024 * 1024) -> str:
    try:
        with _open_url(url, timeout, ) as response:
            data = response.read(limit + 1)
    except urllib.error.HTTPError as exc:
        raise UpdateError(f"读取 SHA256 失败：HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise UpdateError(f"读取 SHA256 失败：{exc.reason}") from exc
    if len(data) > limit:
        raise UpdateError("SHA256 文件过大")
    return data.decode("utf-8", errors="replace")


def _pick_asset(assets: list[dict[str, Any]]) -> ReleaseAsset | None:
    candidates: list[ReleaseAsset] = []
    for item in assets:
        name = str(item.get("name", ""))
        lower = name.lower()
        if not lower.endswith(".zip"):
            continue
        if "chronoglass" not in lower:
            continue
        url = str(item.get("browser_download_url", "") or item.get("url", ""))
        if not url:
            continue
        size = int(item.get("size", 0) or 0)
        digest = str(item.get("digest", "") or "")
        candidates.append(ReleaseAsset(name, url, size, digest))
    if not candidates:
        return None
    candidates.sort(key=lambda asset: ("win64" not in asset.name.lower(), "windows" not in asset.name.lower(), asset.name))
    return candidates[0]


def _body_hash(notes: str, asset_name: str) -> str:
    text = notes or ""
    # Look near the asset name first, then anywhere in the release notes.
    idx = text.find(asset_name)
    windows = [text[idx: idx + 2000]] if idx >= 0 else []
    windows.append(text)
    for window in windows:
        match = re.search(r"(?i)sha256\s*[:=]\s*([0-9a-f]{64})", window)
        if match:
            return match.group(1).lower()
    return ""


def _sidecar_asset(assets: list[dict[str, Any]], asset: ReleaseAsset) -> ReleaseAsset | None:
    for suffix in SIDECAR_SUFFIXES:
        wanted = (asset.name + suffix).lower()
        alt = Path(asset.name).with_suffix(suffix).name.lower()
        for item in assets:
            name = str(item.get("name", ""))
            if name.lower() in (wanted, alt):
                url = str(item.get("browser_download_url", "") or item.get("url", ""))
                if url:
                    return ReleaseAsset(name, url, int(item.get("size", 0) or 0))
    return None


def _extract_sha_from_sidecar(text: str) -> str:
    match = re.search(r"\b([0-9a-fA-F]{64})\b", text)
    if not match:
        raise UpdateError("SHA256 sidecar 中没有合法哈希")
    return match.group(1).lower()


def _notes_from(payload: dict[str, Any]) -> str:
    body = str(payload.get("body", "") or "")
    return body[:16000]


def release_from_payload(
    payload: Any,
    *,
    current_version: str,
    include_prerelease: bool,
    source: str,
) -> UpdateCheck:
    if isinstance(payload, list):
        items = [item for item in payload if isinstance(item, dict)]
        release_data = None
        for item in items:
            if item.get("draft"):
                continue
            if item.get("prerelease") and not include_prerelease:
                continue
            release_data = item
            break
        if release_data is None:
            return UpdateCheck(False, current_version, current_version, "没有可用的正式 Release")
    elif isinstance(payload, dict):
        release_data = payload
    else:
        raise UpdateError("更新源返回结构不合法")

    tag = str(release_data.get("tag_name") or release_data.get("name") or "").strip()
    if not _safe_version(tag):
        raise UpdateError(f"Release tag 不是合法版本号: {tag!r}")
    version = tag[1:] if tag.lower().startswith("v") else tag
    if not is_newer(version, current_version):
        return UpdateCheck(False, current_version, version, "已经是最新版本")
    if release_data.get("draft"):
        raise UpdateError("Release 还是草稿")
    if release_data.get("prerelease") and not include_prerelease:
        return UpdateCheck(False, current_version, version, "最新 Release 是预发布版本（未启用）")

    assets_raw = release_data.get("assets", [])
    if not isinstance(assets_raw, list):
        raise UpdateError("Release assets 不合法")
    asset = _pick_asset(assets_raw)
    if asset is None:
        raise UpdateError("Release 中没有 ChronoGlass win64 zip 资产")
    _validate_url(asset.url)
    if asset.size <= 0:
        raise UpdateError("Release 资产缺少大小，无法校验")
    if asset.size > MAX_DOWNLOAD_BYTES:
        raise UpdateError("Release 资产超过 600MB 上限")

    notes = _notes_from(release_data)
    sha = ""
    digest = asset.digest.strip().lower()
    if digest.startswith("sha256:"):
        sha = digest.split(":", 1)[1]
    elif digest and HEX64.fullmatch(digest):
        sha = digest
    if not sha:
        sha = _body_hash(notes, asset.name)
    if not sha:
        sidecar = _sidecar_asset(assets_raw, asset)
        if sidecar is not None:
            sha = _extract_sha_from_sidecar(_fetch_text(sidecar.url))
    if not HEX64.fullmatch(sha):
        raise UpdateError("Release 未提供可用的 SHA256，已拒绝更新")
    sha = sha.lower()
    release = ReleaseInfo(
        version=version,
        tag=tag,
        title=str(release_data.get("name") or tag),
        notes=notes,
        published_at=str(release_data.get("published_at", "") or ""),
        html_url=str(release_data.get("html_url", "") or ""),
        asset=asset,
        sha256=sha,
        source=source,
    )
    return UpdateCheck(True, current_version, version, "发现新版本", release)


def check_for_update(config: object, current_version: str, *, timeout: int = 20) -> UpdateCheck:
    url = feed_url_for_config(config)
    payload = _fetch_json(url, timeout=timeout)
    return release_from_payload(
        payload,
        current_version=current_version,
        include_prerelease=bool(getattr(config, "update_include_prerelease", False)),
        source=url,
    )


def download_release(
    release: ReleaseInfo,
    destination_dir: Path,
    *,
    progress: Callable[[int, int], None] | None = None,
    timeout: int = 60,
) -> DownloadResult:
    destination_dir.mkdir(parents=True, exist_ok=True)
    target = destination_dir / release.asset.name.replace("/", "_").replace("\\", "_")
    part = target.with_suffix(target.suffix + ".part")
    if part.exists():
        part.unlink(missing_ok=True)
    digest = hashlib.sha256()
    downloaded = 0
    _validate_url(release.asset.url)
    try:
        with _open_url(release.asset.url, timeout=timeout) as response:
            total = int(response.headers.get("Content-Length", 0) or 0)
            if total and total > MAX_DOWNLOAD_BYTES:
                raise UpdateError("下载内容超过 600MB 上限")
            with part.open("wb") as handle:
                while True:
                    chunk = response.read(1024 * 256)
                    if not chunk:
                        break
                    downloaded += len(chunk)
                    if downloaded > MAX_DOWNLOAD_BYTES:
                        raise UpdateError("下载内容超过 600MB 上限")
                    handle.write(chunk)
                    digest.update(chunk)
                    if progress is not None:
                        progress(downloaded, release.asset.size or total)
        if downloaded != release.asset.size:
            raise UpdateError(f"下载大小不一致：{downloaded} / {release.asset.size}")
        actual = digest.hexdigest().lower()
        if actual != release.sha256:
            raise UpdateError("SHA256 校验失败，已拒绝安装")
        part.replace(target)
        logger.info("Update downloaded and verified: %s sha256=%s", target, actual)
        return DownloadResult(target, downloaded, actual)
    except Exception:
        part.unlink(missing_ok=True)
        raise


def _safe_member(name: str) -> str:
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        raise UpdateError(f"更新包包含绝对路径: {name}")
    parts = []
    for part in normalized.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise UpdateError(f"更新包包含路径穿越: {name}")
        parts.append(part)
    if not parts:
        raise UpdateError("更新包包含空路径")
    return "/".join(parts)


def stage_update(zip_path: Path, install: Path | None = None, *, version: str) -> Path:
    if not _safe_version(version):
        raise UpdateError("更新包版本号不合法")
    install = install or install_dir()
    staging = updates_dir(install) / f"staging-{version}"
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(zip_path) as archive:
            infos = archive.infolist()
            if len(infos) > 20000:
                raise UpdateError("更新包文件数量异常")
            for info in infos:
                member = _safe_member(info.filename)
                mode = (info.external_attr >> 16) & 0xFFFF
                if (mode & 0o170000) == 0o120000:
                    raise UpdateError("更新包不能包含符号链接")
                target = staging / member
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, target.open("wb") as destination:
                    shutil.copyfileobj(source, destination)
    except zipfile.BadZipFile as exc:
        raise UpdateError(f"更新包不是合法 zip：{exc}") from exc
    root = staging
    if not (root / "ChronoGlass.exe").is_file():
        children = [item for item in root.iterdir() if item.is_dir()]
        files = [item for item in root.iterdir() if item.is_file()]
        if len(children) == 1 and not files and (children[0] / "ChronoGlass.exe").is_file():
            root = children[0]
        else:
            raise UpdateError("更新包根目录缺少 ChronoGlass.exe")
    for excluded in ("data", "logs", "updates"):
        target = root / excluded
        if target.exists():
            shutil.rmtree(target, ignore_errors=True) if target.is_dir() else target.unlink(missing_ok=True)
    logger.info("Update staged at %s", root)
    return root


HELPER_TEMPLATE = r"""@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "INSTALL=@@INSTALL@@"
set "STAGING=@@STAGING@@"
set "OLD_PID=@@OLD_PID@@"
set "OLD_VER=@@OLD_VERSION@@"
set "NEW_VER=@@NEW_VERSION@@"
set "UPD=%INSTALL%\updates"
set "BACKUP=%UPD%\backup-%OLD_VER%"
set "LOG=%UPD%\updater.log"
set "RESULT=%UPD%\last_result.json"
set "MARKER=%UPD%\startup_ok.json"
echo [%DATE% %TIME%] updater start old=%OLD_VER% new=%NEW_VER%>>"%LOG%"

if not exist "%INSTALL%\ChronoGlass.exe" goto failed
if not exist "%STAGING%\ChronoGlass.exe" goto failed

set /a WAIT=0
:wait_parent
tasklist /FI "PID eq %OLD_PID%" /NH > "%UPD%\pidcheck.txt" 2>nul
findstr /R /C:" %OLD_PID% " "%UPD%\pidcheck.txt" >nul
if errorlevel 1 goto parent_gone
set /a WAIT+=1
if %WAIT% GEQ 120 goto parent_gone
ping -n 2 127.0.0.1 >nul
goto wait_parent
:parent_gone
echo [%DATE% %TIME%] old process exited>>"%LOG%"

if exist "%BACKUP%" rmdir /s /q "%BACKUP%"
mkdir "%BACKUP%" >nul 2>&1
robocopy "%INSTALL%" "%BACKUP%" /E /XD "%INSTALL%\data" "%INSTALL%\logs" "%INSTALL%\updates" /R:1 /W:1 >nul
if errorlevel 8 goto backup_failed
echo [%DATE% %TIME%] backup done>>"%LOG%"

robocopy "%STAGING%" "%INSTALL%" /E /XD "%INSTALL%\data" "%INSTALL%\logs" "%INSTALL%\updates" /R:1 /W:1 >nul
if errorlevel 8 goto rollback
echo [%DATE% %TIME%] copy done>>"%LOG%"

del /q "%MARKER%" >nul 2>&1
start "" "%INSTALL%\ChronoGlass.exe" --updated-from "%OLD_VER%"
echo [%DATE% %TIME%] new exe started>>"%LOG%"

set /a OKWAIT=0
set "SEEN="
:wait_marker
if exist "%MARKER%" goto success
set /a OKWAIT+=1
if %OKWAIT% GEQ 90 goto rollback
tasklist /FI "IMAGENAME eq ChronoGlass.exe" /NH > "%UPD%\proccheck.txt" 2>nul
findstr /I "ChronoGlass.exe" "%UPD%\proccheck.txt" >nul
if errorlevel 1 goto process_absent
set "SEEN=1"
ping -n 2 127.0.0.1 >nul
goto wait_marker

:process_absent
if defined SEEN goto rollback
if %OKWAIT% GEQ 15 goto rollback
ping -n 2 127.0.0.1 >nul
goto wait_marker

:success
echo [%DATE% %TIME%] update success>>"%LOG%"
>"%RESULT%" echo {"status":"success","from":"%OLD_VER%","to":"%NEW_VER%","time":"%TIME%"}
exit /b 0

:rollback
echo [%DATE% %TIME%] rolling back>>"%LOG%"
taskkill /IM ChronoGlass.exe /F >nul 2>&1
robocopy "%BACKUP%" "%INSTALL%" /E /XD "%INSTALL%\data" "%INSTALL%\logs" "%INSTALL%\updates" /R:1 /W:1 >nul
>"%RESULT%" echo {"status":"failed","from":"%OLD_VER%","to":"%NEW_VER%","time":"%TIME%","message":"new version did not start"}
start "" "%INSTALL%\ChronoGlass.exe" --update-rollback
exit /b 1

:backup_failed
echo [%DATE% %TIME%] backup failed>>"%LOG%"
>"%RESULT%" echo {"status":"failed","from":"%OLD_VER%","to":"%NEW_VER%","time":"%TIME%","message":"backup failed"}
start "" "%INSTALL%\ChronoGlass.exe" --update-rollback
exit /b 1

:failed
echo [%DATE% %TIME%] invalid update paths>>"%LOG%"
>"%RESULT%" echo {"status":"failed","from":"%OLD_VER%","to":"%NEW_VER%","time":"%TIME%","message":"invalid update paths"}
exit /b 1
"""


def _cmd_quote(value: str) -> str:
    return str(value).replace("%", "%%").replace('"', '""')


def prepare_updater(install: Path, staging: Path, current_version: str, new_version: str) -> Path:
    if not (install / "ChronoGlass.exe").is_file():
        raise UpdateError("安装目录缺少 ChronoGlass.exe")
    if not (staging / "ChronoGlass.exe").is_file():
        raise UpdateError("暂存目录缺少 ChronoGlass.exe")
    if not _safe_version(current_version) or not _safe_version(new_version):
        raise UpdateError("更新版本号不合法")
    updates = updates_dir(install)
    script = updates / "apply_update.cmd"
    content = (
        HELPER_TEMPLATE.replace("@@INSTALL@@", _cmd_quote(install))
        .replace("@@STAGING@@", _cmd_quote(staging))
        .replace("@@OLD_PID@@", str(os.getpid()))
        .replace("@@OLD_VERSION@@", _cmd_quote(current_version))
        .replace("@@NEW_VERSION@@", _cmd_quote(new_version))
    )
    script.write_text(content.replace("\n", "\r\n"), encoding="utf-8", newline="")
    pending = {
        "from": current_version,
        "to": new_version,
        "staged_at": datetime.now().isoformat(timespec="seconds"),
        "install": str(install),
        "staging": str(staging),
    }
    (updates / "pending_update.json").write_text(json.dumps(pending, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Updater prepared: %s", script)
    return script


def launch_updater(script: Path, install: Path | None = None, *, parent_pid: int | None = None) -> None:
    install = install or install_dir()
    comspec = os.environ.get("COMSPEC", r"C:\Windows\System32\cmd.exe")
    flags = 0x00000008 | 0x08000000 | 0x00000200  # DETACHED_PROCESS | CREATE_NO_WINDOW | NEW_GROUP
    if parent_pid is None:
        parent_pid = os.getpid()
    # parent_pid is embedded by prepare_updater; if a caller supplies it, patch
    # the script value in place (used by tests).
    if parent_pid != os.getpid():
        text = script.read_text(encoding="utf-8")
        text = re.sub(r'set "OLD_PID=\d+"', f'set "OLD_PID={parent_pid}"', text)
        script.write_text(text, encoding="utf-8", newline="")
    subprocess.Popen(
        [comspec, "/d", "/c", str(script)],
        cwd=str(install),
        creationflags=flags,
        close_fds=True,
    )
    logger.info("Update helper launched: %s", script)


def mark_startup_ok(install: Path | None = None) -> None:
    install = install or install_dir()
    updates = updates_dir(install)
    marker = updates / "startup_ok.json"
    marker.write_text(
        json.dumps(
            {
                "version": _current_version(),
                "time": datetime.now().isoformat(timespec="seconds"),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    logger.info("Update startup marker written: %s", marker)


def read_last_result(install: Path | None = None) -> dict[str, Any] | None:
    path = updates_dir(install) / "last_result.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        try:
            return json.loads(path.read_text(encoding="mbcs"))
        except Exception:
            logger.exception("Could not read update result")
            return None
    except Exception:
        logger.exception("Could not read update result")
        return None


def clear_pending(install: Path | None = None) -> None:
    updates = updates_dir(install)
    (updates / "pending_update.json").unlink(missing_ok=True)


def _current_version() -> str:
    try:
        from ..version import __version__

        return __version__
    except Exception:
        return "unknown"


def human_size(value: int) -> str:
    size = float(value)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{size:.1f} GB"
