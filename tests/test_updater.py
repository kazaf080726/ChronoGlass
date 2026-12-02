from __future__ import annotations

import hashlib
import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from chronoglass.core.models import AppConfig
from chronoglass.core import updater


def test_version_comparison():
    assert updater.is_newer("0.4.0", "0.3.0")
    assert updater.is_newer("v0.4.1", "0.4.0")
    assert not updater.is_newer("0.3.0", "0.3.0")
    assert not updater.is_newer("0.2.9", "0.3.0")
    assert updater.parse_version("v1.2.3") == (1, 2, 3)


def make_payload(asset_bytes: bytes, *, version="0.4.1", include_hash=True, pre=False):
    digest = hashlib.sha256(asset_bytes).hexdigest()
    return {
        "tag_name": f"v{version}",
        "name": f"ChronoGlass {version}",
        "body": "Test release",
        "draft": False,
        "prerelease": pre,
        "published_at": "2026-11-09T12:00:00Z",
        "html_url": "https://example.invalid/releases/tag/v" + version,
        "assets": [
            {
                "name": f"ChronoGlass-{version}-win64.zip",
                "browser_download_url": "https://example.invalid/download.zip",
                "size": len(asset_bytes),
                "digest": f"sha256:{digest}" if include_hash else "",
            }
        ],
    }


def test_release_parse_and_no_update():
    payload = make_payload(b"abc", version="0.4.1")
    check = updater.release_from_payload(payload, current_version="0.3.0", include_prerelease=False, source="mock")
    assert check.available and check.latest == "0.4.1"
    assert check.release is not None and check.release.sha256 == hashlib.sha256(b"abc").hexdigest()
    same = updater.release_from_payload(payload, current_version="0.4.1", include_prerelease=False, source="mock")
    assert not same.available


def test_release_without_hash_is_rejected():
    with pytest.raises(updater.UpdateError, match="SHA256"):
        updater.release_from_payload(
            make_payload(b"abc", include_hash=False),
            current_version="0.3.0",
            include_prerelease=False,
            source="mock",
        )


def make_zip(path: Path, *, exe_name="ChronoGlass.exe", include_data=True):
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(exe_name, b"fake exe")
        archive.writestr("README.txt", "readme")
        if include_data:
            archive.writestr("data/config.json", "{}")
            archive.writestr("logs/chronoglass.log", "old log")
    return path


def test_stage_zip_and_remove_data_logs(tmp_path):
    archive = make_zip(tmp_path / "update.zip")
    root = updater.stage_update(archive, tmp_path / "install", version="0.4.1")
    assert (root / "ChronoGlass.exe").is_file()
    assert not (root / "data").exists()
    assert not (root / "logs").exists()


def test_stage_zip_with_top_directory(tmp_path):
    archive = tmp_path / "wrapped.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("ChronoGlass-0.4.1-win64/ChronoGlass.exe", b"exe")
        handle.writestr("ChronoGlass-0.4.1-win64/README.txt", "readme")
    root = updater.stage_update(archive, tmp_path / "install", version="0.4.1")
    assert root.name == "ChronoGlass-0.4.1-win64"
    assert (root / "ChronoGlass.exe").is_file()


def test_zip_traversal_rejected(tmp_path):
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("../evil.exe", b"bad")
    with pytest.raises(updater.UpdateError, match="路径穿越|绝对路径"):
        updater.stage_update(archive, tmp_path / "install", version="0.4.1")


def test_regular_file_mode_is_not_rejected(tmp_path):
    """Windows zip writers set Unix regular-file bits; only S_IFLNK is a link."""
    archive = tmp_path / "regular.zip"
    exe_info = zipfile.ZipInfo("ChronoGlass.exe")
    exe_info.external_attr = (0o100666 & 0xFFFF) << 16
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr(exe_info, b"exe")
    root = updater.stage_update(archive, tmp_path / "install", version="0.4.1")
    assert (root / "ChronoGlass.exe").read_bytes() == b"exe"


class _Handler(BaseHTTPRequestHandler):
    payload: bytes = b""
    fail = False

    def do_GET(self):  # noqa: N802
        if self.path == "/asset.zip":
            self.send_response(200)
            self.send_header("Content-Length", str(len(self.payload)))
            self.end_headers()
            self.wfile.write(self.payload)
        elif self.path == "/releases/latest":
            body = self.server.release_json.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):
        pass


def test_http_fetch_download_and_hash(tmp_path, monkeypatch):
    asset = b"payload" * 1000
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    _Handler.payload = asset
    release = {
        "tag_name": "v0.4.1",
        "name": "test",
        "body": "",
        "assets": [
            {
                "name": "ChronoGlass-0.4.1-win64.zip",
                "browser_download_url": f"http://127.0.0.1:{server.server_port}/asset.zip",
                "size": len(asset),
                "digest": "sha256:" + hashlib.sha256(asset).hexdigest(),
            }
        ],
    }
    server.release_json = json.dumps(release)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        monkeypatch.setenv(
            "CHRONOGLASS_UPDATE_FEED_URL",
            f"http://127.0.0.1:{server.server_port}/releases/latest",
        )
        config = AppConfig()
        check = updater.check_for_update(config, "0.3.0")
        assert check.available and check.release is not None
        result = updater.download_release(check.release, tmp_path / "downloads")
        assert result.path.read_bytes() == asset
        assert result.sha256 == hashlib.sha256(asset).hexdigest()
    finally:
        server.shutdown()
        server.server_close()


def test_feed_url_is_fixed(monkeypatch):
    monkeypatch.delenv("CHRONOGLASS_UPDATE_FEED_URL", raising=False)
    config = AppConfig(
        update_repo="someone/else",
        update_feed_url="http://127.0.0.1:9999/releases/latest",
    )
    assert updater.feed_url_for_config(config) == (
        f"https://api.github.com/repos/{updater.UPDATE_REPO}/releases/latest"
    )


def test_prepare_helper_and_marker(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    (install / "ChronoGlass.exe").write_bytes(b"old")
    staging = install / "updates" / "staging-0.4.1"
    staging.mkdir(parents=True)
    (staging / "ChronoGlass.exe").write_bytes(b"new")
    script = updater.prepare_updater(install, staging, "0.3.0", "0.4.1")
    text = script.read_text(encoding="utf-8")
    assert "ChronoGlass.exe" in text
    assert "backup-" in text
    assert '{"status":"success"' in text
    assert "@@INSTALL@@" not in text
    updater.mark_startup_ok(install)
    assert (install / "updates" / "startup_ok.json").is_file()
