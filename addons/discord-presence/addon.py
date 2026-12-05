import json
import os
import socket
import struct
import sys
import threading
import time

CLIENT_ID = ""
MAX_FRAME = 1_048_576
LINK = "https://github.com/War3l/FollowTheLyrics/releases/latest"

_presence = None
_api = None


def frame(opcode, payload):
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return struct.pack("<II", opcode, len(body)) + body


def activity(track):
    if not track or not track.get("playing"):
        return None
    out = {
        "type": 2,
        "details": str(track.get("title") or "Music")[:128],
        "state": str(track.get("artist") or "Unknown artist")[:128],
        "instance": False,
        "buttons": [{"label": "Get FollowTheLyrics", "url": LINK}],
    }
    duration = float(track.get("duration") or 0)
    if duration > 0:
        start = time.time() - float(track.get("position") or 0)
        out["timestamps"] = {
            "start": int(start * 1000),
            "end": int((start + duration) * 1000),
        }
    return out


class DiscordIPC:
    def __init__(self, stream, is_socket=False):
        self.stream = stream
        self.is_socket = is_socket

    def _read_exact(self, size):
        chunks = []
        while size:
            part = (
                self.stream.recv(size)
                if self.is_socket
                else self.stream.read(size)
            )
            if not part:
                raise ConnectionError("Discord closed the connection")
            chunks.append(part)
            size -= len(part)
        return b"".join(chunks)

    def receive(self):
        opcode, size = struct.unpack("<II", self._read_exact(8))
        if size > MAX_FRAME:
            raise ConnectionError("Invalid Discord response size")
        payload = json.loads(self._read_exact(size))
        if opcode == 2 or payload.get("evt") == "ERROR":
            raise ConnectionError(f"Discord RPC rejected request: {payload}")
        if opcode != 1:
            raise ConnectionError(f"Unexpected Discord opcode: {opcode}")
        return payload

    def write(self, opcode, payload):
        data = frame(opcode, payload)
        if self.is_socket:
            self.stream.sendall(data)
        else:
            self.stream.write(data)

    def handshake(self, client_id):
        self.write(0, {"v": 1, "client_id": client_id})
        if self.receive().get("evt") != "READY":
            raise ConnectionError("Discord did not acknowledge the handshake")

    def update(self, track):
        nonce = os.urandom(8).hex()
        self.write(
            1,
            {
                "cmd": "SET_ACTIVITY",
                "args": {"pid": os.getpid(), "activity": activity(track)},
                "nonce": nonce,
            },
        )
        if self.receive().get("nonce") != nonce:
            raise ConnectionError("Discord returned an unexpected response")

    def close(self):
        self.stream.close()


def connect(client_id):
    if sys.platform == "win32":
        for index in range(10):
            try:
                stream = open(
                    rf"\\.\pipe\discord-ipc-{index}", "r+b", buffering=0
                )
            except OSError:
                continue
            connection = DiscordIPC(stream)
            try:
                connection.handshake(client_id)
                return connection
            except Exception:
                connection.close()
                raise
        raise ConnectionError("Discord desktop client not found")
    bases = [
        os.environ.get(key, "")
        for key in ("XDG_RUNTIME_DIR", "TMPDIR", "TMP", "TEMP")
    ]
    bases.append("/tmp")
    for base in filter(None, bases):
        for index in range(10):
            stream = socket.socket(socket.AF_UNIX)
            stream.settimeout(2)
            try:
                stream.connect(os.path.join(base, f"discord-ipc-{index}"))
                connection = DiscordIPC(stream, is_socket=True)
                connection.handshake(client_id)
                return connection
            except OSError:
                stream.close()
            except Exception:
                stream.close()
                raise
    raise ConnectionError("Discord desktop client not found")


class Presence:
    def __init__(self, client_id, log):
        self.client_id = client_id
        self.log = log
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.changed = threading.Event()
        self.track = None
        self.thread = threading.Thread(
            target=self.run, daemon=True, name="ftl-discord-presence"
        )
        self.thread.start()

    def set_track(self, track):
        with self.lock:
            self.track = track
        self.changed.set()

    def run(self):
        connection = None
        while not self.stop.is_set():
            with self.lock:
                track = self.track
            try:
                if connection is None:
                    connection = connect(self.client_id)
                    self.log("connected to Discord")
                connection.update(track)
            except (OSError, ConnectionError, ValueError) as exc:
                self.log(f"Discord: {exc}")
                if connection:
                    connection.close()
                    connection = None
            self.changed.wait(15 if connection else 10)
            self.changed.clear()
        if connection:
            try:
                connection.update(None)
            except (OSError, ConnectionError, ValueError):
                pass
            connection.close()

    def shutdown(self):
        self.stop.set()
        self.changed.set()
        self.thread.join(timeout=2)


def read_client_id(api):
    try:
        with open(
            os.path.join(api.data_dir, "settings.json"), encoding="utf-8"
        ) as f:
            value = str(json.load(f).get("client_id", "")).strip()
    except (OSError, ValueError, AttributeError):
        value = ""
    value = value or CLIENT_ID
    return value if value.isdigit() and 16 <= len(value) <= 22 else ""


def on_enable(api):
    global _presence, _api
    _api = api
    client_id = read_client_id(api)
    if not client_id:
        api.log("no Discord application ID, add one in settings.json")
        return
    _presence = Presence(client_id, api.log)


def on_track(track):
    if _presence is not None:
        _presence.set_track(track)


def on_disable():
    global _presence
    if _presence is not None:
        _presence.shutdown()
        _presence = None
