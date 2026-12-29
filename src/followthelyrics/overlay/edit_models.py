import itertools
import math
import random
import re
import zlib
from collections import OrderedDict
from dataclasses import dataclass
from dataclasses import field

import numpy as np
from PyQt6.QtCore import QPointF
from PyQt6.QtCore import QRectF
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QBrush
from PyQt6.QtGui import QColor
from PyQt6.QtGui import QFont
from PyQt6.QtGui import QFontDatabase
from PyQt6.QtGui import QFontMetricsF
from PyQt6.QtGui import QImage
from PyQt6.QtGui import QPainter
from PyQt6.QtGui import QPainterPath
from PyQt6.QtGui import QPen
from PyQt6.QtGui import QTransform

from followthelyrics.overlay import animation
from followthelyrics.overlay import effects

PROBE = 200

LIGHT_FONTS = ("Bahnschrift", "DIN Alternate", "Barlow", "DejaVu Sans")

HEAVY_FONTS = ("Impact", "Anton", "Oswald", "League Gothic", "DejaVu Sans")

HAND_FONTS = ("Ink Free", "Segoe Print", "Comic Neue", "Comic Sans MS")

HEAVY_STRETCH = 1.14

HAND_STRETCH = 0.9

ROW_GAP = 0.45

WORD_GAP = 0.42

CJK = re.compile(r"[぀-ヿ㐀-鿿가-힯]")

CJK_CHUNK = 4

LINGER = 1.5

SPRITE_CACHE = 240

PAPER_DETAIL = 44


@dataclass(slots=True)
class Word:
    text: str
    start: float
    score: float = 0.0


@dataclass(slots=True)
class Piece:
    word: Word
    rect: QRectF
    size: float
    heavy: bool = False
    upright: bool = False
    enter: str = "punch"
    angle: float = 0.0
    seed: int = 0


@dataclass(slots=True)
class Plan:
    pieces: list[Piece]
    views: list[tuple[float, float, float]]
    leave: float
    seed: int
    unit: float = 1.0
    yaw: float = 0.0
    roll: float = 0.0
    slices: dict[int, float] = field(default_factory=dict)


def pick_family(names):
    known = set(QFontDatabase.families())
    for name in names:
        if name in known:
            return name
    return effects.family_or_default("")


def tokens(text):
    out: list[tuple[str, int]] = []
    for match in re.finditer(r"\S+", text):
        word, at = match.group(), match.start()
        if len(word) > CJK_CHUNK + 1 and CJK.search(word):
            out.extend(
                (word[i : i + CJK_CHUNK], at + i)
                for i in range(0, len(word), CJK_CHUNK)
            )
        else:
            out.append((word, at))
    return out


def word_starts(line, words, following):
    if line.chars and len(line.chars) == len(line.text):
        return [line.chars[at][0] for _, at in words]
    room = max(0.4, following - line.time)
    total = min(room * 0.72, 0.34 * len(words))
    weights = [len(word) + 2 for word, _ in words]
    span = sum(weights)
    out, done = [], 0
    for weight in weights:
        out.append(line.time + total * done / span)
        done += weight
    return out


def settle(views, starts, pos, lead, length):
    state = list(views[0])
    for k in range(1, len(views)):
        t = animation.clamp((pos - starts[k] + lead) / length)
        if t <= 0:
            break
        e = t * t * (3 - 2 * t)
        for i in range(3):
            state[i] += (views[k][i] - views[k - 1][i]) * e
    return state


def bounds_until(pieces):
    box = None
    for piece in pieces:
        box = piece.rect if box is None else box.united(piece.rect)
        yield box


class EditModel:
    scale_key = "scale"
    exit_time = 0.3
    lead = 0.0
    width_share = 0.3
    height_share = 0.46

    def __init__(self, overlay):
        self.overlay = overlay

    def size(self):
        return self.overlay.cfg[self.scale_key]

    def box(self, size):
        o = self.overlay
        return (
            min(o.width() * 0.9, o.width() * self.width_share * size),
            min(o.height() * 0.85, o.height() * self.height_share * size),
        )

    def words(self, idx):
        o = self.overlay
        line = o.lines[idx]
        found = tokens(line.text)
        starts = word_starts(line, found, self.next_time(idx))
        words = [
            Word(word, start, o.word_score(line, word, at, i))
            for i, ((word, at), start) in enumerate(
                zip(found, starts, strict=True)
            )
        ]
        if line.adlib:
            at = line.adlib_time
            last = words[-1].start if words else line.time
            words.append(
                Word(f"({line.adlib})", last + 0.2 if at is None else at)
            )
        return sorted(words, key=lambda w: w.start)

    def next_time(self, idx):
        times = self.overlay.times
        if idx + 1 < len(times):
            return times[idx + 1]
        return times[idx] + 6.0

    def leave_time(self, idx, words):
        last = words[-1].start + 0.3
        end = self.overlay.sung_end(idx) + LINGER
        return max(last, min(self.next_time(idx) - self.lead, end))

    def seed(self, idx):
        line = self.overlay.lines[idx]
        return zlib.crc32(f"{idx}:{line.text}".encode())

    def gone(self, plan, pos):
        return pos > plan.leave + self.exit_time

    def dot_colors(self):
        return self.overlay.colors()


class BlockModel(EditModel):
    scale_key = "block_scale"
    exit_time = 0.17
    lead = 0.12

    def __init__(self, overlay):
        super().__init__(overlay)
        self._paths = {}
        self._shades = OrderedDict()
        self._stamps = OrderedDict()
        self._fonts = {}

    def font(self, heavy):
        font = self._fonts.get(heavy)
        if font is None:
            font = QFont(pick_family(HEAVY_FONTS if heavy else LIGHT_FONTS))
            font.setPixelSize(PROBE)
            if heavy:
                font.setStretch(100)
                if font.family() != "Impact":
                    font.setWeight(QFont.Weight.Black)
            else:
                font.setWeight(QFont.Weight.Bold)
                font.setLetterSpacing(
                    QFont.SpacingType.PercentageSpacing, 118.0
                )
            self._fonts[heavy] = font
        return font

    def glyphs(self, text, heavy):
        key = (text, heavy)
        hit = self._paths.get(key)
        if hit is not None:
            return hit
        font = self.font(heavy)
        cap = QPainterPath()
        cap.addText(QPointF(0, 0), font, "H")
        unit = max(1.0, cap.boundingRect().height())
        path = QPainterPath()
        path.addText(QPointF(0, 0), font, text)
        left = path.boundingRect().left()
        stretch = HEAVY_STRETCH if heavy else 1.0
        path = (
            QTransform()
            .scale(stretch / unit, 1 / unit)
            .translate(-left, 0)
            .map(path)
        )
        if len(self._paths) > 600:
            self._paths.clear()
        self._paths[key] = (path, max(0.2, path.boundingRect().width()))
        return self._paths[key]

    def natural(self, text, heavy):
        return self.glyphs(text, heavy)[1]

    def shade(self, text, heavy):
        key = (text, heavy)
        hit = self._shades.get(key)
        if hit is not None:
            self._shades.move_to_end(key)
            return hit
        path, width = self.glyphs(text, heavy)
        cap, pad = 26.0, 16
        box = path.boundingRect()
        w = int(width * cap) + 2 * pad + 2
        h = int(box.height() * cap) + 2 * pad + 2
        mask = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        mask.fill(Qt.GlobalColor.transparent)
        qp = QPainter(mask)
        qp.setRenderHint(QPainter.RenderHint.Antialiasing)
        qp.translate(pad, pad - box.top() * cap)
        qp.scale(cap, cap)
        qp.fillPath(path, QColor(0, 0, 0))
        qp.end()
        alpha = (
            effects.image_rows(mask)[:, : w * 4]
            .reshape(h, w, 4)[:, :, 3]
            .astype(np.float32)
        )
        alpha = np.clip(effects.gaussian_blur(alpha, 4.0) * 1.1, 0, 255)
        out = np.zeros((h, w, 4), dtype=np.uint8)
        out[..., 3] = alpha
        img = QImage(
            out.tobytes(),
            w,
            h,
            w * 4,
            QImage.Format.Format_ARGB32_Premultiplied,
        ).copy()
        place = QRectF(-pad / cap, box.top() - pad / cap, w / cap, h / cap)
        self._shades[key] = (img, place)
        if len(self._shades) > SPRITE_CACHE:
            self._shades.popitem(last=False)
        return self._shades[key]

    def rows_of(self, words, rng):
        rows: list[list[Word]] = []
        total = sum(len(w.text) for w in words)
        crowded = len(words) > 6
        limit = max(7, math.ceil(total / 5.5))
        for word in words:
            if rows:
                row = rows[-1]
                used = sum(len(w.text) for w in row)
                short = min(len(row[-1].text), len(word.text)) <= 2
                joins = crowded or (short and rng.random() < 0.75)
                if joins and used + len(word.text) <= limit:
                    row.append(word)
                    continue
            rows.append([word])
        return rows

    def row_natural(self, row, heavy):
        return sum(self.natural(w.text.upper(), heavy) for w in row) + (
            WORD_GAP * (0.7 if heavy else 1.2) * (len(row) - 1)
        )

    def put_row(self, pieces, row, x, y, size, heavy):
        gap = WORD_GAP * (0.7 if heavy else 1.2) * size
        for word in row:
            w = self.natural(word.text.upper(), heavy) * size
            pieces.append(Piece(word, QRectF(x, y, w, size), size, heavy))
            x += w + gap

    def layout(self, words, rng):
        pieces: list[Piece] = []
        rest = list(words)
        tiny = None
        if len(rest) > 1 and len(rest[0].text) <= min(4, len(rest[1].text) - 1):
            tiny = rest.pop(0)
        head = rest.pop(0)
        head_w = self.natural(head.text.upper(), False)
        block = animation.clamp(head_w, 3.6, 7.0)
        size = animation.clamp(block / head_w, 1.0, 1.5)
        head_w *= size
        hang = 0.0
        if tiny is not None:
            small = size * 0.56
            w = self.natural(tiny.text.upper(), False) * small
            hang = w + 0.35
            pieces.append(Piece(tiny, QRectF(-hang, 0, w, small), small, False))
        self.put_row(pieces, [head], 0.0, 0.0, size, False)
        y, prev = size + ROW_GAP, size
        rows = self.rows_of(rest, rng)
        light_next = (
            1 < len(rows) + 1 <= 4
            and bool(rows)
            and len(rows[0]) == 1
            and len(rows[0][0].text) <= 5
            and rng.random() < 0.4
        )
        pillar = self.choose_pillar(rows, rng)
        r, count = 0, len(rows)
        while r < count:
            row = rows[r]
            if pillar == (r, "left"):
                y, prev = self.put_left_pillar(pieces, rows, r, y, prev, block)
                r += 3
                continue
            if pillar == (r, "right"):
                y = self.put_right_pillar(pieces, row[0], y)
                r += 1
                continue
            heavy = not (r == 0 and light_next)
            last = r == count - 1
            want = block * animation.lerp(1.0, 1.55, (r + 1) / count)
            natural = self.row_natural(row, heavy)
            most = prev * (2.1 if r == 0 or last else 1.45)
            least = prev * (1.12 if heavy else 1.3)
            size = animation.clamp(want / natural, min(least, 5.0), most)
            if natural * size > block * 1.9:
                size = block * 1.9 / natural
            width = natural * size
            x = 0.0
            if last and width > block:
                x = -min(hang, (width - block) / 2)
            elif last and width < block * 0.75:
                right = max(p.rect.right() for p in pieces)
                x = max(0.0, right - width) if rng.random() < 0.6 else 0.0
            self.put_row(pieces, row, x, y, size, heavy)
            y += size + ROW_GAP
            prev = size
            r += 1
        return pieces

    def choose_pillar(self, rows, rng):
        choices = []
        for r, row in enumerate(rows):
            if len(row) != 1:
                continue
            size = len(row[0].text)
            if 4 <= size <= 8 and r + 2 < len(rows):
                choices.append((r, "left"))
            if r >= 1 and 3 <= size <= 9:
                choices.append((r, "right"))
        if not choices or rng.random() > 0.5:
            return None
        return rng.choice(choices)

    def put_left_pillar(self, pieces, rows, r, y, prev, block):
        word, first, second = rows[r][0], rows[r + 1], rows[r + 2]
        length = self.natural(word.text.upper(), True)
        one = self.row_natural(first, True)
        two = self.row_natural(second, True)
        thick = 1.4
        for _ in range(8):
            room = max(1.6, block * 1.1 - thick - 0.35)
            a = animation.clamp(room / one, prev, prev * 2.1)
            b = animation.clamp(room / two, a * 0.9, a * 1.4)
            tall = a + ROW_GAP + b
            thick = animation.clamp(tall / length, 0.9, 2.4)
        span = length * thick
        pieces.append(
            Piece(
                word,
                QRectF(0, y, thick, span),
                thick,
                True,
                upright=True,
            )
        )
        x = thick + 0.35
        self.put_row(pieces, first, x, y, a, True)
        self.put_row(pieces, second, x, y + a + ROW_GAP, b, True)
        return y + max(tall, span) + ROW_GAP, b

    def put_right_pillar(self, pieces, word, y):
        bottom = y - ROW_GAP
        near = [p for p in pieces if p.rect.bottom() > bottom - 3.5]
        top = min(p.rect.top() for p in near)
        length = self.natural(word.text.upper(), True)
        thick = animation.clamp((bottom - top) * 1.2 / length, 1.7, 3.2)
        span = length * thick
        x = max(p.rect.right() for p in near) + 0.4
        start = min(top, bottom - span) if len(near) < 3 else top
        pieces.append(
            Piece(
                word,
                QRectF(x, start, thick, span),
                thick,
                True,
                upright=True,
            )
        )
        return max(y, start + span + ROW_GAP)

    def plan(self, idx, room):
        words = self.words(idx)
        seed = self.seed(idx)
        rng = random.Random(seed)
        pieces = self.layout(words, rng)
        width, height = room
        most = self.overlay.height() * 0.06 * self.size()
        views = []
        for box in bounds_until(pieces):
            fit = min(width / box.width(), height / box.height(), most)
            views.append((box.center().x(), box.center().y(), fit))
        slices = {}
        for i, piece in enumerate(pieces):
            piece.seed = rng.randrange(1 << 30)
            piece.enter = (
                "type"
                if piece.upright or (not piece.heavy and i)
                else rng.choice(["punch", "punch", "slide", "rise"])
                if piece.heavy
                else "fade"
            )
            if i == len(pieces) - 1 and piece.heavy and not piece.upright:
                piece.enter = "punch"
            if i and piece.heavy and rng.random() < 0.5:
                slices[rng.randrange(i)] = piece.word.start
        side = rng.choice([-1, 1])
        return Plan(
            pieces,
            views,
            self.leave_time(idx, words),
            seed,
            yaw=side * rng.uniform(9, 15),
            roll=rng.uniform(-2.2, 2.2),
            slices=slices,
        )

    def draw(self, p, plan, center, pos, gone):
        out = animation.clamp(gone / self.exit_time) if gone > 0 else 0.0
        if out >= 1:
            return
        starts = [piece.word.start for piece in plan.pieces]
        cx, cy, unit = settle(plan.views, starts, pos, 0.1, 0.26)
        age = max(0.0, pos - starts[0])
        zoom = 1 + 0.012 * min(age, 6.0) + 0.05 * out
        zoom *= 1 + 0.035 * self.overlay.beat_pulse()
        p.save()
        p.translate(center)
        if self.overlay.cfg.get("tilt", True):
            yaw = math.radians(plan.yaw + 3.5 * math.sin(age * 0.7))
            depth = max(200.0, self.overlay.width() * 0.62)
            p.setTransform(
                QTransform(
                    math.cos(yaw),
                    0,
                    math.sin(yaw) / depth,
                    0,
                    1,
                    0,
                    0,
                    0,
                    1,
                ),
                True,
            )
            p.rotate(plan.roll)
        p.scale(unit * zoom, unit * zoom)
        p.translate(-cx, -cy)
        opacity = p.opacity() * (1 - out) ** 0.7
        for i, piece in enumerate(plan.pieces):
            t = pos - piece.word.start
            if t < 0:
                continue
            cut = 0.0
            hit = plan.slices.get(i)
            if hit is not None and 0 <= pos - hit < 0.13:
                cut = 0.16 * (1 - (pos - hit) / 0.13)
            if out:
                cut = 0.12 + 0.35 * out
            self.draw_piece(p, piece, t, opacity, cut, pos, out)
        p.restore()

    def draw_piece(self, p, piece, t, opacity, cut, pos, out):
        path, width = self.glyphs(piece.word.text.upper(), piece.heavy)
        k = animation.clamp(t / 0.18)
        e = 1 - (1 - k) ** 4
        rest = 1 - e
        p.save()
        if piece.upright:
            p.translate(piece.rect.right(), piece.rect.bottom())
            p.rotate(-90)
        else:
            p.translate(piece.rect.left(), piece.rect.bottom())
        p.scale(piece.size, piece.size)
        alpha, trail = 1.0, None
        if piece.enter == "slide":
            p.translate(1.1 * rest, 0)
            trail = (0.5 * rest, 0.0)
            alpha = animation.clamp(k * 3)
        elif piece.enter == "rise":
            p.translate(0, 0.75 * rest)
            trail = (0.0, 0.35 * rest)
            alpha = animation.clamp(k * 2.2)
        elif piece.enter == "punch":
            grow = 1 + 0.32 * rest
            p.translate(width / 2, -0.5)
            p.scale(grow, grow)
            p.translate(-width / 2, 0.5)
            trail = (0.28 * rest, 0.0)
            alpha = animation.clamp(k * 3.5)
        elif piece.enter == "type":
            shown = animation.clamp(t / 0.16)
            if shown < 1:
                p.setClipRect(
                    QRectF(-0.3, -1.6, 0.3 + width * shown, 2.4),
                    Qt.ClipOperation.IntersectClip,
                )
        else:
            alpha = animation.clamp(t / 0.12)
        if out:
            p.translate(0.25 * out * (1 if piece.seed & 1 else -1), 0)
        image, place = self.shade(piece.word.text.upper(), piece.heavy)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setOpacity(opacity * alpha * 0.42)
        p.drawImage(place, image)
        brush = self.ink(piece.heavy, width)
        if self.overlay.addon_manager is not None:
            brush, _ = self.overlay.addon_manager.text_style(brush, 0.0)
        if trail and rest > 0.02:
            p.setOpacity(opacity * alpha * 0.2)
            for step in (-1.0, -0.5, 0.5, 1.0):
                p.fillPath(
                    path.translated(trail[0] * step, trail[1] * step), brush
                )
        p.setOpacity(opacity * alpha)
        if cut > 0.004:
            self.draw_sliced(p, piece, brush, cut, pos)
        else:
            p.fillPath(path, brush)
        p.restore()

    def dot_colors(self):
        if self.overlay.cfg.get("block_album"):
            return self.overlay.accent
        return [QColor(255, 255, 255)] * 3

    def ink(self, heavy, width):
        if heavy and self.overlay.cfg.get("block_album"):
            return self.overlay.album_brush(0.0, width, 0.12)
        return QBrush(QColor(255, 255, 255))

    def stamp(self, text, heavy, brush):
        gradient = brush.gradient()
        if gradient is not None:
            look = tuple((at, c.rgba()) for at, c in gradient.stops())
        elif brush.style() == Qt.BrushStyle.SolidPattern:
            look = brush.color().rgba()
        else:
            brush = QBrush(QColor(255, 255, 255))
            look = brush.color().rgba()
        key = (text, heavy, look)
        hit = self._stamps.get(key)
        if hit is not None:
            self._stamps.move_to_end(key)
            return hit
        path, width = self.glyphs(text, heavy)
        box = path.boundingRect()
        cap = 72.0
        image = QImage(
            int(width * cap) + 4,
            int(box.height() * cap) + 4,
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        image.fill(Qt.GlobalColor.transparent)
        qp = QPainter(image)
        qp.setRenderHint(QPainter.RenderHint.Antialiasing)
        qp.translate(2, 2 - box.top() * cap)
        qp.scale(cap, cap)
        qp.fillPath(path, brush)
        qp.end()
        self._stamps[key] = (image, box.top() - 2 / cap, 1 / cap)
        if len(self._stamps) > SPRITE_CACHE:
            self._stamps.popitem(last=False)
        return self._stamps[key]

    def draw_sliced(self, p, piece, brush, amount, pos):
        image, top, k = self.stamp(piece.word.text.upper(), piece.heavy, brush)
        rng = random.Random(piece.seed ^ int(pos * 24))
        edges = sorted(rng.uniform(0.08, 0.92) for _ in range(4))
        edges = [0.0, *edges, 1.0]
        w, h = image.width(), image.height()
        for a, b in itertools.pairwise(edges):
            p.drawImage(
                QRectF(
                    rng.uniform(-amount, amount) - 2 * k,
                    top + h * k * a,
                    w * k,
                    h * k * (b - a),
                ),
                image,
                QRectF(0, h * a, w, h * (b - a)),
            )


class PaperModel(EditModel):
    scale_key = "paper_scale"
    exit_time = 0.8
    lead = 0.08
    width_share = 0.21
    height_share = 0.38

    def __init__(self, overlay):
        super().__init__(overlay)
        self._sprites = OrderedDict()
        self._family = None

    def font(self):
        if self._family is None:
            self._family = pick_family(HAND_FONTS)
        font = QFont(self._family)
        font.setPixelSize(PROBE)
        return font

    def ink(self, text, px, x=0.0):
        path = QPainterPath()
        path.addText(QPointF(x, 0), self.font(), text)
        k = px / PROBE
        return QTransform().scale(k * HAND_STRETCH, k).map(path)

    def word_size(self, word):
        letters = sum(ch.isalnum() for ch in word.text)
        if word.text.startswith("("):
            return 0.8
        return 0.86 + 0.05 * min(letters, 5) + 0.09 * min(word.score, 3.0)

    def per_row(self, count, rng):
        rows: list[int] = []
        while count > 0:
            if count > 12:
                take = 3
            elif count > 7:
                take = 2
            else:
                take = 2 if rng.random() < 0.45 else 1
            take = min(take, count)
            if rows and take > 1 and rows[-1] == take and count <= 7:
                take = 1
            rows.append(take)
            count -= take
        return rows

    def plan(self, idx, room):
        words = self.words(idx)
        seed = self.seed(idx)
        rng = random.Random(seed)
        pieces: list[Piece] = []
        metrics = QFontMetricsF(self.font())
        y, i, side = 0.0, 0, rng.choice([-1, 1])
        for take in self.per_row(len(words), rng):
            row = words[i : i + take]
            i += take
            sizes = [self.word_size(w) for w in row]
            widths = [
                metrics.horizontalAdvance(w.text) / PROBE * HAND_STRETCH * size
                + 0.42
                for w, size in zip(row, sizes, strict=True)
            ]
            gaps = [rng.uniform(0.25, 0.95) for _ in row]
            total = sum(widths) + sum(gaps[1:])
            if take == 1:
                x = side * rng.uniform(0.35, 1.05) - total / 2
                side = -side
            else:
                x = rng.uniform(-0.3, 0.3) - total / 2
            tall = max(sizes) * 1.12
            for w, size, width, gap in zip(
                row, sizes, widths, gaps, strict=True
            ):
                if w is not row[0]:
                    x += gap
                high = size * 1.02
                top = y + (tall - high) / 2 + rng.uniform(-0.2, 0.2)
                pieces.append(
                    Piece(
                        w,
                        QRectF(x, top, width, high),
                        size,
                        angle=rng.uniform(-12, 12),
                        seed=rng.randrange(1 << 30),
                    )
                )
                x += width
            y += tall + rng.uniform(0.2, 0.42)
        whole = list(bounds_until(pieces))[-1]
        unit = min(
            self.overlay.height() * 0.053 * self.size(),
            room[0] / whole.width(),
            room[1] / whole.height(),
        )
        views = [
            (box.center().x(), box.center().y(), 1.0)
            for box in bounds_until(pieces)
        ]
        return Plan(pieces, views, self.leave_time(idx, words), seed, unit=unit)

    def draw(self, p, plan, center, pos, gone):
        starts = [piece.word.start for piece in plan.pieces]
        cx, cy, _ = settle(plan.views, starts, pos, 0.05, 0.6)
        count = len(plan.pieces)
        gap = min(0.055, 0.45 / max(1, count))
        base = p.opacity()
        beat = 1 + 0.04 * self.overlay.beat_pulse()
        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.translate(center)
        p.scale(plan.unit * beat, plan.unit * beat)
        p.translate(-cx, -cy)
        for i, piece in enumerate(plan.pieces):
            t = pos - piece.word.start
            if t < 0:
                continue
            out = animation.clamp((gone - i * gap) / 0.32) if gone > 0 else 0
            if out >= 1:
                continue
            self.draw_scrap(p, piece, t, out, base, plan.unit)
        p.restore()

    def draw_scrap(self, p, piece, t, out, base, unit):
        turn = 1 if piece.seed & 1 else -1
        k = animation.clamp(t / 0.42)
        e = 1 - (1 - k) ** 3
        rest = 1 - e
        slow = (1 - animation.clamp(t / 0.75)) ** 2
        fall = out * out
        angle = (
            piece.angle
            + turn * 34 * rest
            + 1.3 * math.sin(t * 1.1 + piece.seed % 7)
            + turn * 48 * fall
        )
        size = 1 + 0.26 * slow + 0.08 * fall
        image, wide, high = self.sprite(piece, unit)
        p.save()
        p.setOpacity(base * animation.clamp(0.35 + t / 0.12) * (1 - out) ** 0.8)
        c = piece.rect.center()
        p.translate(c.x() + 0.12 * turn * rest, c.y() + 0.4 * rest + 0.9 * fall)
        p.rotate(angle)
        p.scale(size, size)
        shown = animation.clamp(t / 0.13)
        if shown < 1:
            edge = -wide / 2 + wide * shown
            lean = high * 0.35
            wipe = QPainterPath(QPointF(-wide / 2, -high / 2))
            wipe.lineTo(edge + lean, -high / 2)
            wipe.lineTo(edge - lean, high / 2)
            wipe.lineTo(-wide / 2, high / 2)
            wipe.closeSubpath()
            p.setClipPath(wipe, Qt.ClipOperation.IntersectClip)
        p.drawImage(QRectF(-wide / 2, -high / 2, wide, high), image)
        p.restore()

    def sprite(self, piece, unit):
        px = max(10, round(piece.size * unit * 1.15))
        key = (piece.word.text, px, piece.seed)
        hit = self._sprites.get(key)
        if hit is None:
            hit = self.make_sprite(piece.word.text, px, piece.seed)
            self._sprites[key] = hit
            if len(self._sprites) > SPRITE_CACHE:
                self._sprites.popitem(last=False)
        else:
            self._sprites.move_to_end(key)
        k = piece.size / px
        return hit, hit.width() * k, hit.height() * k

    def paper_shape(self, text, px, seed):
        metrics = QFontMetricsF(self.font())
        body = self.ink(text, px).boundingRect()
        pad = px * 0.58
        w = math.ceil(body.width() + 2 * pad)
        h = math.ceil(body.height() + 2 * pad)
        rng = random.Random(seed)
        mask = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        mask.fill(Qt.GlobalColor.transparent)
        qp = QPainter(mask)
        qp.translate(pad - body.left(), pad - body.top())
        qp.setPen(Qt.PenStyle.NoPen)
        qp.setBrush(QColor(255, 255, 255))
        edge = px * 0.25
        x = 0.0
        for ch in text:
            r = self.ink(ch, px, x).boundingRect()
            x += metrics.horizontalAdvance(ch)
            if r.isEmpty():
                continue
            if r.height() < px * 0.3:
                r.adjust(0, -px * 0.08, 0, px * 0.08)
            j = [rng.uniform(0.75, 1.25) * edge for _ in range(4)]
            qp.drawRect(r.adjusted(-j[0], -j[1], j[2], j[3]))
        qp.end()
        return mask, w, h

    def paper_image(self, text, px, seed):
        mask, w, h = self.paper_shape(text, px, seed)
        shape = (
            effects.image_rows(mask)[:, : w * 4]
            .reshape(h, w, 4)[:, :, 3]
            .astype(np.float32)
            / 255
        )
        noise = np.random.default_rng(seed)
        rough = effects.gaussian_blur(
            noise.standard_normal((h, w)).astype(np.float32),
            max(0.8, px * 0.04),
        )
        rough /= max(1e-6, float(rough.std()))
        soft = effects.gaussian_blur(shape, max(0.8, px * 0.075))
        paper = np.clip((soft + rough * 0.07 - 0.47) * 8 + 0.5, 0, 1)
        inner = np.clip((soft - 0.62) * 5, 0, 1)
        tone = 0.985 + 0.012 * np.clip(rough, -2, 2) - 0.08 * (1 - inner)
        drop = effects.gaussian_blur(paper, max(1.0, px * 0.08))
        dx, dy = max(1, round(px * 0.04)), max(1, round(px * 0.09))
        drop = np.roll(drop, (dy, dx), axis=(0, 1))
        drop[:dy, :] = 0
        drop[:, :dx] = 0
        alpha = paper + (1 - paper) * drop * 0.5
        out = np.empty((h, w, 4), dtype=np.uint8)
        for channel, tint in enumerate((233, 241, 245)):
            out[..., channel] = np.clip(paper * tone * tint, 0, 255)
        out[..., 3] = np.clip(alpha * 255, 0, 255)
        return QImage(
            out.tobytes(),
            w,
            h,
            w * 4,
            QImage.Format.Format_ARGB32_Premultiplied,
        ).copy()

    def make_sprite(self, text, px, seed):
        small = min(px, PAPER_DETAIL)
        paper = self.paper_image(text, small, seed)
        k = px / small
        image = QImage(
            round(paper.width() * k),
            round(paper.height() * k),
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        image.fill(Qt.GlobalColor.transparent)
        ink = self.ink(text, px)
        middle = ink.boundingRect().center()
        qp = QPainter(image)
        qp.setRenderHint(QPainter.RenderHint.Antialiasing)
        qp.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        qp.drawImage(QRectF(image.rect()), paper)
        qp.translate(
            image.width() / 2 - middle.x(), image.height() / 2 - middle.y()
        )
        color = QColor(22, 21, 24)
        pen = QPen(color, px * 0.055)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        qp.setPen(pen)
        qp.setBrush(color)
        qp.drawPath(ink)
        qp.end()
        return image


MODELS = {"block": BlockModel, "paper": PaperModel}
