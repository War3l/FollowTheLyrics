import importlib.util
import json
import struct
import time
from pathlib import Path

import pytest

ADDON = (
    Path(__file__).parent.parent / "addons" / "discord-presence" / "addon.py"
)
spec = importlib.util.spec_from_file_location("discord_addon", ADDON)
dp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dp)


def song(playing=True, position=40.0, duration=200.0, title="Monte le son"):
    return {
        "title": title,
        "artist": "Encore une fois",
        "album": "Le disque",
        "duration": duration,
        "position": position,
        "playing": playing,
        "app": "spotify",
        "key": "k",
    }


class FakePipe:
    def __init__(self):
        self.sent = []
        self.inbox = b""

    def reply(self, op, payload):
        data = json.dumps(payload).encode()
        self.inbox += struct.pack("<II", op, len(data)) + data

    def write(self, data):
        op, size = struct.unpack("<II", data[:8])
        self.sent.append((op, json.loads(data[8 : 8 + size])))
        if op == 0:
            self.reply(1, {"evt": "READY"})
        else:
            self.reply(1, {"evt": None, "cmd": "SET_ACTIVITY"})

    def read(self, size):
        out, self.inbox = self.inbox[:size], self.inbox[size:]
        return out

    def close(self):
        self.closed = True


def test_listening_shows_cover_track_album_and_one_github_button():
    activity = dp.build_activity(song(), "https://img.example/c.jpg", 1000.0)

    assert activity["type"] == dp.LISTENING
    assert activity["details"] == "Monte le son"
    assert activity["state"] == "Encore une fois"
    assert activity["timestamps"] == {"start": 960_000, "end": 1_160_000}
    assert activity["assets"] == {
        "large_image": "https://img.example/c.jpg",
        "large_text": "Le disque",
        "small_image": dp.LOGO_URL,
        "small_text": dp.NAME,
    }
    assert activity["buttons"] == [
        {"label": "Links", "url": dp.LINKS_URL},
    ]


def test_no_cover_keeps_the_logo():
    activity = dp.build_activity(song(), None, 1000.0)

    assert activity["assets"]["large_image"] == dp.LOGO_URL


def test_nothing_shown_when_paused_or_idle():
    assert dp.build_activity(song(playing=False)) is None
    assert dp.build_activity(None) is None
    assert dp.build_activity(song(title="")) is None


def test_long_titles_are_cut_for_discord():
    activity = dp.build_activity(song(title="x" * 300), None, 1000.0)

    assert len(activity["details"]) == dp.TEXT_MAX


def test_small_clock_drift_does_not_resend():
    a = dp.build_activity(song(), None, 1000.0)
    b = dp.build_activity(song(), None, 1001.0)
    c = dp.build_activity(song(), None, 1010.0)

    assert dp.same_activity(a, b)
    assert not dp.same_activity(a, c)


def test_ipc_paths_per_platform():
    assert dp.candidate_paths({}, "win32")[0] == r"\\?\pipe\discord-ipc-0"
    linux = dp.candidate_paths({"XDG_RUNTIME_DIR": "/run/user/1000"}, "linux")
    assert "/run/user/1000/discord-ipc-0" in [
        p.replace("\\", "/") for p in linux
    ]
    assert any(
        "app/com.discordapp.Discord" in p.replace("\\", "/") for p in linux
    )


def test_handshake_then_activity_frames():
    t = FakePipe()
    dp.handshake(t, "123")
    dp.send_activity(t, {"details": "x"})

    assert t.sent[0] == (0, {"v": 1, "client_id": "123"})
    op, payload = t.sent[1]
    assert op == 1
    assert payload["cmd"] == "SET_ACTIVITY"
    assert payload["args"]["activity"] == {"details": "x"}


def wait_for(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_presence_sends_then_clears_on_pause(monkeypatch):
    monkeypatch.setattr(dp, "MIN_GAP", 0.0)
    t = FakePipe()

    def connect(app_id):
        dp.handshake(t, app_id)
        return t

    presence = dp.Presence("123", lambda m: None, connect=connect)
    presence.find = lambda title, artist: None
    presence.set_track(song())
    assert wait_for(
        lambda: any(
            op == 1 and p["args"]["activity"] is not None for op, p in t.sent
        )
    )

    presence.set_track(song(playing=False))
    assert wait_for(lambda: t.sent[-1][1]["args"]["activity"] is None)
    presence.shutdown()


def itunes(*items):
    def fetch(url):
        fetch.url = url
        return {"results": list(items)}

    return fetch


def test_cover_found_on_itunes_in_large_size():
    fetch = itunes(
        {
            "trackName": "Monte le son (Remix)",
            "artistName": "Encore une fois",
            "artworkUrl100": "https://img.example/a/100x100bb.jpg",
        }
    )

    cover = dp.find_cover("Monte le son", "Encore une fois", fetch)

    assert cover == "https://img.example/a/512x512bb.jpg"
    assert "Monte+le+son" in fetch.url


def test_wrong_song_gives_no_cover():
    fetch = itunes(
        {
            "trackName": "Autre chanson",
            "artistName": "Encore une fois",
            "artworkUrl100": "https://img.example/b/100x100bb.jpg",
        }
    )

    assert dp.find_cover("Monte le son", "Encore une fois", fetch) is None


def idle_presence():
    presence = dp.Presence.__new__(dp.Presence)
    presence.covers = {}
    presence.log = lambda m: None
    return presence


def test_player_cover_url_is_used_without_lookup():
    presence = idle_presence()
    presence.find = lambda t, a: pytest.fail("no lookup expected")

    track = dict(song(), art_url="https://player.example/cover.jpg")

    assert presence.cover_for(track) == "https://player.example/cover.jpg"


def test_lookups_are_cached_and_failures_retry():
    calls = []
    presence = idle_presence()

    def find(title, artist):
        calls.append(title)
        raise OSError("offline")

    presence.find = find
    assert presence.cover_for(song()) is None
    presence.find = lambda t, a: calls.append(t) or "https://img.example/d.jpg"
    presence.cover_for(song())
    presence.cover_for(song())
    assert calls == ["Monte le son", "Monte le son"]


def test_app_id_from_settings_or_default(tmp_path):
    api = type("Api", (), {"data_dir": str(tmp_path)})()
    assert dp.read_app_id(api) == dp.APP_ID
    (tmp_path / "settings.json").write_text(
        '{"client_id": "123456789012345678"}'
    )
    assert dp.read_app_id(api) == "123456789012345678"


def test_title_and_artist_are_cleaned_for_the_search():
    assert dp.bare_title("Blood In Your Eyes (from GTAVI: The Album)") == (
        "Blood In Your Eyes"
    )
    assert dp.bare_title("TAVI TAVI (Slowed) [Remix]") == "TAVI TAVI"
    assert dp.first_artist("Tove Lo et Grand Theft Auto VI") == "Tove Lo"
    assert dp.first_artist("DJ Javi26, dimeohs et ToufG") == "DJ Javi26"
    assert dp.first_artist("Artiste - Topic") == "Artiste"


def test_deezer_cover_comes_first():
    def fetch(url):
        if url.startswith(dp.DEEZER_URL):
            return {
                "data": [
                    {
                        "title": "Blood In Your Eyes (from GTAVI: The Album)",
                        "artist": {"name": "Tove Lo"},
                        "album": {"cover_xl": "https://img.example/dz.jpg"},
                    }
                ]
            }
        pytest.fail("iTunes should not be asked")

    cover = dp.find_cover(
        "Blood In Your Eyes (from GTAVI: The Album)",
        "Tove Lo et Grand Theft Auto VI",
        fetch,
    )

    assert cover == "https://img.example/dz.jpg"


def test_itunes_is_asked_when_deezer_is_down():
    def fetch(url):
        if url.startswith(dp.DEEZER_URL):
            raise OSError("offline")
        return {
            "results": [
                {
                    "trackName": "Monte le son",
                    "artistName": "Encore une fois",
                    "artworkUrl100": "https://img.example/e/100x100bb.jpg",
                }
            ]
        }

    cover = dp.find_cover("Monte le son", "Encore une fois", fetch)

    assert cover == "https://img.example/e/512x512bb.jpg"


def test_both_services_down_is_an_error():
    def fetch(url):
        raise OSError("offline")

    with pytest.raises(OSError):
        dp.find_cover("Monte le son", "Encore une fois", fetch)


def test_single_shows_the_app_instead_of_the_title_twice():
    single = dict(
        song(title="Blood In Your Eyes (from GTAVI: The Album)"),
        album="Blood In Your Eyes (from GTAVI: The Album)",
    )
    no_album = dict(song(), album="")

    for track in (single, no_album):
        activity = dp.build_activity(track, None, 1000.0)
        assert activity["assets"]["large_text"] == dp.TAGLINE


def test_youtube_titles_with_the_artist_are_also_tried():
    tries = dp.candidates(
        "Larry - Woin Woin (Clip officiel) ft. RK", "LarryOfficiel"
    )

    assert ("Woin Woin", "Larry") in tries
    assert dp.candidates("Fat Lip", "Sum 41") == [("Fat Lip", "Sum 41")]
