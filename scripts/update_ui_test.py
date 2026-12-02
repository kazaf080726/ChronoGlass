"""UI-level update check/download test against a local mock GitHub API."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chronoglass.core.models import AppConfig
from chronoglass.ui.icons import make_app_icon
from chronoglass.ui.theme import app_font, build_stylesheet, set_mode
from chronoglass.ui.update_dialog import UpdateDialog

PASS: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASS.append(name)
        print(f"[PASS] {name} {detail}", flush=True)
    else:
        print(f"[FAIL] {name} {detail}", flush=True)
        raise AssertionError(name)


def wait_until(predicate, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        QTest.qWait(100)
        if predicate():
            return True
    return False


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="chronoglass_update_ui_"))
    install = tmp / "install"
    install.mkdir()
    (install / "ChronoGlass.exe").write_bytes(b"old exe")
    asset = tmp / "ChronoGlass-0.4.2-win64.zip"
    with zipfile.ZipFile(asset, "w") as archive:
        archive.writestr("ChronoGlass.exe", b"new exe")
        archive.writestr("README.txt", "new readme")
    payload = asset.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    release = {
        "tag_name": "v0.4.2",
        "name": "ChronoGlass 0.4.2",
        "body": "Mock release notes",
        "draft": False,
        "prerelease": False,
        "assets": [
            {
                "name": asset.name,
                "browser_download_url": "",
                "size": len(payload),
                "digest": f"sha256:{digest}",
            }
        ],
    }

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            if self.path == "/releases/latest":
                body = json.dumps(release).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/download.zip":
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_port
    release["assets"][0]["browser_download_url"] = f"http://127.0.0.1:{port}/download.zip"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(app_font())
    app.setWindowIcon(make_app_icon())
    set_mode("dark")
    app.setStyleSheet(build_stylesheet())
    config = AppConfig(update_auto_check=False)
    os.environ["CHRONOGLASS_UPDATE_FEED_URL"] = f"http://127.0.0.1:{port}/releases/latest"
    dialog = UpdateDialog(config, install)
    dialog.show()
    QTest.qWait(300)
    dialog._start_check()
    check("检查线程完成", wait_until(lambda: dialog._check is not None, 12), str(dialog._check))
    check("发现更新", dialog._check.available, dialog._status.text())
    check("版本号解析", dialog._check.latest == "0.4.2", dialog._check.latest)
    check("备注显示", dialog._notes.isVisible())
    dialog._start_download()
    check("下载与暂存完成", wait_until(lambda: dialog._prepared is not None, 20), dialog._status.text())
    check("SHA256 已校验", dialog._prepared.release.sha256 == digest if dialog._prepared else False)
    check("暂存 exe 存在", dialog._prepared.staging.joinpath("ChronoGlass.exe").is_file() if dialog._prepared else False)
    check("开发模式不覆盖", "开发模式" in dialog._status.text(), dialog._status.text())
    out = ROOT / "docs" / "update_ui_test.log"
    out.write_text(
        "ChronoGlass update UI test\n"
        f"result: {len(PASS)} passed\n"
        f"release: {dialog._check.latest}\n"
        f"asset: {dialog._check.release.asset.name}\n"
        f"status: {dialog._status.text()}\n",
        encoding="utf-8",
    )
    print(f"RESULT: {len(PASS)} passed", flush=True)
    dialog.close()
    app.quit()
    server.shutdown()
    server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
