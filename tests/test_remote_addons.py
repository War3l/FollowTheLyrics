import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest

from followthelyrics.addons.manager import AddonError
from followthelyrics.addons.manager import AddonManager
from followthelyrics.addons.manager import localized
from followthelyrics.playback.remote import PlayerControl

ROOT = Path(__file__).parent.parent / "addons"


def load(folder):
    spec = importlib.util.spec_from_file_location(
        f"test_{folder.replace('-', '_')}", ROOT / folder / "addon.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def manifest(**extra):
    data = {
        "id": "demo-addon",
        "name": "Demo",
        "version": "1.0.0",
        "type": "ftl",
        "api_version": 1,
        "entry": "addon.py",
    }
    data.update(extra)
    return data


def install(tmp_path, code, **extra):
    folder = tmp_path / "addons" / "demo-addon"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps(manifest(**extra)))
    (folder / "addon.py").write_text(code)
    (tmp_path / "addons" / "state.json").write_text(
        json.dumps({"demo-addon": {"enabled": True}})
    )
    return AddonManager(tmp_path)


def test_tab_needs_a_title():
    AddonManager._manifest(manifest(tab={"title": "Mixer"}))
    AddonManager._manifest(manifest(tab={"title": {"en": "Mixer"}}))
    for bad in ({}, {"title": ""}, {"title": "x" * 40}, {"title": {"en": 3}}):
        with pytest.raises(AddonError):
            AddonManager._manifest(manifest(tab=bad))


def test_localized_text_falls_back_to_english():
    value = {"en": "Mixer", "fr": "Mixage"}
    assert localized(value, "fr") == "Mixage"
    assert localized(value, "ja") == "Mixer"
    assert localized("Plain", "fr") == "Plain"


def test_tabs_and_home_widgets_come_from_enabled_addons(tmp_path):
    code = (
        "def tab_widgets(ui):\n    return ['card', None]\n"
        "def home_widget(ui):\n    return 'remote'\n"
    )
    manager = install(
        tmp_path, code, tab={"title": {"en": "Mixer", "fr": "Mixage"}}
    )

    assert manager.tabs("fr") == [("demo-addon", "Mixage", "")]
    assert manager.tab_widgets("demo-addon", None) == ["card"]
    assert manager.home_widgets(None) == [("demo-addon", "remote")]
    assert manager.get("demo-addon").tab


def test_a_broken_ui_hook_is_isolated(tmp_path):
    code = (
        "def tab_widgets(ui):\n    raise RuntimeError('boom')\n"
        "def home_widget(ui):\n    raise RuntimeError('bang')\n"
    )
    manager = install(tmp_path, code, tab={"title": "Mixer"})

    assert manager.tab_widgets("demo-addon", None) == []
    assert manager.home_widgets(None) == []
    assert manager.errors["demo-addon"] == "bang"


def test_addons_reach_the_player(tmp_path):
    code = "api = None\ndef on_enable(a):\n    global api\n    api = a\n"
    manager = install(tmp_path, code)
    manager.player = "player"

    assert manager.modules["demo-addon"].api.player == "player"


class FakeRemote:
    def __init__(self):
        self.calls = []
        self.volume = 0.5

    def capabilities(self, app_id):
        return {"app": app_id or "spotify", "playing": True, "next": True}

    def play_pause(self, app_id):
        self.calls.append(("play_pause", app_id))

    def next(self, app_id):
        self.calls.append(("next", app_id))

    def previous(self, app_id):
        self.calls.append(("previous", app_id))

    def seek(self, app_id, delta):
        self.calls.append(("seek", app_id, delta))

    def get_volume(self, app_id):
        return self.volume

    def set_volume(self, app_id, value):
        self.calls.append(("set_volume", app_id, value))
        self.volume = value

    def close(self):
        self.calls.append(("close",))


class FakeBackend:
    def __init__(self):
        self.remote = FakeRemote()

    def open(self):
        return self.remote


def wait_for(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_player_commands_reach_the_followed_app():
    backend = FakeBackend()
    player = PlayerControl(backend)
    player.REFRESH = 0.02
    player.app_id = "opera"
    player.play_pause()
    player.seek(-10)
    player.next()

    assert wait_for(lambda: len(backend.remote.calls) >= 3)
    assert backend.remote.calls[:3] == [
        ("play_pause", "opera"),
        ("seek", "opera", -10.0),
        ("next", "opera"),
    ]
    assert wait_for(lambda: player.state().get("volume") == 0.5)
    assert player.state()["app"] == "opera"
    player.stop()


def test_volume_is_clamped_and_shown_right_away():
    backend = FakeBackend()
    player = PlayerControl(backend)
    player.REFRESH = 0.02
    assert wait_for(lambda: player.state().get("volume") == 0.5)

    player.set_volume(3)

    assert player.state()["volume"] == 1.0
    assert wait_for(
        lambda: ("set_volume", "spotify", 1.0) in backend.remote.calls
    )
    player.stop()


def test_no_backend_means_no_controls():
    player = PlayerControl(None)
    player.play_pause()

    assert player.state() == {}
    assert player.thread is None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows audio sessions")
def test_audio_sessions_match_player_ids():
    volume = importlib.import_module("followthelyrics.desktop.windows.volume")

    assert volume.app_matches("Spotify.exe", "Spotify.exe")
    assert volume.app_matches(
        "OperaSoftware.OperaGXWebBrowser.1723490480", "opera.exe"
    )
    assert volume.app_matches("MSEdge", "msedge.exe")
    assert not volume.app_matches("308046B0AF4A39CB", "firefox.exe")
    assert not volume.app_matches("", "opera.exe")


def test_mixer_config_for_equalizer_apo(tmp_path):
    eq = load("equalizer")
    settings = eq.clean(
        {
            "gains": [6, 4, 0, 0, 0, 0, 0, 0, -2, 99],
            "bass": 3,
            "treble": 0,
            "preset": "custom",
        }
    )

    text = eq.render_config(settings)

    assert "Preamp: -15.0 dB" in text
    assert "Filter: ON LSC Fc 105 Hz Gain 3.0 dB" in text
    assert "HSC" not in text
    assert "GraphicEQ: 31 6.0; 62 4.0;" in text
    assert "16000 12.0" in text

    off = eq.render_config(dict(settings, enabled=False))
    assert "GraphicEQ" not in off
    assert "Preamp: 0 dB" in off


def test_mixer_includes_its_file_once(tmp_path):
    eq = load("equalizer")
    (tmp_path / "config.txt").write_text("Preamp: -2 dB", encoding="utf-8")

    eq.write_apo(str(tmp_path), eq.default_settings())
    eq.write_apo(str(tmp_path), eq.default_settings())

    main = (tmp_path / "config.txt").read_text(encoding="utf-8")
    assert main.splitlines() == ["Preamp: -2 dB", eq.INCLUDE]
    assert (
        (tmp_path / eq.FILE_NAME)
        .read_text(encoding="utf-8")
        .startswith("# Written by FollowTheLyrics")
    )


def test_bad_saved_mixer_settings_are_reset():
    eq = load("equalizer")
    settings = eq.clean({"gains": "loud", "preset": "nope", "bass": "x"})

    assert settings == eq.default_settings()
