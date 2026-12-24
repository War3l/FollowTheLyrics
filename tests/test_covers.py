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


def test_the_right_cover_replaces_the_one_left_by_the_previous_song():
    watch = covers.CoverWatch()
    play(watch, "One", lambda t: b"one")
    shown = play(watch, "Two", lambda t: b"one" if t < 2 else b"two")
    assert shown == [(2.4, b"two")]


def test_the_cover_of_another_album_is_never_shown():
    watch = covers.CoverWatch()
    play(watch, "One", lambda t: b"one")
    assert play(watch, "Two", lambda t: b"one") == []


@pytest.mark.parametrize("ready_at", [5.0, 15.0, 35.0])
def test_cover_published_late_is_still_found(ready_at):
    watch = covers.CoverWatch()
    shown = play(watch, "Album", lambda t: b"cover" if t >= ready_at else None)
    assert [data for _, data in shown] == [b"cover"]


def test_a_found_cover_is_not_read_forever():
    reads = []
    play(covers.CoverWatch(), "Album", lambda t: reads.append(t) or b"c")
    assert max(reads) < 4.0


def read_starts(answer, lasting):
    watch = covers.CoverWatch()
    watch.restart(track("Album"), 0.0)
    now, starts = 0.0, []
    while now < 60.0:
        if watch.due(now):
            starts.append(round(now, 1))
            watch.accept(answer, now, now + lasting)
            now += lasting
        now += 0.4
    return starts


@pytest.mark.parametrize("answer", [None, b"cover"])
@pytest.mark.parametrize("lasting", [0.5, 1.0, 5.0])
def test_slow_reads_never_hold_the_loop_more_than_twice(answer, lasting):
    starts = read_starts(answer, lasting)
    assert len(starts) == 2
    assert starts[1] >= 3.5


def test_quick_reads_keep_looking_for_a_missing_cover():
    assert len(read_starts(None, 0.1)) == len(covers.READS)
