# One window (feature 222): opening a file while Sparky is already running
# hands it to the open window instead of starting a second copy.
#
# Before any file paths change hands, both sides prove they know this
# account's secret (kept in Sparky's own data folder). Another account that
# sets up a server under the same name first (easy on Windows, where pipe
# names are machine-wide) learns nothing, and Sparky simply starts.

import getpass
import hashlib
import hmac
import json
import os
import secrets
import sys
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

WAIT_MS = 2000


def _name():
    try:
        user = getpass.getuser()
    except Exception:
        user = "user"
    name = f"sparky-ide-{user}"
    if sys.platform in ("darwin", "win32"):
        return name
    # Elsewhere a bare name lands in the shared /tmp, where another account could
    # claim it first and be handed the files (and Sparky would quit).
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime and os.path.isdir(runtime) and os.stat(runtime).st_uid == os.getuid():
        return os.path.join(runtime, name)
    from ..update.where import data_dir
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    return str(folder / name)


def _key():
    """This account's single-window secret, made on first use (only this account can read it)."""
    from ..update.where import data_dir
    path = data_dir() / "single-window.key"
    for _ in range(2):
        try:
            key = bytes.fromhex(path.read_text(encoding="ascii").strip())
            if len(key) == 32:
                return key
        except (OSError, ValueError):
            pass
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{secrets.token_hex(4)}.tmp")
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_hex(32))
        os.replace(tmp, path)
    raise OSError("the single-window key couldn't be saved")


def _proof(key, role, nonce):
    return hmac.new(key, role + b":" + nonce, hashlib.sha256).hexdigest()


def _read_line(socket, limit=1 << 20):
    data = b""
    while b"\n" not in data:
        if not socket.bytesAvailable() and not socket.waitForReadyRead(WAIT_MS):
            raise OSError("no answer")
        data += bytes(socket.readAll())
        if len(data) > limit:
            raise ValueError("message too long")
    return data.split(b"\n", 1)[0]


class Server(QObject):
    files_received = pyqtSignal(list)

    def __init__(self):
        super().__init__()
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self._accept)

    def listen(self):
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not self.server.listen(_name()):
            QLocalServer.removeServer(_name())
            self.server.listen(_name())

    def _accept(self):
        socket = self.server.nextPendingConnection()
        if socket is None:
            return
        try:
            key = _key()
            kind, client_nonce = _read_line(socket).split(b" ", 1)
            if kind != b"sparky-hello" or len(client_nonce) != 64:
                raise ValueError("not Sparky")
            server_nonce = secrets.token_hex(32).encode()
            socket.write(server_nonce + b" " + _proof(key, b"server", client_nonce).encode() + b"\n")
            socket.flush()
            message = json.loads(_read_line(socket))
            if not hmac.compare_digest(str(message.get("proof", "")),
                                       _proof(key, b"client", server_nonce)):
                raise ValueError("not this account's Sparky")
            paths = [Path(p) for p in message.get("files", []) if isinstance(p, str)]
        except (OSError, ValueError, AttributeError):
            paths = None
        socket.disconnectFromServer()
        if paths is not None:
            self.files_received.emit(paths)


def _hand_over(files):
    """True if this account's running Sparky took the files."""
    socket = QLocalSocket()
    socket.connectToServer(_name())
    if not socket.waitForConnected(300):
        return False
    try:
        key = _key()
        client_nonce = secrets.token_hex(32).encode()
        socket.write(b"sparky-hello " + client_nonce + b"\n")
        socket.flush()
        server_nonce, proof = _read_line(socket).split(b" ", 1)
        if len(server_nonce) != 64 or not hmac.compare_digest(
                proof.decode("ascii"), _proof(key, b"server", client_nonce)):
            return False
        socket.write(json.dumps({"proof": _proof(key, b"client", server_nonce),
                                 "files": [str(p) for p in files]}).encode("utf-8") + b"\n")
        socket.flush()
        return socket.waitForBytesWritten(WAIT_MS) or socket.bytesToWrite() == 0
    except (OSError, ValueError):
        return False
    finally:
        socket.disconnectFromServer()


def hand_over_or_listen(files):
    """Returns a Server to keep, or None if another Sparky took the files."""
    if os.environ.get("SPARKY_NEW_WINDOW") != "1" and _hand_over(files):
        return None
    server = Server()
    server.listen()
    return server
