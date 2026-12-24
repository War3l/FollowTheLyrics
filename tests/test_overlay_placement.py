import random

import pytest
from PyQt6.QtCore import QRectF
from PyQt6.QtWidgets import QApplication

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


@pytest.mark.parametrize("mode", ["classic", "edit", "typewriter"])
@pytest.mark.parametrize(
    ("vertical", "highest", "lowest"),
    [("top", 0.0, 0.56), ("middle", 0.2, 0.8), ("bottom", 0.44, 1.0)],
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
