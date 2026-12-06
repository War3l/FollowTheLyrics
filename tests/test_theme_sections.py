"""Opt-in theme sections must not force a full application reskin."""

import json
import zipfile

import pytest

from followthelyrics.addons.manager import AddonError
from followthelyrics.addons.manager import AddonManager


def install_theme(tmp_path, *, sections=None, parts=None):
    sections = sections or {
        "sidebar": "skin_sidebar",
        "track": "skin_track",
        "accent": "skin_accent",
    }
    parts = parts or {
        "sidebar": "sidebar.qss",
        "track": "track.qss",
    }
    manifest = {
        "id": "test-theme",
        "name": "Test Theme",
        "api_version": 1,
        "type": "ftl",
        "version": "1.0",
        "entry": "addon.py",
        "theme_layout": "sidebar",
        "theme_accent": "#ae79ff",
        "theme_sections": sections,
        "theme_qss_parts": parts,
        "settings": [
            {
                "key": key,
                "type": "boolean",
                "default": True,
                "page": "general",
            }
            for key in ("skin_sidebar", "skin_track", "skin_accent")
        ],
    }
    package = tmp_path / "theme.zip"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr("addon.py", "def on_enable(api): pass\n")
        archive.writestr("sidebar.qss", "QFrame#ThemeSidebar { color: red; }")
        archive.writestr("track.qss", "QFrame#ThemeTrackFrame { color: blue; }")
    manager = AddonManager(tmp_path / "data")
    manager.install(package, enable=True)
    return manager


def test_theme_sections_can_be_disabled_independently(tmp_path):
    manager = install_theme(tmp_path)
    assert manager.theme_layout() == "sidebar"
    assert manager.theme_accent() == "#ae79ff"
    assert "ThemeSidebar" in manager.theme_stylesheet()
    assert "ThemeTrackFrame" in manager.theme_stylesheet()
    manager.set_settings("test-theme", {"skin_sidebar": False})
    assert manager.theme_layout() == "default"
    assert "ThemeSidebar" not in manager.theme_stylesheet()
    assert "ThemeTrackFrame" in manager.theme_stylesheet()
    manager.set_settings("test-theme", {"skin_track": False})
    assert manager.theme_stylesheet() == ""
    manager.set_settings("test-theme", {"skin_accent": False})
    assert manager.theme_accent() is None
    manager.set_settings("test-theme", {"skin_sidebar": True})
    assert manager.theme_layout() == "sidebar"
    assert "ThemeSidebar" in manager.theme_stylesheet()
    restarted = AddonManager(tmp_path / "data")
    assert restarted.theme_layout() == "sidebar"
    assert "ThemeTrackFrame" not in restarted.theme_stylesheet()


def test_theme_sections_must_reference_boolean_settings(tmp_path):
    with pytest.raises(AddonError, match="theme section"):
        install_theme(tmp_path, sections={"sidebar": "missing"})


def test_theme_stylesheets_reject_unsafe_paths(tmp_path):
    with pytest.raises(AddonError, match="theme stylesheet sections"):
        install_theme(tmp_path, parts={"sidebar": "../escape.qss"})
