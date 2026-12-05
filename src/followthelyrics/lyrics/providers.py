import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request

from followthelyrics import version
from followthelyrics.lyrics import model
from followthelyrics.lyrics import parsing
from followthelyrics.system import certificates

logger = logging.getLogger(__name__)

API = "https://lrclib.net/api"

HEADERS = {
    "User-Agent": (
        f"FollowTheLyrics/{version.current()} "
        f"(https://github.com/{version.REPO})"
    )
}

NE_API = "https://music.163.com/api"

NE_HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://music.163.com/"}

_VERSION = re.compile(
    r"\b(live|remix|instrumental|cover|karaoke|acoustic|sped up|slowed|"
    r"nightcore|8d|伴奏|现场)\b",
    re.IGNORECASE,
)


def _log_request_failure(error: BaseException, message: str, url: str):
    if certificates.is_verification_error(error):
        logger.error("certificate verification failed: %s", url)
    else:
        logger.warning(message, url, exc_info=error)


def translate_lines(lines: list[model.Line], target: str = "fr") -> str | None:
    texts = list(dict.fromkeys(line.text for line in lines if line.text))
    if not texts:
        return None
    url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl={target}&dt=t"
    body = urllib.parse.urlencode({"q": "\n".join(texts)}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Content-Type": "application/x-www-form-urlencoded;charset=utf-8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError) as e:
        _log_request_failure(e, "translate_lines failed: %s", url)
        return None
    src = data[2] if len(data) > 2 else None
    if src == target:
        return src
    full = "".join(seg[0] for seg in (data[0] or []) if seg and seg[0])
    parts = full.split("\n")
    if len(parts) != len(texts):
        return None
    mapping = {t: p.strip() for t, p in zip(texts, parts, strict=False)}
    for line in lines:
        tr = mapping.get(line.text, "")
        line.translation = tr if tr and tr.lower() != line.text.lower() else ""
    return src


class _Session:
    def __init__(self):
        self.failed = False

    def get_json(self, url: str, headers: dict):
        try:
            with urllib.request.urlopen(
                urllib.request.Request(url, headers=headers), timeout=8
            ) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code >= 500 or e.code == 429:
                self.failed = True
            return None
        except (OSError, ValueError) as e:
            _log_request_failure(e, "lyrics request failed: %s", url)
            self.failed = True
            return None

    def lrclib(self, path: str, params: dict):
        query = urllib.parse.urlencode(params)
        return self.get_json(f"{API}/{path}?{query}", HEADERS)


def _best(results, duration: float):
    if not isinstance(results, list):
        return None
    synced = [r for r in results if r.get("syncedLyrics")]
    if not synced:
        return None
    if duration > 0:
        synced.sort(key=lambda r: abs((r.get("duration") or 0) - duration))
        if abs((synced[0].get("duration") or 0) - duration) > 15:
            return None
    return synced[0]


def _lrclib_strict(
    session: _Session, track: str, art: str, album: str, duration: float
) -> list[model.Line] | None:
    if not art:
        return None
    params: dict[str, str | int] = {"track_name": track, "artist_name": art}
    if album:
        params["album_name"] = album
    if duration > 0:
        params["duration"] = round(duration)
    hit = session.lrclib("get", params)
    if isinstance(hit, dict) and hit.get("syncedLyrics"):
        return parsing.parse_lrc(hit["syncedLyrics"])
    hit = _best(
        session.lrclib("search", {"track_name": track, "artist_name": art}),
        duration,
    )
    return parsing.parse_lrc(hit["syncedLyrics"]) if hit else None


def _lrclib_loose(
    session: _Session, track: str, art: str, duration: float
) -> list[model.Line] | None:
    hit = _best(
        session.lrclib("search", {"q": f"{art} {track}".strip()}), duration
    )
    return parsing.parse_lrc(hit["syncedLyrics"]) if hit else None


def _same_artist(want: str, names: list[str]) -> bool:
    tight = want.replace(" ", "")
    if len(tight) < 2:
        return False
    for name in names:
        other = name.replace(" ", "")
        if len(other) >= 2 and (other in tight or tight in other):
            return True
    return False


def _netease_search(session: _Session, track: str, art: str, duration: float):
    q = urllib.parse.quote(f"{track} {art}".strip())
    res = session.get_json(
        f"{NE_API}/search/get?s={q}&type=1&limit=10", NE_HEADERS
    )
    songs = ((res or {}).get("result") or {}).get("songs") or []
    want_t, want_a = parsing.simplify(track), parsing.simplify(art)
    asked_version = bool(_VERSION.search(track))
    scored = []
    for s in songs:
        name = s.get("name") or ""
        got_t = parsing.simplify(parsing.clean_title(name))
        if not got_t or not want_t:
            continue
        exact = got_t == want_t
        close = (want_t in got_t or got_t in want_t) and min(
            len(got_t), len(want_t)
        ) / max(len(got_t), len(want_t)) > 0.6
        if not (exact or close):
            continue
        art_ok = _same_artist(
            want_a,
            [
                parsing.simplify(a.get("name") or "")
                for a in s.get("artists") or []
            ],
        )
        d = (s.get("duration") or 0) / 1000
        diff = abs(d - duration) if duration > 0 and d > 0 else None
        if diff is not None and diff > 6:
            continue
        dur_ok = diff is not None and diff <= 3
        if not (art_ok or (exact and dur_ok)):
            continue
        score = (
            (2 if exact else 1) + (3 if art_ok else 0) + (2 if dur_ok else 0)
        )
        if _VERSION.search(name) and not asked_version:
            score -= 4
        scored.append(
            (score, -(diff if diff is not None else 6.0), art_ok, s["id"])
        )
    scored.sort(key=lambda hit: hit[:2], reverse=True)
    return [(art_ok, sid) for _, _, art_ok, sid in scored]


def _netease_lyrics(session: _Session, ids):
    line_level = None
    for sid in ids:
        ly = (
            session.get_json(
                f"{NE_API}/song/lyric/v1?id={sid}&lv=1&yv=1&tv=-1", NE_HEADERS
            )
            or {}
        )
        yrc = (ly.get("yrc") or {}).get("lyric") or ""
        words = parsing.parse_yrc(yrc) if yrc else []
        if len(words) >= 3:
            return words, None
        lrc = (ly.get("lrc") or {}).get("lyric") or ""
        if lrc and line_level is None:
            parsed = parsing.parse_lrc(lrc)
            if len(parsed) >= 3:
                line_level = parsed
    return None, line_level


def _netease_pass(session: _Session, found, sure: bool, limit: int):
    fallback = None
    for hits in found:
        ids = [sid for art_ok, sid in hits if art_ok == sure][:limit]
        words, ne_lines = _netease_lyrics(session, ids)
        if words:
            return parsing.add_pauses(words), None
        fallback = fallback or ne_lines
    return None, fallback


def _fetch(
    session: _Session,
    title: str,
    artist: str,
    album: str,
    duration: float,
    source: str = "auto",
) -> list[model.Line] | None:
    wanted = parsing.candidates(title, artist)
    found = [
        _netease_search(session, track, art, duration)
        for track, art in (wanted if source != "lrclib" else [])
    ]
    if source == "netease":
        wanted = []
    lines, fallback = _netease_pass(session, found, True, 3)
    for track, art in wanted:
        if lines:
            break
        lines = _lrclib_strict(session, track, art, album, duration)
    lines = lines or fallback
    if lines is None:
        lines, fallback = _netease_pass(session, found, False, 2)
        lines = lines or fallback
    for track, art in wanted:
        if lines:
            break
        lines = _lrclib_loose(session, track, art, duration)
    if lines and parsing.has_masked(lines):
        for track, art in wanted:
            reference = _lrclib_strict(session, track, art, album, duration)
            if reference:
                parsing.restore_masked(lines, reference)
                break
    if not lines:
        return None
    return tidy(lines, title, artist)


def tidy(lines, title, artist):
    lines = parsing.strip_credits(lines, title, artist)
    return parsing.split_adlibs(parsing.extract_singers(lines, artist))


def fetch_lyrics(
    title: str, artist: str, album: str = "", duration: float = 0
) -> list[model.Line] | None:
    return _fetch(_Session(), title, artist, album, duration)


def fetch_lyrics_ex(
    title: str,
    artist: str,
    album: str = "",
    duration: float = 0,
    source: str = "auto",
) -> tuple[list[model.Line] | None, bool]:
    session = _Session()
    lines = _fetch(session, title, artist, album, duration, source)
    return lines, not (lines is None and session.failed)


LIRIQO_API = "https://api.liriqo-alfarrizi.my.id/v1/lyrics"

LIRIQO_TIMEOUT = 20

_WORD_LEVELS = ("syllable", "word", "character")


def has_words(lines: list[model.Line] | None) -> bool:
    return bool(lines) and any(line.chars for line in lines or [])


_QUOTES = str.maketrans("\u2018\u2019\u02bc`\u201c\u201d", "''''\"\"")

LIRIQO_RESYNC = 12


def _fold(s: str) -> str:
    return "".join(
        ch.lower() if len(ch.lower()) == 1 else ch
        for ch in s.translate(_QUOTES)
    )


_TTML_LINE = re.compile(r"<p\b([^>]*)>(.*?)</p>", re.DOTALL)

_TTML_KEY = re.compile(r'\bkey="([^"]*)"')

_TTML_SPAN = re.compile(r"<span\b[^>]*\bbegin=[^>]*>([^<]*)</span>")


def _ttml_glue(ttml) -> dict[str, list[bool]]:
    out: dict[str, list[bool]] = {}
    if not isinstance(ttml, str):
        return out
    for n, m in enumerate(_TTML_LINE.finditer(ttml)):
        key = _TTML_KEY.search(m.group(1))
        body = m.group(2)
        flags: list[bool] = []
        last = None
        for span in _TTML_SPAN.finditer(body):
            if not span.group(1).strip():
                continue
            flags.append(last is not None and body[last : span.start()] == "")
            last = span.end()
        out[key.group(1) if key else f"#{n}"] = flags
    return out


def _liriqo_segments(text: str, words: list[dict], glue=None):
    segments: list[tuple[float, float, str]] = []
    valid = [
        word
        for word in words
        if str(word.get("text") or "").strip()
        and word.get("start") is not None
        and word.get("end") is not None
    ]
    if glue and len(glue) == len(valid):
        for word, glued in zip(valid, glue, strict=True):
            start, end = word["start"], word["end"]
            segments.append(
                (
                    start / 1000,
                    max(0.0, (end - start) / 1000),
                    ("" if glued or not segments else " ")
                    + str(word["text"]).strip(),
                )
            )
        return segments
    folded = _fold(text)
    pos = 0
    for word in valid:
        piece = str(word["text"]).strip()
        start, end = word["start"], word["end"]
        at = folded.find(_fold(piece), pos)
        found = 0 <= at <= pos + LIRIQO_RESYNC
        spaced = (at > 0 and text[at - 1].isspace()) if found else True
        if found:
            piece = text[at : at + len(piece)]
            pos = at + len(piece)
        segments.append(
            (
                start / 1000,
                max(0.0, (end - start) / 1000),
                (" " if spaced and segments else "") + piece,
            )
        )
    return segments


def parse_liriqo(track: dict) -> list[model.Line]:
    level = track.get("syncLevel")
    fallback = track.get("words") or []
    glue = _ttml_glue(track.get("ttml"))
    lines = []
    for index, raw in enumerate(track.get("timed") or []):
        text = model.norm_text(str(raw.get("text") or ""))
        start = raw.get("start")
        if not text or start is None or raw.get("isInstrumental"):
            continue
        words = raw.get("words")
        if not words and index < len(fallback):
            words = fallback[index]
        line = None
        if level in _WORD_LEVELS and isinstance(words, list) and words:
            flags = glue.get(str(raw.get("key"))) or glue.get(f"#{index}")
            line = model.build_line(_liriqo_segments(text, words, flags))
        if line is None:
            end = raw.get("end")
            line = model.Line(
                start / 1000, text, end=end / 1000 if end else None
            )
        lines.append(line)
    lines.sort(key=lambda line: line.time)
    return lines


def _liriqo_matches(data: dict, title: str, duration: float) -> bool:
    meta = data.get("metadata") or {}
    want = parsing.simplify(parsing.clean_title(title))
    got = parsing.simplify(parsing.clean_title(str(meta.get("title") or "")))
    if want and got and not (want in got or got in want):
        return False
    try:
        found = float(meta.get("duration") or 0)
    except (TypeError, ValueError):
        found = 0.0
    return not (duration > 0 and found > 0 and abs(found - duration) > 6)


def fetch_liriqo(
    title: str, artist: str, duration: float = 0, want_words: bool = True
) -> tuple[list[model.Line] | None, bool]:
    params: dict[str, str | int] = {"title": title, "fast": 1}
    if artist:
        params["artist"] = artist
    if duration > 0:
        params["duration"] = round(duration)
    url = f"{LIRIQO_API}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url, headers=HEADERS),
            timeout=LIRIQO_TIMEOUT,
        ) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return None, not (e.code >= 500 or e.code == 429)
    except (OSError, ValueError) as e:
        _log_request_failure(e, "liriqo request failed: %s", url)
        return None, False
    if not isinstance(data, dict):
        return None, True
    track = data.get("primary")
    if not isinstance(track, dict) or not _liriqo_matches(
        data, title, duration
    ):
        return None, True
    lines = parse_liriqo(track)
    if len(lines) < 3 or (want_words and not has_words(lines)):
        return None, True
    lines = parsing.add_pauses(parsing.strip_credits(lines, title, artist))
    return parsing.split_adlibs(parsing.extract_singers(lines, artist)), True
