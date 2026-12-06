import hashlib
import json
import zipfile

import pytest
from PyQt6.QtCore import QRect
from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QBrush
from PyQt6.QtGui import QColor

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


def test_settings_are_saved_and_notified(tmp_path):
    source = (
        "events = []\n"
        "def on_enable(api):\n"
        "    global current\n"
        "    current = api.get_settings()\n"
        "def on_settings_changed(settings):\n"
        "    events.append(settings)\n"
    )
    manifest = {
        "id": "settings-addon",
        "name": "Settings",
        "version": "1.0.0",
        "type": "ftl",
        "api_version": 1,
        "entry": "addon.py",
        "settings": [
            {
                "key": "depth",
                "type": "boolean",
                "label": "Depth",
                "default": True,
            },
            {
                "key": "color",
                "type": "text",
                "label": "Color",
                "default": "#ffffff",
            },
        ],
    }
    package = make_zip(
        tmp_path / "settings.zip", manifest, {"addon.py": source}
    )
    manager = AddonManager(tmp_path / "data")
    manager.install(package, enable=True)
    module = manager.modules["settings-addon"]
    assert module.current == {"depth": True, "color": "#ffffff"}
    manager.set_settings("settings-addon", {"depth": False})
    assert module.events == [{"depth": False, "color": "#ffffff"}]
    with pytest.raises(AddonError, match="Invalid value"):
        manager.set_settings("settings-addon", {"depth": "false"})
    with pytest.raises(AddonError, match="Unknown"):
        manager.set_settings("settings-addon", {"unknown": "value"})
    restarted = AddonManager(tmp_path / "data")
    assert restarted.get_settings("settings-addon") == {
        "depth": False,
        "color": "#ffffff",
    }
    restarted.shutdown()
    manager.shutdown()


def test_addon_callback_failures_do_not_stop_other_addons(tmp_path):
    manifest = {
        "id": "broken-addon",
        "name": "Broken",
        "version": "1.0.0",
        "api_version": 1,
        "entry": "addon.py",
    }
    source = (
        "def on_prepare_lyrics(lines):\n"
        "    raise ValueError('prepare')\n"
        "def on_hud_active(context):\n"
        "    raise ValueError('hud')\n"
        "def on_render_hud(painter, context):\n"
        "    painter.damaged = True\n"
        "    raise ValueError('render')\n"
    )
    m = AddonManager(tmp_path / "data")
    m.install(make_zip(tmp_path / "broken.zip", manifest, {"addon.py": source}))
    m.enable("broken-addon")

    class Painter:
        def __init__(self):
            self.depth = 0

        def save(self):
            self.depth += 1

        def restore(self):
            self.depth -= 1

    p = Painter()
    m.prepare_lyrics([])
    m.render_hud(p, {})
    assert p.depth == 0
    assert "render" in m.errors["broken-addon"]
    assert not m.get("broken-addon").enabled
    assert not m.hud_active({})
    m.shutdown()


def test_manifest_rejects_bad_settings(tmp_path):
    manifest = {
        "id": "bad-settings",
        "name": "Bad settings",
        "version": "1.0.0",
        "api_version": 1,
        "entry": "addon.py",
        "settings": [
            {"key": "same", "type": "text"},
            {"key": "same", "type": "boolean"},
        ],
    }
    file = make_zip(tmp_path / "bad-settings.zip", manifest, {"addon.py": ""})
    with pytest.raises(AddonError, match="Invalid add-on setting"):
        AddonManager(tmp_path / "data").install(file)


def test_render_and_lyrics_hooks_with_existing_addons(tmp_path):
    source = (
        "def on_prepare_lyrics(lines):\n"
        "    lines[0]['tag'] = 'edited'\n"
        "def on_text_effects(painter, path):\n"
        "    painter.effects.append(path)\n"
        "def on_render_hud(painter, context):\n"
        "    painter.contexts.append(context)\n"
        "def on_hud_active(context):\n"
        "    return context.get('playing', False)\n"
    )
    manifest = {
        "id": "drawing-addon",
        "name": "Drawing",
        "version": "1.0.0",
        "api_version": 1,
        "entry": "addon.py",
    }
    package = make_zip(tmp_path / "drawing.zip", manifest, {"addon.py": source})
    manager = AddonManager(tmp_path / "data")
    manager.install(package, enable=True)
    lines = [{"text": "chorus"}]
    manager.prepare_lyrics(lines)
    assert lines[0]["tag"] == "edited"
    assert manager.hud_active({"playing": True})
    assert not manager.hud_active({"playing": False})

    class Painter:
        def __init__(self):
            self.depth = 0
            self.effects = []
            self.contexts = []

        def save(self):
            self.depth += 1

        def restore(self):
            self.depth -= 1

    painter = Painter()
    manager.render_text_effects(painter, "text-path")
    manager.render_hud(painter, {"position": 3.5})
    assert painter.effects == ["text-path"]
    assert painter.contexts == [{"position": 3.5}]
    assert painter.depth == 0
    manager.disable("drawing-addon")
    manager.render_text_effects(painter, "ignored")
    assert painter.effects == ["text-path"]


def test_setting_pages_allow_existing_tabs(tmp_path):
    manifest = {
        "id": "page-addon",
        "name": "Page add-on",
        "version": "1.0.0",
        "api_version": 1,
        "entry": "addon.py",
        "settings": [
            {
                "key": "waveform",
                "type": "boolean",
                "label": "Instrumental waveform",
                "page": "music",
                "default": True,
            }
        ],
    }
    package = make_zip(tmp_path / "page.zip", manifest, {"addon.py": ""})
    manager = AddonManager(tmp_path / "data")
    manager.install(package, enable=True)
    assert manager.setting_definitions("page-addon")[0]["page"] == "music"
    manifest["settings"][0]["page"] = "invalid"
    bad = make_zip(tmp_path / "invalid.zip", manifest, {"addon.py": ""})
    with pytest.raises(AddonError, match="settings page"):
        manager.peek(bad)
    manager.shutdown()


def test_monitor_callbacks_and_theme_icon(tmp_path):
    manifest = {
        "id": "screen-theme",
        "name": "Screen and theme",
        "version": "1.0.0",
        "api_version": 1,
        "entry": "addon.py",
        "theme_icon": "icon.png",
        "settings": [
            {
                "key": "startup_animation",
                "type": "boolean",
                "default": True,
            }
        ],
    }
    source = (
        "from PyQt6.QtCore import QRect, QRectF\n"
        "def on_screen_choices(choices, screens):\n"
        "    choices['all'] = 'All screens'\n"
        "def on_screen_layout(screens, selection):\n"
        "    if selection == 'all':\n"
        "        return QRect(0, 0, 200, 100), [QRectF(0, 0, 200, 100)]\n"
    )
    package = make_zip(
        tmp_path / "theme.zip",
        manifest,
        {"addon.py": source, "icon.png": b"PNG"},
    )
    manager = AddonManager(tmp_path / "data")
    manager.install(package, enable=True)
    assert manager.screen_choices({"auto": "Automatic"}, [None])["all"] == (
        "All screens"
    )
    bounds, areas = manager.screen_layout([None], "all")
    assert bounds == QRect(0, 0, 200, 100)
    assert areas == [QRectF(0, 0, 200, 100)]
    assert manager.screen_layout([None], "auto") is None
    assert manager.theme_icon_path().name == "icon.png"
    assert manager.theme_startup_animation()
    manager.set_settings("screen-theme", {"startup_animation": False})
    assert not manager.theme_startup_animation()
    manager.disable("screen-theme")
    assert manager.theme_icon_path() is None
    manager.shutdown()


def test_custom_colour_settings_and_text_style(tmp_path):
    manifest = {
        "id": "style-addon",
        "name": "Styling test",
        "version": "1.0.0",
        "api_version": 1,
        "entry": "addon.py",
        "settings": [
            {
                "key": "text_color",
                "type": "color",
                "page": "style",
                "default": "#abcdef",
            }
        ],
    }
    source = (
        "from PyQt6.QtGui import QBrush, QColor\n"
        "def on_text_style(brush, glow):\n"
        "    return QBrush(QColor('#123456')), 0.0\n"
    )
    package = make_zip(tmp_path / "style.zip", manifest, {"addon.py": source})
    manager = AddonManager(tmp_path / "data")
    manager.install(package, enable=True)
    brush, glow = manager.text_style(QBrush(QColor("white")), 1.0)
    assert brush.color() == QColor("#123456")
    assert glow == 0.0
    manager.set_settings("style-addon", {"text_color": "#ff00ff"})
    assert manager.get_settings("style-addon")["text_color"] == "#ff00ff"
    with pytest.raises(AddonError, match="Invalid colour"):
        manager.set_settings("style-addon", {"text_color": "pink"})
    manager.shutdown()


@pytest.mark.parametrize(
    ("callback", "action"),
    [
        ("on_text_style", "style"),
        ("on_text_effects", "text"),
        ("on_hud_active", "active"),
        ("on_render_hud", "hud"),
    ],
)
def test_drawing_failure_disables_addon_once(tmp_path, callback, action):
    manifest = {
        "id": "crashing-render",
        "name": "Crashing render",
        "version": "1.0.0",
        "api_version": 1,
        "entry": "addon.py",
    }
    source = (
        "def " + callback + "(*args):\n"
        "    with open(__file__ + '.count', 'a') as log:\n"
        "        log.write('1')\n"
        "    raise RuntimeError('drawing failed')\n"
    )
    manager = AddonManager(tmp_path / "data")
    manager.install(
        make_zip(tmp_path / "crashing.zip", manifest, {"addon.py": source}),
        enable=True,
    )

    class Painter:
        def __init__(self):
            self.depth = 0

        def save(self):
            self.depth += 1

        def restore(self):
            self.depth -= 1

    painter = Painter()

    def draw():
        if action == "style":
            manager.text_style(QBrush(QColor("white")), 1.0)
        elif action == "text":
            manager.render_text_effects(painter, None)
        elif action == "active":
            manager.hud_active({})
        else:
            manager.render_hud(painter, {})

    draw()
    assert manager.get("crashing-render").enabled is False
    assert manager.errors["crashing-render"] == "drawing failed"
    assert painter.depth == 0
    draw()
    count = manager.root / "crashing-render" / "addon.py.count"
    assert count.read_text() == "1"
    restarted = AddonManager(tmp_path / "data")
    assert restarted.get("crashing-render").enabled is False
    restarted.shutdown()
    manager.shutdown()


def test_legacy_lyric_styling_routes_to_style_without_data_loss(tmp_path):
    manifest = {
        "id": "lyric-styling",
        "name": "Lyric Styling",
        "version": "1.0.0",
        "api_version": 1,
        "entry": "addon.py",
        "settings": [
            {"key": "text_color", "type": "color", "default": "#ffffff"},
            {"key": "glow", "type": "boolean", "default": True},
            {
                "key": "depth",
                "type": "text",
                "default": "2",
                "page": "display",
            },
        ],
    }
    manager = AddonManager(tmp_path / "data")
    manager.install(
        make_zip(tmp_path / "styling.zip", manifest, {"addon.py": ""}),
        enable=True,
    )
    manager.set_settings(
        "lyric-styling", {"text_color": "#aabbcc", "glow": False}
    )
    definitions = manager.setting_definitions("lyric-styling")
    assert [item["page"] for item in definitions] == [
        "style",
        "style",
        "display",
    ]
    assert manager.get_settings("lyric-styling") == {
        "text_color": "#aabbcc",
        "glow": False,
        "depth": "2",
    }
    # The routing is only presentation metadata, not a manifest mutation.
    assert (
        "page"
        not in manager._installed_manifest("lyric-styling")["settings"][0]
    )
    manager.shutdown()
    restarted = AddonManager(tmp_path / "data")
    assert restarted.get_settings("lyric-styling")["text_color"] == "#aabbcc"
    restarted.shutdown()


def test_theme_stylesheet_only_applies_while_enabled(tmp_path):
    manifest = {
        "id": "cats-edition",
        "name": "Cat's Edition Theme",
        "version": "1.1.0",
        "api_version": 1,
        "entry": "addon.py",
        "theme_qss": "cat-theme.qss",
    }
    package = make_zip(
        tmp_path / "cat-theme.zip",
        manifest,
        {"addon.py": "", "cat-theme.qss": "QWidget#Panel { color: #b985ff; }"},
    )
    manager = AddonManager(tmp_path / "data")
    manager.install(package, enable=True)
    assert "#b985ff" in manager.theme_stylesheet()
    manager.disable("cats-edition")
    assert manager.theme_stylesheet() == ""
    manager.shutdown()


def test_theme_stylesheet_rejects_unsafe_filename(tmp_path):
    manifest = {
        "id": "cats-edition",
        "name": "Cat's Edition Theme",
        "version": "1.1.0",
        "api_version": 1,
        "entry": "addon.py",
        "theme_qss": "../unsafe.qss",
    }
    package = make_zip(
        tmp_path / "unsafe-theme.zip", manifest, {"addon.py": ""}
    )
    manager = AddonManager(tmp_path / "data")
    with pytest.raises(AddonError, match="stylesheet filename"):
        manager.peek(package)
    manager.shutdown()


def test_theme_layout_and_accent_are_enabled_only_with_theme(tmp_path):
    manifest = {
        "id": "cats-edition",
        "name": "Cat's Edition Theme",
        "version": "1.3.0",
        "api_version": 1,
        "entry": "addon.py",
        "theme_layout": "sidebar",
        "theme_accent": "#a979ff",
    }
    package = make_zip(
        tmp_path / "cats-edition.zip", manifest, {"addon.py": ""}
    )
    manager = AddonManager(tmp_path / "data")
    manager.install(package, enable=True)
    assert manager.theme_layout() == "sidebar"
    assert manager.theme_accent() == "#a979ff"
    manager.disable("cats-edition")
    assert manager.theme_layout() == "default"
    assert manager.theme_accent() is None
    manager.shutdown()


@pytest.mark.parametrize(
    ("key", "value", "error"),
    [
        ("theme_layout", "arbitrary", "Unsupported theme layout"),
        ("theme_accent", "purple", "Invalid theme accent"),
    ],
)
def test_theme_metadata_rejects_invalid_values(tmp_path, key, value, error):
    manifest = {
        "id": "invalid-theme",
        "name": "Invalid Theme",
        "version": "1.0.0",
        "api_version": 1,
        "entry": "addon.py",
        key: value,
    }
    package = make_zip(
        tmp_path / "invalid-theme.zip", manifest, {"addon.py": ""}
    )
    manager = AddonManager(tmp_path / "data")
    with pytest.raises(AddonError, match=error):
        manager.peek(package)
    manager.shutdown()


def test_theme_ui_metadata_is_supplied_by_enabled_addon(tmp_path):
    ui = {
        "brand": "Sample Edition",
        "subtitle": "MIDNIGHT",
        "header": "FollowTheLyrics — Sample Edition",
        "footer": "Custom theme",
        "home_label": "Now Playing",
        "settings_label": "Settings",
        "now_playing_label": "CURRENT TRACK",
        "lyrics_label": "LIVE LYRICS",
        "background": "#080610",
        "aura": ["#4f1988", "#2c1554", "#43186b"],
    }
    manifest = {
        "id": "sample-theme",
        "name": "Sample Theme",
        "version": "1.0.0",
        "api_version": 1,
        "entry": "addon.py",
        "theme_layout": "sidebar",
        "theme_ui": ui,
    }
    package = make_zip(
        tmp_path / "theme-ui.zip", manifest, {"addon.py": ""}
    )
    manager = AddonManager(tmp_path / "data")
    manager.install(package, enable=True)
    assert manager.theme_ui() == ui
    manager.disable("sample-theme")
    assert manager.theme_ui() == {}
    manager.shutdown()


@pytest.mark.parametrize(
    ("ui", "error"),
    [
        ({"brand": 42}, "Invalid theme UI label"),
        ({"unknown": "value"}, "Invalid theme UI metadata"),
        ({"background": "blue"}, "Invalid theme background"),
        ({"aura": ["#333333"]}, "Invalid theme aura"),
        ({"aura": ["#ffffff", 12, "#000000"]}, "Invalid theme aura"),
    ],
)
def test_invalid_theme_ui_metadata_rejected(tmp_path, ui, error):
    manifest = {
        "id": "invalid-ui-theme",
        "name": "Invalid Theme UI",
        "version": "1.0.0",
        "api_version": 1,
        "entry": "addon.py",
        "theme_layout": "sidebar",
        "theme_ui": ui,
    }
    package = make_zip(
        tmp_path / "invalid-ui-theme.zip", manifest, {"addon.py": ""}
    )
    manager = AddonManager(tmp_path / "data")
    with pytest.raises(AddonError, match=error):
        manager.peek(package)
    manager.shutdown()
