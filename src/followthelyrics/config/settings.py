import contextlib
import json
import logging
import os
import sys
import tempfile
from typing import Any

logger = logging.getLogger(__name__)

APP_NAME = "FollowTheLyrics"
OVERLAY_TITLE = APP_NAME + " Overlay"
OLD_NAMES = ("LyricsOverlay", "Lyrics Overlay")
PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(os.path.dirname(PACKAGE_DIR))
FROZEN = bool(getattr(sys, "frozen", False))
CYBER = FROZEN and os.path.basename(sys.executable).lower().startswith(
    "followthecyber"
)
CYBER_DEV = not FROZEN or "dev" in os.path.basename(sys.executable).lower()
CYBER_BETA = "1.0"
CYBER_NAME = f"FollowTheCyber {CYBER_BETA}"
SHOWN_NAME = CYBER_NAME if CYBER else APP_NAME


def _user_config_root():
    if sys.platform == "win32":
        return os.environ.get("APPDATA") or os.path.expanduser("~")
    if sys.platform == "darwin":
        return os.path.join(
            os.path.expanduser("~"), "Library", "Application Support"
        )
    return os.environ.get("XDG_CONFIG_HOME") or os.path.join(
        os.path.expanduser("~"), ".config"
    )


def _data_dir():
    if not FROZEN:
        return os.environ.get("FTL_DATA_DIR") or PROJECT_ROOT
    base = _user_config_root()
    path = os.path.join(base, APP_NAME)
    old = os.path.join(base, "LyricsOverlay")
    try:
        if os.path.isdir(old) and not os.path.exists(path):
            os.rename(old, path)
    except OSError:
        pass
    with contextlib.suppress(OSError):
        os.makedirs(path, exist_ok=True)
    return path


DATA_DIR = _data_dir()
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")

MODES = {
    "classic": (
        "Classique",
        "Les lignes défilent dans un coin, comme sur Spotify.",
    ),
    "edit": ("Edit", "Chaque ligne surgit à un endroit différent de l'écran."),
    "typewriter": (
        "Machine à écrire",
        "Les lettres s'écrivent au fil du chant.",
    ),
}
EDIT_MODELS = {
    "original": (
        "Original",
        "Chaque ligne surgit à un endroit différent, dans ta police.",
    ),
    "block": (
        "Bloc",
        "Les mots s'empilent en bloc, de plus en plus gros.",
    ),
    "paper": (
        "Papier découpé",
        "Des mots écrits à la main, collés un par un.",
    ),
}
POSITIONS = {"left": "Gauche", "center": "Centre", "right": "Droite"}
COLORS = {"album": "Couleurs de l'album", "white": "Blanc lumineux"}
STYLES = {"kinetic": "Cinétique", "karaoke": "Karaoké", "simple": "Simple"}
TITLE_DROP = {"always": "Toujours", "desktop": "Hors jeu", "never": "Jamais"}
HOME_VISUALIZER_MODES = {"bars": "Bars", "wave": "Wave", "off": "Off"}
HOME_VISUALIZER_SPEEDS = {
    "calm": "Calm",
    "normal": "Normal",
    "lively": "Lively",
}
HOME_PROGRESS_STYLES = {
    "smooth": "Smooth",
    "minimal": "Minimal",
    "segments": "Segments",
}
HOME_TIME_DISPLAYS = {
    "elapsed": "Elapsed / total",
    "remaining": "Remaining / total",
    "off": "Hidden",
}
LYRIC_SOURCES = {
    "auto": "Automatique",
    "lrclib": "LRCLIB",
    "netease": "NetEase",
}


def app_label(app_id: str) -> str:
    low = app_id.lower()
    for needle, name in (
        ("spotify", "Spotify"),
        ("operagx", "Opera GX"),
        ("opera", "Opera"),
        ("chrome", "Google Chrome"),
        ("msedge", "Microsoft Edge"),
        ("firefox", "Firefox"),
        ("brave", "Brave"),
        ("deezer", "Deezer"),
        ("applemusic", "Apple Music"),
        ("itunes", "iTunes"),
        ("zunemusic", "Lecteur multimédia"),
        ("vlc", "VLC"),
        ("musicbee", "MusicBee"),
        ("aimp", "AIMP"),
        ("winamp", "Winamp"),
        ("mediamonkey", "MediaMonkey"),
        ("tidal", "Tidal"),
        ("amazon", "Amazon Music"),
        ("discord", "Discord"),
        ("riotclient", "Riot Client"),
    ):
        if needle in low:
            return name
    name = app_id.split("!", maxsplit=1)[0].rsplit("\\", maxsplit=1)[-1]
    return name[:-4] if name.lower().endswith(".exe") else name


RECOMMENDED_FONTS = [
    "Segoe UI Variable Display",
    "Bahnschrift",
    "Segoe UI Black",
    "Arial Black",
    "Impact",
    "Franklin Gothic Heavy",
    "Gill Sans Ultra Bold",
    "Montserrat",
    "Poppins",
    "Inter",
    "Ink Free",
    "Segoe Print",
    "Cascadia Code",
    "Consolas",
    "Courier New",
    "Georgia",
    "Trebuchet MS",
]

MODEL_SCALES = {"block": "block_scale", "paper": "paper_scale"}

SCALE_RANGE = (0.7, 1.6)

MODEL_SCALE_RANGE = (0.3, 1.6)

DEFAULTS: dict[str, Any] = {
    "mode": "edit",
    "edit_model": "original",
    "edit_side": "right",
    "block_album": False,
    "block_scale": 1.0,
    "paper_scale": 1.0,
    "position": "left",
    "color": "album",
    "font": "Segoe UI Variable Display",
    "style": "kinetic",
    "scale": 1.0,
    "offset": 0.0,
    "translation": False,
    "lang": "en",
    "liriqo": True,
    "lyrics_source": "auto",
    "beat": True,
    "card": True,
    "particles": True,
    "tilt": True,
    "stack": True,
    "title_drop": "always",
    "sources_blocked": [],
    "sites_off": [],
    "sites_other": False,
    "welcomed": False,
    "glass": True,
    "modern_ui": False,
    "screen": "",
    "home_visualizer": "bars",
    "home_visualizer_speed": "normal",
    "home_progress_style": "smooth",
    "home_progress_time": "elapsed",
}


def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            saved = json.load(f)
        cfg.update(saved)
        if "lang" not in saved:
            cfg["lang"] = "fr"
        for key in MODEL_SCALES.values():
            if key not in saved:
                cfg[key] = saved.get("scale", DEFAULTS[key])
    except (OSError, ValueError, TypeError):
        pass
    if cfg.get("lang") not in ("en", "fr", "es", "zh", "ru", "ja"):
        cfg["lang"] = DEFAULTS["lang"]
    if cfg.get("style") == "pop":
        cfg["style"] = "kinetic"
    for key in ("sources_blocked", "sites_off"):
        if not isinstance(cfg.get(key), list):
            cfg[key] = []
    for key, allowed in (
        ("mode", MODES),
        ("edit_model", EDIT_MODELS),
        ("edit_side", POSITIONS),
        ("position", POSITIONS),
        ("color", COLORS),
        ("style", STYLES),
        ("title_drop", TITLE_DROP),
        ("home_visualizer", HOME_VISUALIZER_MODES),
        ("home_visualizer_speed", HOME_VISUALIZER_SPEEDS),
        ("home_progress_style", HOME_PROGRESS_STYLES),
        ("home_progress_time", HOME_TIME_DISPLAYS),
    ):
        if cfg.get(key) not in allowed:
            cfg[key] = DEFAULTS[key]
    try:
        low, high = SCALE_RANGE
        cfg["scale"] = min(high, max(low, float(cfg["scale"])))
        cfg["offset"] = float(cfg["offset"])
    except (TypeError, ValueError):
        cfg["scale"], cfg["offset"] = 1.0, 0.0
    low, high = MODEL_SCALE_RANGE
    for key in MODEL_SCALES.values():
        try:
            cfg[key] = min(high, max(low, float(cfg[key])))
        except (TypeError, ValueError):
            cfg[key] = DEFAULTS[key]
    if not isinstance(cfg.get("modern_ui"), bool):
        cfg["modern_ui"] = False
    if not isinstance(cfg.get("screen"), str):
        cfg["screen"] = ""
    for old in ("theme",):
        cfg.pop(old, None)
    return cfg


def write_json(path, data, indent=2):
    folder = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=indent, ensure_ascii=False)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise


def save_config(cfg):
    try:
        write_json(CONFIG_PATH, cfg)
    except OSError:
        logger.warning("save_config failed", exc_info=True)
