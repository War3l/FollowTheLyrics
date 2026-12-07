"""Home playback visuals stay configurable and paint safely."""

import json

import pytest
from PyQt6.QtWidgets import QApplication

from followthelyrics.config import settings
from followthelyrics.ui.widgets import Equalizer
from followthelyrics.ui.widgets import ProgressView


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("mode", ["bars", "wave", "off"])
@pytest.mark.parametrize("speed", ["calm", "normal", "lively"])
def test_home_activity_modes_render(app, mode, speed):
    indicator = Equalizer()
    indicator.configure(mode, speed)
    indicator.playing = True
    assert indicator.mode == mode
    assert indicator.speed == speed
    assert not indicator.grab().isNull()


@pytest.mark.parametrize("style", ["smooth", "minimal", "segments"])
@pytest.mark.parametrize("time_display", ["elapsed", "remaining", "off"])
def test_home_progress_modes_render(app, style, time_display):
    progress = ProgressView()
    progress.setFixedWidth(480)
    progress.configure(style, time_display)
    progress.set_values(90, 180)
    assert progress.progress_style == style
    assert progress.time_display == time_display
    assert not progress.grab().isNull()
    progress.set_values(0, 0)
    assert not progress.grab().isNull()


def test_home_visuals_reject_invalid_settings(tmp_path, monkeypatch):
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(
        json.dumps(
            {
                "home_visualizer": "infinite",
                "home_visualizer_speed": -3,
                "home_progress_style": "rainbow",
                "home_progress_time": "nonsense",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(settings, "CONFIG_PATH", str(cfg_path))
    result = settings.load_config()
    for key in (
        "home_visualizer",
        "home_visualizer_speed",
        "home_progress_style",
        "home_progress_time",
    ):
        assert result[key] == settings.DEFAULTS[key]


def test_home_visuals_preserve_selected_settings(tmp_path, monkeypatch):
    cfg_path = tmp_path / "config.json"
    monkeypatch.setattr(settings, "CONFIG_PATH", str(cfg_path))
    cfg = settings.load_config()
    cfg.update(
        {
            "home_visualizer": "wave",
            "home_visualizer_speed": "calm",
            "home_progress_style": "segments",
            "home_progress_time": "remaining",
        }
    )
    settings.save_config(cfg)
    loaded = settings.load_config()
    for key in (
        "home_visualizer",
        "home_visualizer_speed",
        "home_progress_style",
        "home_progress_time",
    ):
        assert loaded[key] == cfg[key]
