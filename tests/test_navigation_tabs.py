"""Navigation and text quality regression checks."""

from types import SimpleNamespace

import pytest
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication
from PyQt6.QtWidgets import QHBoxLayout
from PyQt6.QtWidgets import QScrollArea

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


def test_classic_topbar_uses_original_layout(app):
    previous = widgets.modern_ui_enabled()
    try:
        widgets.set_modern_ui(False)
        fake = SimpleNamespace(
            _own_frame=False,
            refresh_brand_logo=lambda: None,
            go_main=lambda key: None,
            on_master=lambda value: None,
        )
        fake.build_classic_topbar = (
            lambda: panel.Panel.build_classic_topbar(fake)
        )
        bar = panel.Panel.build_topbar(fake)
        assert isinstance(bar.layout(), QHBoxLayout)
        assert not bar.findChildren(QScrollArea)
        assert not bar.findChildren(widgets.NavScrollButton)
        assert not bar.findChildren(widgets.NavSurface)
        assert not fake.nav.spacious
        assert fake.nav.H == 46
        assert [item[0] for item in fake.nav.items] == [
            item[0] for item in panel.PAGES
        ]
    finally:
        widgets.set_modern_ui(previous)
