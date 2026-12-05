import hashlib
import json
import zipfile

import pytest

from followthelyrics.addons import catalogue as cat
from followthelyrics.addons.manager import AddonError
from followthelyrics.addons.manager import AddonManager

PLUGIN = """
seen = []


def on_enable(api):
    seen.append(("enable", api.addon_id))


def on_track(track):
    seen.append(("track", track and track["title"]))


def on_disable():
    seen.append(("disable",))
"""


def make_zip(path, manifest, files):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("manifest.json", json.dumps(manifest))
        for name, data in files.items():
            z.writestr(name, data)
    return path


def plugin_zip(tmp_path, version="1.0.0", author="ValleryJS"):
    return make_zip(
        tmp_path / f"p-{version}.zip",
        {
            "id": "hello",
            "name": "Hello",
            "version": version,
            "api_version": 1,
            "entry": "addon.py",
            "author": author,
        },
        {"addon.py": PLUGIN},
    )


def game_zip(tmp_path):
    return make_zip(
        tmp_path / "game.zip",
        {
            "id": "cyberpunk-2077",
            "name": "Cyberpunk 2077",
            "version": "1.0.0",
            "type": "game",
            "integration": "cyberpunk-2077",
            "api_version": 1,
            "author": "War3l",
        },
        {"game/archive/pc/mod/FollowTheCyber.archive": b"x"},
    )


def test_plugin_install_enable_events_and_remove(tmp_path):
    m = AddonManager(tmp_path / "data", "2.2.0")
    info = m.install(plugin_zip(tmp_path), approved=True, enable=True)
    assert info.enabled and info.author == "ValleryJS"
    module = m.modules["hello"]
    m.emit("on_track", {"title": "Invented line"})
    assert module.seen == [("enable", "hello"), ("track", "Invented line")]
    m.uninstall("hello")
    assert ("disable",) in module.seen
    assert m.list_addons() == []


def test_plugin_restarts_enabled_and_updates(tmp_path):
    m = AddonManager(tmp_path / "data")
    m.install(plugin_zip(tmp_path), enable=True)
    again = AddonManager(tmp_path / "data")
    assert "hello" in again.modules
    again.update("hello", plugin_zip(tmp_path, "1.1.0"))
    assert again.get("hello").version == "1.1.0"
    assert again.get("hello").enabled


def test_game_addon_gives_files_folder(tmp_path):
    m = AddonManager(tmp_path / "data")
    assert m.integration_dir("cyberpunk-2077") is None
    m.install(game_zip(tmp_path), approved=True, enable=True)
    folder = m.integration_dir("cyberpunk-2077")
    assert (folder / "archive" / "pc" / "mod").is_dir()
    m.disable("cyberpunk-2077")
    assert m.integration_dir("cyberpunk-2077") is None


def test_unsafe_zip_is_refused(tmp_path):
    bad = make_zip(
        tmp_path / "bad.zip",
        {
            "id": "bad",
            "name": "Bad",
            "version": "1",
            "api_version": 1,
            "entry": "addon.py",
        },
        {"addon.py": "", "../evil.txt": "x"},
    )
    with pytest.raises(AddonError):
        AddonManager(tmp_path / "data").install(bad)


def entry(**over):
    item = {
        "id": "hello",
        "name": "Hello",
        "version": "1.0.0",
        "type": "ftl",
        "description": "Says hello.",
        "download_url": "https://example.org/hello.zip",
        "sha256": "a" * 64,
        "author": "ValleryJS",
    }
    item.update(over)
    return item


def test_catalogue_parse_and_verified():
    items = cat.parse({"addons": [entry()]})
    assert items[0].author == "ValleryJS"
    listing = cat.Listing(items, cat.parse_verified({"users": ["ValleryJS"]}))
    assert listing.is_verified("valleryjs")
    assert listing.is_verified("War3l")
    assert not listing.is_verified("someone")
    with pytest.raises(cat.CatalogueError):
        cat.parse({"addons": [entry(download_url="http://x.org/a.zip")]})
    with pytest.raises(cat.CatalogueError):
        cat.parse({"addons": [entry(type="game", integration="nope")]})


def test_local_catalogue_download(tmp_path, monkeypatch):
    z = plugin_zip(tmp_path)
    digest = hashlib.sha256(z.read_bytes()).hexdigest()
    (tmp_path / "catalog.json").write_text(
        json.dumps({"addons": [entry(download_url=z.as_uri(), sha256=digest)]})
    )
    (tmp_path / "verified.json").write_text('{"users": ["ValleryJS"]}')
    monkeypatch.setenv("FTL_ADDONS_CATALOG", str(tmp_path / "catalog.json"))
    c = cat.Catalogue()
    listing = c.fetch()
    assert listing.is_verified("ValleryJS")
    assert listing.downloads == {}
    (tmp_path / "downloads.json").write_text('{"downloads": {"hello": 7}}')
    assert c.fetch().downloads_of("hello") == 7
    out = tmp_path / "out" / "hello.zip"
    c.download(listing.addons[0], out)
    assert out.read_bytes() == z.read_bytes()


def test_catalogue_tags():
    items = cat.parse(
        {"addons": [entry(tags=["#Game", "discord", "bad tag", "game", 3])]}
    )
    assert items[0].tags == ("game", "discord")
    with pytest.raises(cat.CatalogueError):
        cat.parse({"addons": [entry(tags="game")]})
    assert cat.parse_downloads({"downloads": {"a": 3, "b": -1, "c": True}}) == {
        "a": 3
    }


def test_newer():
    assert cat.is_newer("1.0.0", "1.0.1")
    assert not cat.is_newer("1.2", "1.1.9")
