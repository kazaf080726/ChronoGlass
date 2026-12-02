"""One-instance guard using a local socket (Windows named pipe)."""

from __future__ import annotations

import getpass
import logging
import os

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

logger = logging.getLogger(__name__)


def default_key() -> str:
    user = ""
    try:
        user = getpass.getuser()
    except Exception:
        pass
    suffix = os.environ.get("CHRONOGLASS_INSTANCE_KEY", "").strip()
    if suffix:
        suffix = "." + suffix
    return f"ChronoGlass.SingleInstance.{user}{suffix}"


class SingleInstance(QObject):
    message_received = Signal(str)

    def __init__(self, key: str | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.key = key or default_key()
        self._server: QLocalServer | None = None

    def notify_existing(self, message: str = "show", timeout_ms: int = 400) -> bool:
        socket = QLocalSocket()
        socket.connectToServer(self.key)
        if not socket.waitForConnected(timeout_ms):
            return False
        socket.write(message.encode("utf-8"))
        socket.flush()
        socket.waitForBytesWritten(timeout_ms)
        socket.disconnectFromServer()
        return True

    def start(self) -> bool:
        if self.notify_existing("ping"):
            return False
        QLocalServer.removeServer(self.key)
        server = QLocalServer(self)
        if not server.listen(self.key):
            logger.error("Single-instance server failed: %s", server.errorString())
            return False
        server.newConnection.connect(self._on_new_connection)
        self._server = server
        logger.info("Single-instance server listening on %s", self.key)
        return True

    def _on_new_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            socket = self._server.nextPendingConnection()
            if socket is None:
                continue
            socket.readyRead.connect(lambda s=socket: self._read(s))
            socket.disconnected.connect(socket.deleteLater)

    def _read(self, socket: QLocalSocket) -> None:
        try:
            data = bytes(socket.readAll()).decode("utf-8", errors="replace").strip()
        except Exception:
            data = ""
        if data and data != "ping":
            logger.info("Single-instance message: %s", data)
            self.message_received.emit(data)

    def close(self) -> None:
        if self._server is not None:
            self._server.close()
            QLocalServer.removeServer(self.key)
            self._server = None
