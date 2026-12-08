"""Registry and manifest tests for native add-on settings slots."""

import json
import zipfile

import pytest

from followthelyrics.addons.manager import AddonError
from followthelyrics.addons.manager import AddonManager
from followthelyrics.addons.ui_slots import UI_SLOT_TYPES
from followthelyrics.addons.ui_slots import UISlotRegistry


def make_styling_zip(tmp_path, *, change=None):
    settings = [
        {
            "key": "custom_color",
            "type": "color",
            "label": "Custom colour",
            "default": "#abcdef",
            "page": "style",
            "placement": "style.colors",
            "active_setting": "use_custom_color",
        },
        {
            "key": "use_custom_color",
            "type": "boolean",
            "default": False,
            "hidden": True,
        },
        {
            "key": "glow",
            "type": "boolean",
            "default": True,
            "page": "style",
            "placement": "style.animation",
        },
    ]
    if change:
        change(settings)
    manifest = {
        "id": "test-colors",
        "name": "Custom colors",
        "version": "1.0.0",
        "type": "ftl",
        "api_version": 1,
        "entry": "addon.py",
        "settings": settings,
    }
    filename = tmp_path / "addon.zip"
    with zipfile.ZipFile(filename, "w") as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr("addon.py", "def on_enable(api): pass\n")
    return filename


def test_slot_registry_rejects_unknown_and_duplicate_targets():
    registry: UISlotRegistry[object] = UISlotRegistry()
    widget = object()
    assert registry.register("display.placement", widget) is widget
    assert registry.get("display.placement") is widget
    assert registry.get("music.lyrics") is None
    assert list(registry.entries()) == [("display.placement", widget)]
    with pytest.raises(ValueError, match="already registered"):
        registry.register("display.placement", object())
    with pytest.raises(ValueError, match="Unknown"):
        registry.register("unregistered.slot", object())


@pytest.mark.parametrize(
    "slot",
    [
        "display.placement",
        "display.highlights",
        "display.now_playing",
        "music.sources",
        "music.web",
        "music.lyrics",
        "games.current",
        "games.setup",
        "games.tips",
        "general.startup",
        "general.language",
        "general.installation",
        "general.updates",
        "general.about",
        "style.animation",
        "style.font",
    ],
)
def test_manifest_accepts_named_row_slots(tmp_path, slot):
    def edit(options):
        options[2]["placement"] = slot

    manager = AddonManager(tmp_path / "data")
    manager.install(make_styling_zip(tmp_path, change=edit), enable=True)
    assert UI_SLOT_TYPES[slot] == "rows"
    assert manager.setting_definitions("test-colors")[2]["placement"] == slot


def test_manifest_rejects_unregistered_slots(tmp_path):
    with pytest.raises(AddonError, match="placement"):
        AddonManager(tmp_path / "data").install(
            make_styling_zip(
                tmp_path,
                change=lambda options: options[2].update(
                    placement="music.nonexistent"
                ),
            )
        )


def test_native_colour_slot_is_still_type_restricted(tmp_path):
    def edit(options):
        options[2]["placement"] = "style.colors"

    with pytest.raises(AddonError, match="placement"):
        AddonManager(tmp_path / "data").install(
            make_styling_zip(tmp_path, change=edit)
        )


def test_all_supported_slot_types_are_known():
    assert set(UI_SLOT_TYPES.values()) == {"rows", "colors"}
