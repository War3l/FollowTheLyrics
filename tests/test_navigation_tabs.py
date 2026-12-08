"""Navigation and text quality regression checks."""

import pytest
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication

from followthelyrics.config import settings
from followthelyrics.ui import panel
from followthelyrics.ui import widgets


def test_addon_tabs_get_main_navigation_entries():
    rows = panel.main_pages_with_addons(
        [
            ("music-history", "History", "Your recent listening."),
            ("example-addon", "Example", "Another enabled tab."),
        ]
    )
    keys = [key for key, *_ in rows]
    assert keys.count("addons") == 1
    assert keys.count("addon-music-history") == 1
    assert keys.count("addon-example-addon") == 1
    assert rows[-2][1] == "History"
    assert rows[-2][3:] == ("History", "Your recent listening.")
    assert all(not key.startswith("addon-") for key, *_ in panel.PAGES)


def test_empty_addon_tabs_preserve_core_navigation():
    assert panel.main_pages_with_addons([]) == panel.PAGES


def test_modern_ui_is_opt_in():
    assert settings.DEFAULTS["modern_ui"] is False


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def test_native_ui_fonts_request_antialiasing(app):
    previous = widgets.modern_ui_enabled()
    try:
        widgets.set_modern_ui(False)
        classic = widgets.ui_font(14, QFont.Weight.Medium)
        assert classic.hintingPreference() == (
            QFont.HintingPreference.PreferDefaultHinting
        )
        widgets.set_modern_ui(True)
        font = widgets.ui_font(14, QFont.Weight.Medium)
        assert font.styleStrategy() == QFont.StyleStrategy.PreferAntialias
        assert font.hintingPreference() == (
            QFont.HintingPreference.PreferVerticalHinting
        )
        assert font.pixelSize() == 14
    finally:
        widgets.set_modern_ui(previous)
