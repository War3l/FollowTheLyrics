"""Native Style colour choices from third-party add-on manifests."""

import json
import zipfile

import pytest

from followthelyrics.addons.manager import AddonError
from followthelyrics.addons.manager import AddonManager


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


def test_native_color_choice_is_registered_and_persisted(tmp_path):
    manager = AddonManager(tmp_path / "data")
    manager.install(make_styling_zip(tmp_path), enable=True)
    choice = manager.inline_color_choices()[0]
    assert choice["addon_id"] == "test-colors"
    assert choice["setting"] == "custom_color"
    assert choice["value"] == "#abcdef"
    assert choice["active"] is False
    manager.set_settings(
        "test-colors",
        {"custom_color": "#123456", "use_custom_color": True},
    )
    choice = manager.inline_color_choices()[0]
    assert choice["value"] == "#123456"
    assert choice["active"] is True
    restarted = AddonManager(tmp_path / "data")
    assert restarted.inline_color_choices()[0]["active"] is True
    restarted.disable("test-colors")
    assert restarted.inline_color_choices() == []


def test_color_placement_requires_a_color_setting(tmp_path):
    archive = make_styling_zip(
        tmp_path, change=lambda options: options[0].update(type="text")
    )
    with pytest.raises(AddonError, match="placement"):
        AddonManager(tmp_path / "data").install(archive)


def test_native_color_choice_requires_boolean_activation(tmp_path):
    archive = make_styling_zip(
        tmp_path,
        change=lambda options: options[0].update(
            active_setting="does_not_exist"
        ),
    )
    with pytest.raises(AddonError, match="activation"):
        AddonManager(tmp_path / "data").install(archive)
