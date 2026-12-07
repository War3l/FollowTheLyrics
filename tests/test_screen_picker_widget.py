"""The optional picker API must be compatible with the native selector."""

from types import SimpleNamespace

from PyQt6.QtWidgets import QApplication
from PyQt6.QtWidgets import QWidget

from followthelyrics.addons.manager import AddonManager


def app():
    return QApplication.instance() or QApplication([])


def test_native_picker_remains_default(tmp_path):
    manager = AddonManager(tmp_path / "data")
    assert manager.screen_picker_widget([], "", lambda value: None) is None


def test_addon_can_supply_screen_widget(tmp_path):
    qt_app = app()
    manager = AddonManager(tmp_path / "data")
    seen = []
    selected = []
    control = QWidget()
    manager.modules["visual-picker"] = SimpleNamespace(
        screen_picker_widget=lambda screens, current, on_select: (
            seen.append((screens, current)),
            on_select("monitor-choice"),
            control,
        )[-1]
    )
    assert (
        manager.screen_picker_widget(
            ["screen-1"], "original", selected.append
        )
        is control
    )
    assert seen == [(["screen-1"], "original")]
    assert selected == ["monitor-choice"]
    control.deleteLater()
    manager.modules.clear()
    assert qt_app is not None


def test_broken_picker_does_not_replace_native_control(tmp_path):
    manager = AddonManager(tmp_path / "data")
    manager.modules["broken-picker"] = SimpleNamespace(
        screen_picker_widget=lambda screens, selected, on_select: "bad"
    )
    assert manager.screen_picker_widget([], "", lambda value: None) is None
    assert "broken-picker" in manager.errors


def test_exception_in_picker_is_caught(tmp_path):
    manager = AddonManager(tmp_path / "data")

    def broken(*args):
        raise RuntimeError("picker failed")

    manager.modules["broken-picker"] = SimpleNamespace(
        screen_picker_widget=broken
    )
    assert manager.screen_picker_widget([], "", lambda value: None) is None
    assert "picker failed" in manager.errors["broken-picker"]
