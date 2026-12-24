import types

import pytest

from followthelyrics.playback import covers


def track(album=""):
    return types.SimpleNamespace(album=album)


def play(watch, album, answer, length=60.0):
    watch.restart(track(album), 0.0)
    shown = []
    for step in range(int(length / 0.4)):
        since = round(step * 0.4, 1)
        if watch.due(since):
            fresh = watch.accept(answer(since), since, since)
            if fresh is not None:
                shown.append((since, fresh))
    return shown


def test_next_song_of_the_same_album_shows_the_same_cover():
    watch = covers.CoverWatch()
    assert play(watch, "Album", lambda t: b"cover") == [(0.8, b"cover")]
    assert play(watch, "Album", lambda t: b"cover") == [(0.8, b"cover")]


def test_same_cover_without_an_album_name_is_shown_once_settled():
    watch = covers.CoverWatch()
    play(watch, "", lambda t: b"cover")
    assert play(watch, "", lambda t: b"cover") == [(3.6, b"cover")]


def test_cover_left_by_the_previous_song_is_never_shown():
    watch = covers.CoverWatch()
    play(watch, "One", lambda t: b"one")
    shown = play(watch, "Two", lambda t: b"one" if t < 2 else b"two")
    assert shown == [(2.4, b"two")]


@pytest.mark.parametrize("ready_at", [5.0, 15.0, 35.0])
def test_cover_published_late_is_still_found(ready_at):
    watch = covers.CoverWatch()
    shown = play(watch, "Album", lambda t: b"cover" if t >= ready_at else None)
    assert [data for _, data in shown] == [b"cover"]


def test_a_found_cover_is_not_read_forever():
    reads = []
    play(covers.CoverWatch(), "Album", lambda t: reads.append(t) or b"c")
    assert max(reads) < 4.0


def test_slow_reads_stop_once_the_budget_is_spent():
    watch = covers.CoverWatch()
    watch.restart(track(), 0.0)
    now, reads = 0.0, 0
    while now < 60.0:
        if watch.due(now):
            reads += 1
            watch.accept(None, now, now + 5.0)
            now += 5.0
        now += 0.4
    assert reads == 2
