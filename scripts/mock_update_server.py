"""Tiny local GitHub Releases mock for update tests.

Usage:
    python scripts/mock_update_server.py --asset <zip> --version 0.4.1 --port 8765
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


class ReleaseState:
    def __init__(self, asset: Path, version: str, notes: str) -> None:
        self.asset = asset
        self.version = version
        self.notes = notes
        self.sha256 = hashlib.sha256(asset.read_bytes()).hexdigest()
        self.port = 0

    def release_json(self) -> dict:
        asset_name = self.asset.name
        return {
            "tag_name": f"v{self.version}",
            "name": f"ChronoGlass {self.version}",
            "body": self.notes,
            "draft": False,
            "prerelease": False,
            "published_at": "2026-11-09T12:00:00Z",
            "html_url": f"http://127.0.0.1:{self.port}/releases/tag/v{self.version}",
            "assets": [
                {
                    "name": asset_name,
                    "browser_download_url": f"http://127.0.0.1:{self.port}/download/{asset_name}",
                    "size": self.asset.stat().st_size,
                    "digest": f"sha256:{self.sha256}",
                }
            ],
        }


def make_handler(state: ReleaseState):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            path = urlparse(self.path).path
            if path in ("/releases/latest", "/releases"):
                payload = state.release_json()
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path == f"/download/{state.asset.name}":
                size = state.asset.stat().st_size
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(size))
                self.end_headers()
                with state.asset.open("rb") as handle:
                    while True:
                        chunk = handle.read(1024 * 256)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                return
            if path == f"/download/{state.asset.name}.sha256":
                body = f"{state.sha256}  {state.asset.name}\n".encode("ascii")
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def log_message(self, *args):
            pass

    return Handler


def serve(asset: Path, version: str, notes: str, port: int = 0):
    state = ReleaseState(asset, version, notes)
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(state))
    state.port = server.server_port
    return server, state


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--asset", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--notes", default="Mock GitHub Releases update.")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    server, state = serve(Path(args.asset), args.version, args.notes, args.port)
    print(f"http://127.0.0.1:{state.port}/releases/latest", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
