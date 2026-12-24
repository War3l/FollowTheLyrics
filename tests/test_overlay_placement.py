import random

import pytest
from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QFontInfo
from PyQt6.QtGui import QFontMetricsF
from PyQt6.QtGui import QTransform
from PyQt6.QtWidgets import QApplication

from followthelyrics import fonts
from followthelyrics.config import games
from followthelyrics.config import settings
from followthelyrics.desktop.generic import backend as generic
from followthelyrics.lyrics import model
from followthelyrics.overlay import window


class RecordingWindowing(generic.QtWindowing):
    def __init__(self):
        self.placed = []

    def place_overlay(self, window, x, y, width, height):
        self.placed.append((x, y, width, height))


@pytest.fixture
def overlay():
    app = QApplication.instance() or QApplication([])
    o = window.Overlay(
        dict(settings.DEFAULTS, card=False),
        games.DEFAULT_PROFILES,
        RecordingWindowing(),
        clock=lambda: 0.0,
        rng=random.Random(3),
    )
    o.timer.stop()
    o.top_timer.stop()
    yield o
    o.close()
    app.processEvents()


def geometry_of(o):
    area = o.geometry()
    return (area.x(), area.y(), area.width(), area.height())


def test_hardening_places_the_overlay_where_qt_put_it(overlay):
    overlay.setGeometry(10, 20, 960, 720)
    overlay.harden_window()
    assert overlay.windowing.placed[-1] == (10, 20, 960, 720)


def test_screen_change_places_a_visible_overlay_again(overlay):
    overlay.show()
    overlay.setGeometry(10, 20, 960, 720)
    overlay.windowing.placed.clear()
    overlay.apply_geometry()
    assert overlay.windowing.placed == [geometry_of(overlay)]


def test_hidden_overlay_is_not_placed_on_screen_change(overlay):
    overlay.hide()
    overlay.windowing.placed.clear()
    overlay.apply_geometry()
    assert overlay.windowing.placed == []


LYRICS_AREAS = [("top", 0.0, 0.5), ("middle", 0.25, 0.75), ("bottom", 0.5, 1.0)]


@pytest.mark.parametrize("mode", ["classic", "edit", "typewriter"])
@pytest.mark.parametrize(
    ("vertical", "highest", "lowest"),
    LYRICS_AREAS,
)
def test_lines_stay_in_the_chosen_part_of_the_screen(
    overlay, mode, vertical, highest, lowest
):
    overlay.resize(1920, 1080)
    overlay.cfg.update(mode=mode, vertical=vertical)
    overlay.reset_layout()
    for _ in range(50):
        rect = overlay.place_line(model.Line(1.0, "Monte le son"), []).rect
        assert rect.top() >= 1080 * highest
        assert rect.bottom() <= 1080 * lowest


@pytest.mark.parametrize("vertical", ["top", "middle", "bottom"])
def test_the_column_moves_away_from_a_forbidden_zone(overlay, vertical):
    overlay.resize(1920, 1080)
    overlay.cfg.update(mode="classic", vertical=vertical)
    overlay.reset_layout()
    first = overlay.column_band()
    overlay.zones = [
        QRectF(first.left(), first.center().y() - 5, first.width(), 10)
    ]
    overlay.reset_layout()
    moved = overlay.column_band()
    assert not moved.intersects(overlay.zones[0])
    assert overlay.rect().contains(moved.toAlignedRect())


@pytest.mark.parametrize(("vertical", "highest", "lowest"), LYRICS_AREAS)
def test_a_line_too_big_for_its_area_stays_on_that_side(
    overlay, vertical, highest, lowest
):
    overlay.resize(800, 600)
    overlay.cfg.update(mode="edit", vertical=vertical, scale=1.6)
    overlay.reset_layout()
    line = model.Line(1.0, "Je marche seul dans la nuit et personne ne me voit")
    for _ in range(20):
        rect = overlay.place_line(line, []).rect
        assert 600 * highest <= rect.center().y() <= 600 * lowest
        assert overlay.rect().contains(rect.toAlignedRect())


@pytest.mark.parametrize(("vertical", "highest", "lowest"), LYRICS_AREAS)
def test_the_huge_title_in_game_stays_with_the_lyrics(
    overlay, vertical, highest, lowest
):
    overlay.resize(1920, 1080)
    overlay.cfg.update(vertical=vertical)
    _font, rect = overlay.flash_place("MONTE LE SON", in_game=True)
    assert rect.top() >= 1080 * highest
    assert rect.bottom() <= 1080 * lowest


TILTS_WITH_ALLOWED_OVERLAP = [(-3, 0.04), (0, 0.0), (3, 0.04)]


@pytest.mark.parametrize(("tilt", "allowed_share"), TILTS_WITH_ALLOWED_OVERLAP)
@pytest.mark.parametrize(("vertical", "highest", "lowest"), LYRICS_AREAS)
def test_the_huge_title_out_of_game_leaves_the_lyrics_readable(
    overlay, vertical, highest, lowest, tilt, allowed_share
):
    overlay.resize(1920, 1080)
    overlay.cfg.update(vertical=vertical)
    font, rect = overlay.flash_place("MONTE LE SON", in_game=False)
    metrics = QFontMetricsF(font)
    letters = metrics.tightBoundingRect("MONTE LE SON")
    letters.translate(rect.left(), rect.top() + metrics.ascent())
    center = rect.center()
    tilted = (
        QTransform()
        .translate(center.x(), center.y())
        .rotate(tilt)
        .translate(-center.x(), -center.y())
        .mapRect(letters)
    )
    lyrics = QRectF(0, 1080 * highest, 1920, 1080 * (lowest - highest))
    assert QFontInfo(font).family() == fonts.BUNDLED
    assert overlay.rect().contains(tilted.toAlignedRect())
    assert tilted.intersected(lyrics).height() <= 1080 * allowed_share


@pytest.mark.parametrize("vertical", ["top", "middle", "bottom"])
def test_a_line_too_tall_for_any_area_starts_on_the_screen(overlay, vertical):
    overlay.resize(800, 600)
    overlay.cfg.update(mode="edit", vertical=vertical, scale=2.5)
    overlay.reset_layout()
    line = model.Line(1.0, "Je marche seul dans la nuit " * 9)
    assert overlay.place_line(line, []).rect.top() >= 0


@pytest.mark.parametrize("vertical", ["top", "middle", "bottom"])
def test_a_line_taller_than_its_area_is_not_cut_by_the_screen(
    overlay, vertical
):
    overlay.resize(800, 600)
    overlay.cfg.update(mode="edit", vertical=vertical, scale=2.5)
    overlay.reset_layout()
    line = model.Line(1.0, "Je marche seul dans la nuit " * 4)
    rect = overlay.place_line(line, []).rect
    assert rect.height() > 300
    assert overlay.rect().contains(rect.toAlignedRect())
