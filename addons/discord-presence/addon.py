import contextlib
import io
import json
import os
import re
import socket
import struct
import sys
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import uuid

APP_ID = "1573301626469359647"
NAME = "FollowTheLyrics"
TAGLINE = "Listening with FollowTheLyrics"
LINKS_URL = "https://linktr.ee/FollowTheLyrics"
LOGO_URL = "https://war3l.github.io/FollowTheLyrics/img/logo.png"
LISTENING = 2
MIN_GAP = 4.0
RETRY = 15.0
DRIFT_MS = 2500
TEXT_MAX = 128
MAX_FRAME = 1_048_576
ITUNES_URL = "https://itunes.apple.com/search?"
DEEZER_URL = "https://api.deezer.com/search?"
BRACKETS = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
FEAT = re.compile(r"\s+(?:ft\.?|feat\.?|featuring)\s.*$", re.I)
ARTIST_SPLIT = re.compile(
    r"\s*(?:,|&|/|;|、|\s(?:et|and|x|y|feat\.?|ft\.?|with)\s)\s*", re.I
)
COVER_SIZE = "512x512bb"
COVER_CACHE = 200
COVER_TIMEOUT = 6
LINUX_DIRS = (
    "",
    "app/com.discordapp.Discord",
    "app/com.discordapp.DiscordCanary",
    "snap.discord",
    ".flatpak/dev.vencord.Vesktop/xdg-run",
)

_presence = None


def clip(text):
    text = " ".join(str(text or "").split())
    if len(text) < 2:
        return None
    return text[: TEXT_MAX - 1] + "…" if len(text) > TEXT_MAX else text


def norm(text):
    text = unicodedata.normalize("NFKD", str(text or "")).lower()
    return "".join(ch for ch in text if ch.isalnum())


def same_name(wanted, found):
    a, b = norm(wanted), norm(found)
    return bool(a and b and (a in b or b in a))


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": NAME})
    with urllib.request.urlopen(req, timeout=COVER_TIMEOUT) as r:
        return json.loads(r.read().decode("utf-8"))


def strip_extras(title):
    title = BRACKETS.sub("", str(title or ""))
    return FEAT.sub("", title).strip()


def bare_title(title):
    title = strip_extras(title)
    return title.split(" - ")[0].strip() or str(title or "").strip()


def candidates(title, artist):
    out = [(bare_title(title), first_artist(artist))]
    plain = strip_extras(title)
    if " - " in plain:
        left, right = plain.split(" - ", 1)
        pair = (bare_title(right), first_artist(left))
        if all(pair) and pair not in out:
            out.append(pair)
    return [(song, singer) for song, singer in out if song]


def first_artist(artist):
    artist = re.sub(r"\s+-\s+Topic$", "", str(artist or "").strip())
    return ARTIST_SPLIT.split(artist)[0].strip()


def deezer_covers(title, artist, fetch):
    query = urllib.parse.urlencode({"q": f"{artist} {title}", "limit": 10})
    for item in fetch(DEEZER_URL + query).get("data") or []:
        album = item.get("album") or {}
        art = str(album.get("cover_xl") or album.get("cover_big") or "")
        name = (item.get("artist") or {}).get("name")
        if art.startswith("https://"):
            yield item.get("title"), name, art


def itunes_covers(title, artist, fetch):
    query = urllib.parse.urlencode(
        {
            "term": f"{artist} {title}",
            "media": "music",
            "entity": "song",
            "limit": 10,
        }
    )
    for item in fetch(ITUNES_URL + query).get("results") or []:
        art = str(item.get("artworkUrl100") or "")
        if art.startswith("https://"):
            yield (
                item.get("trackName"),
                item.get("artistName"),
                art.replace("100x100bb", COVER_SIZE),
            )


def find_cover(title, artist, fetch=fetch_json):
    tries = failed = 0
    for song, singer in candidates(title, artist):
        for source in (deezer_covers, itunes_covers):
            tries += 1
            try:
                for found_title, found_artist, art in source(
                    song, singer, fetch
                ):
                    if same_name(song, bare_title(found_title)) and (
                        not singer or same_name(singer, found_artist)
                    ):
                        return art
            except (OSError, ValueError):
                failed += 1
    if tries and failed == tries:
        raise OSError("no cover service answered")
    return None


def build_activity(track, cover=None, wall=None):
    if not track or not track.get("playing"):
        return None
    title = clip(track.get("title"))
    if not title:
        return None
    wall = time.time() if wall is None else wall
    activity = {
        "type": LISTENING,
        "details": title,
        "buttons": [
            {"label": "Links", "url": LINKS_URL},
        ],
    }
    artist = clip(track.get("artist"))
    if artist:
        activity["state"] = artist
    start = int((wall - float(track.get("position") or 0)) * 1000)
    stamps = {"start": start}
    duration = float(track.get("duration") or 0)
    if duration > 0:
        stamps["end"] = start + int(duration * 1000)
    activity["timestamps"] = stamps
    album = clip(track.get("album"))
    if not album or norm(bare_title(album)) == norm(bare_title(title)):
        album = TAGLINE
    activity["assets"] = {
        "large_image": cover or LOGO_URL,
        "large_text": album,
        "small_image": LOGO_URL,
        "small_text": NAME,
    }
    return activity


def same_activity(a, b):
    if a is None or b is None:
        return a is b
    if {k: v for k, v in a.items() if k != "timestamps"} != {
        k: v for k, v in b.items() if k != "timestamps"
    }:
        return False
    ta, tb = a.get("timestamps") or {}, b.get("timestamps") or {}
    if set(ta) != set(tb):
        return False
    return all(abs(ta[k] - tb[k]) <= DRIFT_MS for k in ta)


def frame(op, payload):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return struct.pack("<II", op, len(data)) + data


def candidate_paths(env=None, platform=None):
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    if platform == "win32":
        return [rf"\\?\pipe\discord-ipc-{i}" for i in range(10)]
    bases = []
    for key in ("XDG_RUNTIME_DIR", "TMPDIR", "TMP", "TEMP"):
        value = env.get(key)
        if value and value not in bases:
            bases.append(value)
    if "/tmp" not in bases:
        bases.append("/tmp")
    return [
        os.path.join(base, sub, f"discord-ipc-{i}")
        for base in bases
        for sub in LINUX_DIRS
        for i in range(10)
    ]


class Pipe:
    def __init__(self, path):
        self.path = path
        self.handle = None
        self.sock = None

    def open(self):
        if sys.platform == "win32":
            self.handle = io.FileIO(self.path, "r+")
        else:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(5)
            sock.connect(self.path)
            self.sock = sock

    def write(self, data):
        if self.handle is not None:
            self.handle.write(data)
        elif self.sock is not None:
            self.sock.sendall(data)

    def read(self, size):
        out = b""
        while len(out) < size:
            if self.handle is not None:
                chunk = self.handle.read(size - len(out))
            elif self.sock is not None:
                chunk = self.sock.recv(size - len(out))
            else:
                chunk = b""
            if not chunk:
                raise ConnectionError("Discord closed the connection")
            out += chunk
        return out

    def close(self):
        for thing in (self.handle, self.sock):
            if thing is not None:
                with contextlib.suppress(OSError):
                    thing.close()
        self.handle = self.sock = None


def read_frame(pipe):
    op, size = struct.unpack("<II", pipe.read(8))
    if size > MAX_FRAME:
        raise ConnectionError("Discord sent a frame that is too big")
    body = pipe.read(size) if size else b"{}"
    return op, json.loads(body.decode("utf-8"))


def handshake(pipe, app_id):
    pipe.write(frame(0, {"v": 1, "client_id": app_id}))
    op, reply = read_frame(pipe)
    if op != 1 or reply.get("evt") != "READY":
        raise ConnectionError(f"Discord refused the handshake: {reply}")


def send_activity(pipe, activity):
    nonce = uuid.uuid4().hex
    pipe.write(
        frame(
            1,
            {
                "cmd": "SET_ACTIVITY",
                "args": {"pid": os.getpid(), "activity": activity},
                "nonce": nonce,
            },
        )
    )
    op, reply = read_frame(pipe)
    if op == 2:
        raise ConnectionError("Discord closed the connection")
    if reply.get("evt") == "ERROR":
        raise ValueError(str(reply.get("data")))


def connect(app_id):
    for path in candidate_paths():
        pipe = Pipe(path)
        try:
            pipe.open()
        except OSError:
            continue
        try:
            handshake(pipe, app_id)
            return pipe
        except (OSError, ValueError, ConnectionError):
            pipe.close()
    return None


class Presence:
    def __init__(self, app_id, log, connect=connect, clock=time.monotonic):
        self.app_id = app_id
        self.log = log
        self.connect = connect
        self.clock = clock
        self.find = find_cover
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.stopped = False
        self.track = None
        self.covers = {}
        self.thread = threading.Thread(
            target=self.run, name="ftl-discord-presence", daemon=True
        )
        self.thread.start()

    def set_track(self, track):
        with self.lock:
            self.track = dict(track) if track else None
            if self.track is not None:
                self.track["seen_at"] = time.time()
        self.wake.set()

    def cover_for(self, track):
        art = str(track.get("art_url") or "")
        if art.startswith("https://"):
            return art
        title, artist = str(track.get("title")), str(track.get("artist"))
        key = (title.lower(), artist.lower())
        if key not in self.covers:
            try:
                self.covers[key] = self.find(title, artist)
            except (OSError, ValueError) as exc:
                self.log(f"cover lookup failed: {exc}")
                return None
            if self.covers[key] is None:
                self.log(f"no cover found for {artist} - {title}")
            if len(self.covers) > COVER_CACHE:
                self.covers.pop(next(iter(self.covers)))
        return self.covers[key]

    def wanted(self):
        with self.lock:
            track = self.track
        if not track or not track.get("playing"):
            return None
        return build_activity(track, self.cover_for(track), track["seen_at"])

    def run(self):
        pipe = None
        sent = None
        last = -MIN_GAP
        retry_at = 0.0
        while not self.stopped:
            self.wake.wait(timeout=RETRY)
            self.wake.clear()
            if self.stopped:
                break
            if pipe is None:
                if self.clock() < retry_at:
                    continue
                pipe = self.connect(self.app_id)
                if pipe is None:
                    retry_at = self.clock() + RETRY
                    continue
                self.log("connected to Discord")
                sent = False
            activity = self.wanted()
            if sent is not False and same_activity(sent, activity):
                continue
            wait = MIN_GAP - (self.clock() - last)
            if wait > 0:
                time.sleep(wait)
                activity = self.wanted()
            try:
                send_activity(pipe, activity)
                sent, last = activity, self.clock()
            except (OSError, ValueError, ConnectionError) as exc:
                self.log(f"Discord: {exc}")
                pipe.close()
                pipe, sent = None, None
                retry_at = self.clock() + RETRY
        if pipe is not None:
            with contextlib.suppress(Exception):
                send_activity(pipe, None)
            pipe.close()

    def shutdown(self):
        self.stopped = True
        self.wake.set()
        self.thread.join(timeout=3)


def read_app_id(api):
    try:
        with open(
            os.path.join(api.data_dir, "settings.json"), encoding="utf-8"
        ) as f:
            value = str(json.load(f).get("client_id", "")).strip()
    except (OSError, ValueError, AttributeError):
        value = ""
    return value if value.isdigit() and 16 <= len(value) <= 22 else APP_ID


def on_enable(api):
    global _presence
    _presence = Presence(read_app_id(api), api.log)


def on_track(track):
    if _presence is not None:
        _presence.set_track(track)


def on_disable():
    global _presence
    if _presence is not None:
        _presence.shutdown()
        _presence = None
