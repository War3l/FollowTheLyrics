import hashlib
import json
import os
import re
import shutil
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from dataclasses import field as dc_field
from pathlib import Path
from urllib.parse import urlsplit

REPO = "War3l/FollowTheLyrics-Addons"
RAW = f"https://raw.githubusercontent.com/{REPO}/main"
CATALOGUE_URL = f"{RAW}/catalog.json"
VERIFIED_URL = f"{RAW}/verified.json"
DOWNLOADS_URL = f"{RAW}/downloads.json"
SITE_URL = "https://war3l.github.io/FollowTheLyrics-Addons/"
SUBMIT_URL = f"https://github.com/{REPO}/issues/new?template=submit-addon.yml"
OWNER = "war3l"
MAX_CATALOGUE_BYTES = 1024 * 1024
MAX_DOWNLOAD_BYTES = 80 * 1024 * 1024
KINDS = ("ftl", "game", "external")
INTEGRATIONS = {"cyberpunk-2077": "Cyberpunk 2077"}
ID_RE = r"[a-z0-9][a-z0-9_-]{1,63}"
LOGIN_RE = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})"
TAG_RE = r"[a-z0-9][a-z0-9-]{0,23}"
MAX_TAGS = 8


def is_newer(installed: str, available: str) -> bool:
    def parts(value: str):
        value = value.removeprefix("v")
        if not re.fullmatch(r"\d+(?:\.\d+){0,3}", value):
            return None
        numbers = tuple(int(part) for part in value.split("."))
        return numbers + (0,) * (4 - len(numbers))

    before, after = parts(installed), parts(available)
    return before is not None and after is not None and after > before


def profile_url(login: str) -> str:
    return f"https://github.com/{login}" if login else ""


class CatalogueError(ValueError):
    pass


@dataclass(frozen=True)
class CatalogueAddon:
    id: str
    name: str
    version: str
    description: str
    kind: str
    download_url: str
    sha256: str
    author: str = ""
    homepage: str = ""
    image: str = ""
    integration: str = ""
    instructions: str = ""
    credits: str = ""
    min_app: str = ""
    images: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()

    def gallery(self) -> tuple[str, ...]:
        return self.images or ((self.image,) if self.image else ())


@dataclass(frozen=True)
class Listing:
    addons: list[CatalogueAddon]
    verified: frozenset[str]
    downloads: dict[str, int] = dc_field(default_factory=dict)

    def downloads_of(self, addon_id: str) -> int:
        return self.downloads.get(addon_id, 0)

    def is_verified(self, login: str) -> bool:
        return bool(login) and login.lower() in self.verified


def _text(item, field, limit=4000):
    value = item.get(field, "")
    if not isinstance(value, str):
        raise CatalogueError(f"Invalid add-on {field}")
    return value.strip()[:limit]


def clean_tags(value) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise CatalogueError("Invalid add-on tags")
    out: list[str] = []
    for raw in value:
        if not isinstance(raw, str):
            continue
        tag = raw.strip().lstrip("#").lower()
        if re.fullmatch(TAG_RE, tag) and tag not in out:
            out.append(tag)
    return tuple(out[:MAX_TAGS])


def parse_downloads(payload: object) -> dict[str, int]:
    counts = payload.get("downloads") if isinstance(payload, dict) else None
    if not isinstance(counts, dict):
        return {}
    return {
        k: v
        for k, v in counts.items()
        if isinstance(k, str)
        and isinstance(v, int)
        and not isinstance(v, bool)
        and v >= 0
    }


def _link(value, local):
    if not value:
        return ""
    scheme = urlsplit(value).scheme
    if scheme == "https" or (local and scheme in ("file", "")):
        return value
    raise CatalogueError("Add-on links must use HTTPS")


def parse(payload: object, local: bool = False) -> list[CatalogueAddon]:
    if not isinstance(payload, dict) or not isinstance(
        payload.get("addons"), list
    ):
        raise CatalogueError("Invalid add-on catalogue")
    items = []
    ids = set()
    for item in payload["addons"]:
        if not isinstance(item, dict):
            raise CatalogueError("Invalid catalogue entry")
        ident = item.get("id")
        if not isinstance(ident, str) or not re.fullmatch(ID_RE, ident):
            raise CatalogueError("Invalid catalogue add-on ID")
        if ident in ids:
            raise CatalogueError("Duplicate catalogue add-on ID")
        ids.add(ident)
        for field in ("name", "version", "description", "sha256"):
            if not isinstance(item.get(field), str) or not item[field]:
                raise CatalogueError(f"Invalid add-on {field}")
        kind = item.get("type")
        if kind not in KINDS:
            raise CatalogueError("Unknown add-on installation type")
        integration = _text(item, "integration", 64)
        if kind == "game" and integration not in INTEGRATIONS:
            raise CatalogueError("Unknown game integration")
        if not re.fullmatch(r"[0-9a-fA-F]{64}", item["sha256"]):
            raise CatalogueError("Invalid add-on SHA256")
        pics = item.get("images", [])
        if not isinstance(pics, list) or not all(
            isinstance(u, str) for u in pics
        ):
            raise CatalogueError("Invalid add-on images")
        author = _text(item, "author", 39)
        if author and not re.fullmatch(LOGIN_RE, author):
            raise CatalogueError("Invalid add-on author")
        items.append(
            CatalogueAddon(
                id=ident,
                name=_text(item, "name", 80),
                version=_text(item, "version", 32),
                description=_text(item, "description"),
                kind=kind,
                download_url=_link(_text(item, "download_url", 500), local),
                sha256=item["sha256"].lower(),
                author=author,
                homepage=_link(_text(item, "homepage", 500), local),
                image=_link(_text(item, "image", 500), local),
                integration=integration,
                instructions=_text(item, "instructions"),
                credits=_text(item, "credits", 500),
                min_app=_text(item, "min_app", 32),
                images=tuple(_link(u.strip(), local) for u in pics[:6]),
                tags=clean_tags(item.get("tags", [])),
            )
        )
    return items


def parse_verified(payload: object) -> frozenset[str]:
    names = payload.get("users", []) if isinstance(payload, dict) else payload
    if not isinstance(names, list):
        return frozenset({OWNER})
    out = {
        n.lower()
        for n in names
        if isinstance(n, str) and re.fullmatch(LOGIN_RE, n)
    }
    return frozenset(out | {OWNER})


class Catalogue:
    def __init__(self, url: str | None = None, opener=None):
        override = os.environ.get("FTL_ADDONS_CATALOG", "")
        self.local = bool(override) and url is None
        self.url = url or override or CATALOGUE_URL
        self.opener = opener or urllib.request.urlopen
        local_file = self._is_file(self.url)
        self.verified_url = (
            str(self._path(self.url).with_name("verified.json"))
            if local_file
            else VERIFIED_URL
        )
        self.downloads_url = (
            str(self._path(self.url).with_name("downloads.json"))
            if local_file
            else DOWNLOADS_URL
        )

    def _is_file(self, url: str) -> bool:
        scheme = urlsplit(url).scheme
        return self.local and (scheme == "file" or len(scheme) <= 1)

    def _path(self, url: str) -> Path:
        if urlsplit(url).scheme == "file":
            return Path(urllib.request.url2pathname(urlsplit(url).path))
        return Path(url)

    def _open(self, url: str):
        if self._is_file(url):
            return open(self._path(url), "rb")
        if urlsplit(url).scheme != "https":
            raise CatalogueError("Add-on links must use HTTPS")
        response = self.opener(
            urllib.request.Request(
                url, headers={"User-Agent": "FollowTheLyrics-Addons"}
            ),
            timeout=15,
        )
        if urlsplit(response.geturl()).scheme != "https":
            response.close()
            raise CatalogueError("Insecure catalogue redirect")
        return response

    def _json(self, url: str):
        try:
            with self._open(url) as reply:
                body = reply.read(MAX_CATALOGUE_BYTES + 1)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            raise
        if len(body) > MAX_CATALOGUE_BYTES:
            raise CatalogueError("Catalogue is too large")
        try:
            return json.loads(body.decode("utf-8"))
        except (UnicodeError, ValueError) as exc:
            raise CatalogueError(f"Cannot read catalogue: {exc}") from exc

    def fetch(self) -> Listing:
        payload = self._json(self.url)
        addons = [] if payload is None else parse(payload, self.local)
        try:
            verified = parse_verified(self._json(self.verified_url))
        except (OSError, CatalogueError, urllib.error.URLError):
            verified = frozenset({OWNER})
        try:
            downloads = parse_downloads(self._json(self.downloads_url))
        except (OSError, CatalogueError, urllib.error.URLError):
            downloads = {}
        return Listing(addons, verified, downloads)

    def download(self, addon: CatalogueAddon, destination: str | Path) -> None:
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(
            prefix="addon-download-", suffix=".zip", dir=destination.parent
        )
        try:
            digest = hashlib.sha256()
            size = 0
            with (
                os.fdopen(fd, "wb") as out,
                self._open(addon.download_url) as reply,
            ):
                while chunk := reply.read(64 * 1024):
                    size += len(chunk)
                    if size > MAX_DOWNLOAD_BYTES:
                        raise CatalogueError("Add-on download is too large")
                    digest.update(chunk)
                    out.write(chunk)
            if digest.hexdigest() != addon.sha256:
                raise CatalogueError("Add-on checksum does not match catalogue")
            shutil.move(temp, destination)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
