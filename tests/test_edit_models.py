import random

import pytest
from PyQt6.QtCore import QRectF
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication
from PyQt6.QtWidgets import QWidget

from followthelyrics.config import games
from followthelyrics.config import settings
from followthelyrics.desktop.generic import backend as generic
from followthelyrics.lyrics import demo_song
from followthelyrics.lyrics import model
from followthelyrics.overlay import edit_models
from followthelyrics.overlay import window


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


@pytest.fixture
def make():
    app = QApplication.instance() or QApplication([])
    made = []

    def build(kind, lines=None, **cfg):
        clock = Clock()
        o = window.Overlay(
            dict(settings.DEFAULTS, card=False, edit_model=kind, **cfg),
            games.DEFAULT_PROFILES,
            generic.QtWindowing(),
            clock=clock,
            rng=random.Random(3),
        )
        o.timer.stop()
        o.top_timer.stop()
        o.setGeometry(0, 0, 1280, 720)
        o.update_zones()
        o.on_track(demo_song.demo_track(0.0))
        o.on_lyrics(
            o.track_key, demo_song.DEMO_LINES if lines is None else lines
        )
        o.alpha = 1.0
        made.append(o)
        return o, clock

    yield build
    for o in made:
        o.close()
    app.processEvents()


def paint(o):
    image = QImage(1280, 720, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    o.render(image, flags=QWidget.RenderFlag.DrawChildren)
    return image


def painted(image):
    return any(image.constBits().asstring(image.sizeInBytes()))


def test_the_original_edit_mode_stays_the_default(make):
    o, _ = make(settings.DEFAULTS["edit_model"])
    assert settings.DEFAULTS["edit_model"] == "original"
    assert o.edit_model() is None


def test_models_only_apply_to_the_edit_mode(make):
    o, _ = make("block", mode="classic")
    assert o.edit_model() is None


@pytest.mark.parametrize("kind", list(edit_models.MODELS))
def test_a_whole_song_plays(make, kind):
    o, clock = make(kind, translation=True)
    seen = 0
    while clock.now < demo_song.DEMO_LENGTH:
        clock.now += 0.1
        o.tick(0.1)
        seen += painted(paint(o))
    assert seen > 150


@pytest.mark.parametrize("kind", list(edit_models.MODELS))
def test_words_show_up_one_by_one(make, kind):
    o, _ = make(kind)
    idx = next(i for i, line in enumerate(o.lines) if line.text)
    plan = o.place_line(o.lines[idx], []).plan
    starts = [piece.word.start for piece in plan.pieces]
    assert starts == sorted(starts)
    assert " ".join(p.word.text for p in plan.pieces) == o.lines[idx].text
    assert plan.leave > starts[-1]


@pytest.mark.parametrize("kind", list(edit_models.MODELS))
def test_words_do_not_overlap(make, kind):
    o, _ = make(kind)
    for line in o.lines:
        if not line.text:
            continue
        rects = [p.rect for p in o.place_line(line, []).plan.pieces]
        for i, one in enumerate(rects):
            for other in rects[i + 1 :]:
                common = one.intersected(other)
                assert common.width() < 0.05 or common.height() < 0.25


def test_the_side_setting_moves_the_block(make):
    middles = []
    for side in ("left", "center", "right"):
        o, _ = make("block", edit_side=side)
        middles.append(o.place_line(o.lines[1], []).ax)
    assert middles == sorted(middles)
    assert middles[0] < 640 < middles[2]


def test_the_block_avoids_forbidden_zones(make):
    o, _ = make("block")
    o.zones = [QRectF(700, 0, 580, 720)]
    rect = o.place_line(o.lines[1], []).rect
    assert not rect.intersects(o.zones[0])


def extent(o, kind):
    heights = []
    for line in o.lines:
        if not line.text:
            continue
        plan = o.place_line(line, []).plan
        box = list(edit_models.bounds_until(plan.pieces))[-1]
        unit = plan.unit if kind == "paper" else plan.views[-1][2]
        heights.append(box.height() * unit)
    return sum(heights) / len(heights)


@pytest.mark.parametrize("game", ["", *games.DEFAULT_PROFILES["jeux"]])
@pytest.mark.parametrize("kind", list(edit_models.MODELS))
def test_the_size_setting_always_changes_the_size(make, kind, game):
    key = settings.MODEL_SCALES[kind]
    o, _ = make(kind)
    if game:
        o.set_profile(game, games.DEFAULT_PROFILES["jeux"][game])
    found = {}
    for size in (0.3, 0.7, 1.0, 1.3, 1.6):
        o.cfg[key] = size
        found[size] = extent(o, kind)
    assert found[0.3] == pytest.approx(0.3 * found[1.0], rel=0.02)
    assert found[0.7] == pytest.approx(0.7 * found[1.0], rel=0.02)
    assert found[1.3] > 1.15 * found[1.0]
    assert found[1.6] > 1.1 * found[1.3]


@pytest.mark.parametrize("kind", list(edit_models.MODELS))
def test_a_small_model_still_plays_with_a_translation(make, kind):
    o, clock = make(
        kind, translation=True, **{settings.MODEL_SCALES[kind]: 0.3}
    )
    seen = 0
    while clock.now < 12:
        clock.now += 0.1
        o.tick(0.1)
        seen += painted(paint(o))
    assert seen > 60


def test_words_without_timing_are_spread_over_the_line():
    line = model.Line(10.0, "one two three")
    words = edit_models.tokens(line.text)
    starts = edit_models.word_starts(line, words, 13.0)
    assert starts[0] == 10.0
    assert starts == sorted(starts)
    assert starts[-1] < 13.0


def test_long_chinese_and_japanese_lines_are_split():
    parts = edit_models.tokens("\u6b4c" * 10)
    assert [len(text) for text, _ in parts] == [4, 4, 2]
    assert [at for _, at in parts] == [0, 4, 8]


def colourful(image):
    data = image.constBits().asstring(image.sizeInBytes())
    return any(
        max(data[i : i + 3]) - min(data[i : i + 3]) > 40
        for i in range(0, len(data), 4)
    )


def play(o, clock, seconds):
    while clock.now < seconds:
        clock.now += 1 / 30
        o.tick(1 / 30)


@pytest.mark.parametrize("album", [False, True])
def test_the_block_takes_the_album_colours_only_when_asked(make, album):
    assert settings.DEFAULTS["block_album"] is False
    o, clock = make("block", **({"block_album": True} if album else {}))
    o.accent = [QColor(255, 60, 40), QColor(60, 90, 255), QColor(255, 180, 60)]
    seen = False
    while clock.now < 12:
        play(o, clock, clock.now + 0.5)
        seen = seen or colourful(paint(o))
    assert seen is album


def test_sliced_words_keep_the_album_colours(make):
    o, _ = make("block", block_album=True)
    o.accent = [QColor(255, 60, 40), QColor(60, 90, 255), QColor(255, 180, 60)]
    block = o.edit_model()
    heavy, _, _ = block.stamp("NIGHT", True, block.ink(True, 2.0))
    light, _, _ = block.stamp("NIGHT", False, block.ink(False, 2.0))
    assert colourful(heavy)
    assert not colourful(light)
    o.accent = [QColor(40, 220, 90), QColor(240, 220, 40), QColor(40, 200, 240)]
    other, _, _ = block.stamp("NIGHT", True, block.ink(True, 2.0))
    assert other != heavy


def test_an_unknown_model_falls_back_to_the_original(make):
    o, _ = make("missing")
    assert o.edit_model() is None
