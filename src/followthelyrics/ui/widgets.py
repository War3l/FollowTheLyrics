import logging
import math
import time
from typing import TYPE_CHECKING
from typing import ClassVar

from PyQt6.QtCore import QEasingCurve
from PyQt6.QtCore import QPointF
from PyQt6.QtCore import QRectF
from PyQt6.QtCore import QSize
from PyQt6.QtCore import Qt
from PyQt6.QtCore import QTimer
from PyQt6.QtCore import QVariantAnimation
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QBrush
from PyQt6.QtGui import QColor
from PyQt6.QtGui import QFont
from PyQt6.QtGui import QFontMetricsF
from PyQt6.QtGui import QIcon
from PyQt6.QtGui import QLinearGradient
from PyQt6.QtGui import QPainter
from PyQt6.QtGui import QPainterPath
from PyQt6.QtGui import QPen
from PyQt6.QtGui import QPixmap
from PyQt6.QtGui import QRadialGradient
from PyQt6.QtWidgets import QAbstractButton
from PyQt6.QtWidgets import QSizePolicy
from PyQt6.QtWidgets import QWidget

from followthelyrics import fonts
from followthelyrics import i18n
from followthelyrics.system import hotkeys
from followthelyrics.ui import flags as flag_art

logger = logging.getLogger(__name__)

DEFAULT_ACCENT = QColor("#F4F4F2")
INK = "#111112"
UI = {"accent": QColor(DEFAULT_ACCENT), "ink": QColor(INK)}

FONTS = (
    "Helvetica Neue",
    "Helvetica",
    fonts.BUNDLED,
    "Arial",
    "Nimbus Sans",
    "Liberation Sans",
)
MODERN_FONTS = (
    "Segoe UI Variable",
    "Segoe UI",
    "Inter",
    "Helvetica Neue",
    "Helvetica",
    "Arial",
    "Noto Sans",
    fonts.BUNDLED,
    "Nimbus Sans",
    "Liberation Sans",
)
_modern_ui = False
_font = {"family": ""}

BG = "#08080a"
CARD = "#17ffffff"
CARD_BORDER = "#26ffffff"
FIELD = "#12ffffff"
WELL = "#42000000"
SOLID_CARD = "#161618"
SOLID_BORDER = "#2e2e32"
SOLID_FIELD = "#1e1e21"
BRAND = ("#5EE7FF", "#8B7CFF", "#FF6FB5")
LOGO_COLOR = "#ffffff"
_theme_icon = None
_theme_animation = False
TEXT = "#f6f6f4"
DIM = "#a3a3a8"


def mix(a, b, t):
    a, b = QColor(a), QColor(b)
    t = max(0.0, min(1.0, t))
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
        int(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


def alpha(c, a):
    c = QColor(c)
    c.setAlpha(int(a))
    return c


def qss(c):
    c = QColor(c)
    return f"rgba({c.red()},{c.green()},{c.blue()},{c.alphaF():.3f})"


def modern_ui_enabled():
    return _modern_ui


def set_modern_ui(enabled):
    global _modern_ui
    _modern_ui = bool(enabled)
    _font["family"] = ""


def font_family():
    if not _font["family"]:
        have = fonts.families()
        candidates = MODERN_FONTS if _modern_ui else FONTS
        _font["family"] = next(
            (name for name in candidates if name in have),
            QFont().defaultFamily(),
        )
    return _font["family"]


def ink_for(color):
    c = QColor(color)
    light = (0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()) / 255
    return QColor(INK) if light > 0.58 else QColor("#ffffff")


def ui_font(px, weight=QFont.Weight.Normal, family=""):
    f = QFont(family or font_family())
    f.setPixelSize(px)
    f.setWeight(weight)
    if _modern_ui:
        f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        f.setHintingPreference(QFont.HintingPreference.PreferVerticalHinting)
    return f


def fmt_time(t):
    t = max(0, int(t))
    return f"{t // 60}:{t % 60:02d}"


def make_anim(parent, setter, ms=180, curve=QEasingCurve.Type.OutCubic):
    a = QVariantAnimation(parent)
    a.setDuration(ms)
    a.setEasingCurve(curve)
    a.valueChanged.connect(lambda v: setter(float(v)))
    return a


def run_anim(a, start, end):
    a.stop()
    a.setStartValue(float(start))
    a.setEndValue(float(end))
    a.start()


def ease_out_back(t):
    t = max(0.0, min(1.0, t)) - 1.0
    return 1.0 + 2.70158 * t**3 + 1.70158 * t**2


if TYPE_CHECKING:
    _HoverBase = QWidget
else:
    _HoverBase = object


class Hover(_HoverBase):
    def init_hover(self):
        self._hover = 0.0
        self._hover_anim = make_anim(self, self._set_hover, 150)

    def _set_hover(self, v):
        self._hover = v
        self.update()

    def enterEvent(self, e):
        run_anim(self._hover_anim, self._hover, 1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        run_anim(self._hover_anim, self._hover, 0.0)
        super().leaveEvent(e)


def logo_path():
    path = QPainterPath()
    for pts in (((16, 10), (16, 27), (48, 27)), ((16, 54), (16, 37), (48, 37))):
        path.moveTo(*pts[0])
        path.lineTo(*pts[1])
        path.lineTo(*pts[2])
        path.closeSubpath()
    return path


def draw_logo(p, rect, brush):
    p.save()
    p.translate(rect.left(), rect.top())
    p.scale(rect.width() / 64.0, rect.height() / 64.0)
    pen = QPen(brush, 4)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(brush)
    p.drawPath(logo_path())
    p.restore()


def draw_logo_glow(p, rect, color=LOGO_COLOR):
    p.save()
    p.translate(rect.left(), rect.top())
    p.scale(rect.width() / 64.0, rect.height() / 64.0)
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = logo_path()
    for step in range(16):
        width = 27.0 - step * 1.4
        pen = QPen(alpha(color, 5 + step * 0.5), width)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPath(path)
    p.restore()
    draw_logo(p, rect, QBrush(QColor(color)))


def set_theme_icon(path=None, animation=False):
    global _theme_icon, _theme_animation
    _theme_icon = path if path and not QIcon(str(path)).isNull() else None
    _theme_animation = bool(_theme_icon and animation)


def theme_icon_active():
    return _theme_icon is not None


def theme_animation_enabled():
    return _theme_animation


def icon_pixmap(size=64):
    if _theme_icon:
        source = QPixmap(str(_theme_icon))
        if not source.isNull():
            return source.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if _modern_ui:
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    s = size / 64.0
    p.scale(s, s)
    if size < 32:
        draw_logo(p, QRectF(-8.5, -9.6, 83.2, 83.2), QBrush(QColor(LOGO_COLOR)))
    else:
        body = QRectF(2, 2, 60, 60)
        tile = QLinearGradient(QPointF(2, 2), QPointF(62, 62))
        tile.setColorAt(0.0, QColor("#17171a"))
        tile.setColorAt(1.0, QColor("#040405"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(tile))
        p.drawRoundedRect(body, 15, 15)
        shine = QRadialGradient(QPointF(16, 6), 46)
        shine.setColorAt(0, QColor(255, 255, 255, 26))
        shine.setColorAt(1, QColor(255, 255, 255, 0))
        p.setBrush(QBrush(shine))
        p.drawRoundedRect(body, 15, 15)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 46), 1))
        p.drawRoundedRect(body.adjusted(0.5, 0.5, -0.5, -0.5), 14.5, 14.5)
        draw_logo_glow(p, QRectF(12.5, 11, 42, 42))
    p.end()
    return pm


def make_icon():
    if _theme_icon:
        return QIcon(str(_theme_icon))
    ic = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        ic.addPixmap(icon_pixmap(size))
    return ic


def draw_icon(p, name, rect, color, width=1.7):
    p.save()
    p.translate(rect.left(), rect.top())
    p.scale(rect.width() / 20.0, rect.height() / 20.0)
    pen = QPen(QColor(color), width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    fill = QBrush(QColor(color))
    if name == "home":
        path = QPainterPath(QPointF(2.5, 9.5))
        path.lineTo(10, 3)
        path.lineTo(17.5, 9.5)
        p.drawPath(path)
        path = QPainterPath(QPointF(4.5, 8.5))
        path.lineTo(4.5, 16.5)
        path.lineTo(15.5, 16.5)
        path.lineTo(15.5, 8.5)
        p.drawPath(path)
        p.drawLine(QPointF(10, 16.5), QPointF(10, 12.5))
    elif name == "screen":
        p.drawRoundedRect(QRectF(2, 3.5, 16, 11), 2.2, 2.2)
        p.drawLine(QPointF(7, 17.5), QPointF(13, 17.5))
        p.drawLine(QPointF(5, 7.5), QPointF(9, 7.5))
        p.drawLine(QPointF(5, 10.8), QPointF(12.5, 10.8))
    elif name == "style":

        def star(cx, cy, r):
            s = QPainterPath(QPointF(cx, cy - r))
            s.quadTo(QPointF(cx, cy), QPointF(cx + r, cy))
            s.quadTo(QPointF(cx, cy), QPointF(cx, cy + r))
            s.quadTo(QPointF(cx, cy), QPointF(cx - r, cy))
            s.quadTo(QPointF(cx, cy), QPointF(cx, cy - r))
            p.drawPath(s)

        star(8.2, 11, 6.2)
        star(15.2, 5, 3)
    elif name == "music":
        p.drawLine(QPointF(8, 14.5), QPointF(8, 4.8))
        p.drawLine(QPointF(8, 4.8), QPointF(16, 3.2))
        p.drawLine(QPointF(16, 3.2), QPointF(16, 12.8))
        p.setBrush(fill)
        p.drawEllipse(QPointF(5.9, 14.6), 2.1, 1.8)
        p.drawEllipse(QPointF(13.9, 12.9), 2.1, 1.8)
    elif name == "game":
        p.drawRoundedRect(QRectF(1.8, 5.5, 16.4, 9.6), 4.6, 4.6)
        p.drawLine(QPointF(5, 10.3), QPointF(8.2, 10.3))
        p.drawLine(QPointF(6.6, 8.7), QPointF(6.6, 11.9))
        p.setBrush(fill)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(12.6, 9.2), 1.05, 1.05)
        p.drawEllipse(QPointF(14.8, 11.4), 1.05, 1.05)
    elif name == "keys":
        p.drawRoundedRect(QRectF(1.8, 4.8, 16.4, 10.6), 2.6, 2.6)
        p.drawLine(QPointF(6.5, 12.3), QPointF(13.5, 12.3))
        p.setBrush(fill)
        p.setPen(Qt.PenStyle.NoPen)
        for x in (5.4, 8.5, 11.5, 14.6):
            p.drawEllipse(QPointF(x, 8.4), 0.95, 0.95)
    elif name == "cyber":
        path = QPainterPath(QPointF(11.5, 2))
        path.lineTo(4.5, 11.2)
        path.lineTo(9.6, 11.2)
        path.lineTo(8.3, 18)
        path.lineTo(15.5, 8.6)
        path.lineTo(10.4, 8.6)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "addons":
        p.drawRoundedRect(QRectF(2.5, 2.5, 6.5, 6.5), 1.6, 1.6)
        p.drawRoundedRect(QRectF(11, 11, 6.5, 6.5), 1.6, 1.6)
        p.drawRoundedRect(QRectF(2.5, 11, 6.5, 6.5), 1.6, 1.6)
        p.drawLine(QPointF(14.25, 2.8), QPointF(14.25, 8.7))
        p.drawLine(QPointF(11.3, 5.75), QPointF(17.2, 5.75))
    elif name == "sliders":
        for y, x in ((5, 7), (10, 13), (15, 8.5)):
            p.drawLine(QPointF(2.8, y), QPointF(x - 2.6, y))
            p.drawLine(QPointF(x + 2.6, y), QPointF(17.2, y))
            p.drawEllipse(QPointF(x, y), 2, 2)
    elif name == "chevron":
        path = QPainterPath(QPointF(7.5, 5))
        path.lineTo(12.5, 10)
        path.lineTo(7.5, 15)
        p.drawPath(path)
    p.restore()


def draw_keycaps(p, names, x, cy, dim=False):
    font = ui_font(12, QFont.Weight.Medium)
    fm = QFontMetricsF(font)
    p.setFont(font)
    for i, name in enumerate(names):
        if i:
            p.setPen(QColor(DIM))
            p.drawText(
                QRectF(x, cy - 12, 14, 24), Qt.AlignmentFlag.AlignCenter, "+"
            )
            x += 14
        w = max(26.0, fm.horizontalAdvance(name) + 16)
        r = QRectF(x, cy - 12, w, 24)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 26))
        p.setPen(QPen(QColor(255, 255, 255, 60), 1))
        p.drawRoundedRect(r, 12, 12)
        p.setPen(QColor(DIM) if dim else QColor(TEXT))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, name)
        x += w
    return x


class Toggle(QAbstractButton):
    W, H, KNOB = 54, 30, 24

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(self.W, self.H)
        self._pos = 0.0
        self._anim = make_anim(self, self._set_pos, 200)
        self.toggled.connect(self._go)

    def _set_pos(self, v):
        self._pos = v
        self.update()

    def _go(self, on):
        if self.isVisible():
            run_anim(self._anim, self._pos, 1.0 if on else 0.0)
        else:
            self._anim.stop()
            self._set_pos(1.0 if on else 0.0)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if _modern_ui:
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        t = self._pos
        dim = 1.0 if self.isEnabled() else 0.45
        p.setOpacity(dim)
        p.setPen(QPen(QColor(CARD_BORDER), 1))
        p.setBrush(QColor(WELL))
        p.drawRoundedRect(
            QRectF(0.5, 0.5, self.W - 1, self.H - 1), self.H / 2, self.H / 2
        )
        pad = (self.H - self.KNOB) / 2
        x = pad + (self.W - self.KNOB - 2 * pad) * t
        knob = QRectF(x, pad, self.KNOB, self.KNOB)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(mix("#6e6e73", UI["accent"], t))
        p.drawEllipse(knob)
        c = knob.center()
        pen = QPen(QColor(UI["ink"]), 1.7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        if t > 0.5:
            mark = QPainterPath()
            mark.moveTo(c.x() - 4.2, c.y() + 0.4)
            mark.lineTo(c.x() - 1.2, c.y() + 3.2)
            mark.lineTo(c.x() + 4.4, c.y() - 3.0)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(mark)
        else:
            p.drawLine(
                QPointF(c.x() - 3.2, c.y() - 3.2),
                QPointF(c.x() + 3.2, c.y() + 3.2),
            )
            p.drawLine(
                QPointF(c.x() + 3.2, c.y() - 3.2),
                QPointF(c.x() - 3.2, c.y() + 3.2),
            )


class Segmented(QWidget):
    changed = pyqtSignal(str)
    H, PAD = 40, 4
    FLAG_GAP = 7

    def __init__(self, options: dict, parent=None, flags=False):
        super().__init__(parent)
        self.keys = list(options)
        self.labels = [options[k] for k in self.keys]
        self.flags = flags
        self.font_ = ui_font(13, QFont.Weight.Medium)
        fm = QFontMetricsF(self.font_)
        self.text_widths = [fm.horizontalAdvance(t) for t in self.labels]
        extra = flag_art.W + self.FLAG_GAP if flags else 0
        self.widths = [w + 30 + extra for w in self.text_widths]
        self.index = 0
        self._x = 0.0
        self._hover_i = -1
        self._anim = make_anim(
            self, self._set_x, 300, QEasingCurve.Type.OutQuint
        )
        self.setFixedSize(int(sum(self.widths) + 2 * self.PAD), self.H)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def _set_x(self, v):
        self._x = v
        self.update()

    def seg_rect(self, i):
        return QRectF(
            self.PAD + sum(self.widths[:i]),
            self.PAD,
            self.widths[i],
            self.H - 2 * self.PAD,
        )

    def set_value(self, key):
        if key not in self.keys:
            return
        i = self.keys.index(key)
        if i == self.index and self._x == i:
            return
        self.index = i
        if self.isVisible():
            run_anim(self._anim, self._x, i)
        else:
            self._anim.stop()
            self._set_x(float(i))

    def _at(self, x):
        for i in range(len(self.keys)):
            if self.seg_rect(i).left() <= x <= self.seg_rect(i).right():
                return i
        return -1

    def mouseMoveEvent(self, e):
        i = self._at(e.position().x())
        if i != self._hover_i:
            self._hover_i = i
            self.update()

    def leaveEvent(self, e):
        self._hover_i = -1
        self.update()

    def mousePressEvent(self, e):
        i = self._at(e.position().x())
        if i >= 0 and i != self.index and self.isEnabled():
            self.set_value(self.keys[i])
            self.changed.emit(self.keys[i])

    def changeEvent(self, e):
        super().changeEvent(e)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if _modern_ui:
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        on = self.isEnabled()
        acc = UI["accent"]
        p.setPen(QPen(QColor(CARD_BORDER), 1))
        p.setBrush(QColor(FIELD))
        p.drawRoundedRect(
            QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5),
            self.H / 2,
            self.H / 2,
        )
        lo = max(0, min(len(self.keys) - 1, math.floor(self._x)))
        hi = min(len(self.keys) - 1, lo + 1)
        f = self._x - lo
        a, b = self.seg_rect(lo), self.seg_rect(hi)
        pill = QRectF(
            a.left() + (b.left() - a.left()) * f,
            a.top(),
            a.width() + (b.width() - a.width()) * f,
            a.height(),
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(acc if on else mix(FIELD, acc, 0.28))
        p.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
        p.setFont(self.font_)
        for i, label in enumerate(self.labels):
            near = max(0.0, 1.0 - abs(self._x - i))
            if on:
                col = mix(
                    "#d2d2d6" if i != self._hover_i else "#ffffff",
                    UI["ink"],
                    near,
                )
            else:
                col = QColor("#66666b")
            p.setPen(col)
            r = self.seg_rect(i)
            if not self.flags:
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, label)
                continue
            x = r.center().x() - (self.widths[i] - 30) / 2
            box = QRectF(
                x, r.center().y() - flag_art.H / 2, flag_art.W, flag_art.H
            )
            flag_art.paint(p, self.keys[i], box, 1.0 if on else 0.4)
            text = QRectF(box.right() + self.FLAG_GAP, r.top(), 0, r.height())
            text.setWidth(self.text_widths[i] + 2)
            p.drawText(
                text,
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                label,
            )


class NavSurface(QWidget):
    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(CARD_BORDER), 1))
        painter.setBrush(QColor(FIELD))
        painter.drawRoundedRect(
            QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 10, 10
        )


class NavScrollButton(QAbstractButton):
    def __init__(self, direction, parent=None):
        super().__init__(parent)
        self.direction = -1 if direction < 0 else 1
        self.setFixedSize(28, 40)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        hover = self.underMouse() and self.isEnabled()
        if hover:
            painter.setBrush(alpha(QColor(TEXT), 18))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(
                QRectF(self.rect()).adjusted(1, 3, -1, -3), 6, 6
            )
        tint = QColor(TEXT if hover else DIM)
        if not self.isEnabled():
            tint.setAlpha(70)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(
            QPen(
                tint,
                2.2,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        x = self.width() / 2
        y = self.height() / 2
        direction = self.direction
        path = QPainterPath(QPointF(x - direction * 3, y - 5))
        path.lineTo(x + direction * 2, y)
        path.lineTo(x - direction * 3, y + 5)
        painter.drawPath(path)


class TopNav(QWidget):
    changed = pyqtSignal(str)
    scroll_requested = pyqtSignal(int)
    H, PAD = 46, 4

    def __init__(
        self, items, parent=None, compact=False, colors=None, spacious=False
    ):
        super().__init__(parent)
        self.items = list(items)
        self.colors = dict(colors or {})
        self.spacious = spacious
        self.H = 36 if compact else 48 if spacious else 46
        self.font_ = ui_font(
            12 if compact else 14 if spacious else 13,
            QFont.Weight.Medium,
        )
        fm = QFontMetricsF(self.font_)
        self.widths = [
            fm.horizontalAdvance(text) + (30 if spacious else 34)
            for _k, text, _ic in self.items
        ]
        self.index = 0
        self._x = 0.0
        self._hover_i = -1
        self.badges = set()
        self._anim = make_anim(
            self, self._set_x, 320, QEasingCurve.Type.OutQuint
        )
        self.setFixedSize(int(sum(self.widths) + 2 * self.PAD), self.H)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _set_x(self, v):
        self._x = v
        self.update()

    def key(self):
        return self.items[self.index][0]

    def seg_rect(self, i):
        return QRectF(
            self.PAD + sum(self.widths[:i]),
            self.PAD,
            self.widths[i],
            self.H - 2 * self.PAD,
        )

    def select(self, key, emit=True):
        for i, (k, _t, _ic) in enumerate(self.items):
            if k == key:
                if i != self.index:
                    self.index = i
                    if self.isVisible():
                        run_anim(self._anim, self._x, i)
                    else:
                        self._set_x(float(i))
                    if emit:
                        self.changed.emit(k)
                return

    def set_badge(self, key, on):
        (self.badges.add if on else self.badges.discard)(key)
        self.update()

    def _at(self, x):
        for i in range(len(self.items)):
            r = self.seg_rect(i)
            if r.left() <= x <= r.right():
                return i
        return -1

    def mouseMoveEvent(self, e):
        i = self._at(e.position().x())
        if i != self._hover_i:
            self._hover_i = i
            self.update()

    def leaveEvent(self, e):
        self._hover_i = -1
        self.update()

    def mousePressEvent(self, e):
        i = self._at(e.position().x())
        if i >= 0:
            self.select(self.items[i][0])

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if not delta:
            delta = event.angleDelta().x()
        if delta:
            self.scroll_requested.emit(-delta)
            event.accept()
        else:
            super().wheelEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if _modern_ui:
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        last = len(self.items) - 1
        fills = [
            QColor(self.colors.get(k, (UI["accent"],))[0])
            for k, _t, _ic in self.items
        ]
        inks = [
            QColor(self.colors.get(k, ("", UI["ink"]))[1])
            for k, _t, _ic in self.items
        ]
        if not self.spacious:
            p.setPen(QPen(QColor(CARD_BORDER), 1))
            p.setBrush(QColor(FIELD))
            p.drawRoundedRect(
                QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5),
                self.H / 2,
                self.H / 2,
            )
        p.setPen(Qt.PenStyle.NoPen)
        if 0 <= self._hover_i != self.index:
            hover = self.seg_rect(self._hover_i)
            p.setBrush(
                alpha(QColor(TEXT), 16)
                if self.spacious
                else QColor(255, 255, 255, 16)
            )
            radius = 7 if self.spacious else hover.height() / 2
            p.drawRoundedRect(hover, radius, radius)
        lo = max(0, min(last, math.floor(self._x)))
        hi = min(last, lo + 1)
        f = self._x - lo
        a, b = self.seg_rect(lo), self.seg_rect(hi)
        pill = QRectF(
            a.left() + (b.left() - a.left()) * f,
            a.top(),
            a.width() + (b.width() - a.width()) * f,
            a.height(),
        )
        acc = mix(fills[lo], fills[hi], f)
        if self.spacious:
            pill = pill.adjusted(2, 2, -2, -2)
            p.setBrush(alpha(acc, 32))
            p.drawRoundedRect(pill, 7, 7)
            p.setBrush(acc)
            p.drawRoundedRect(
                QRectF(pill.center().x() - 15, pill.bottom() - 4, 30, 2),
                1,
                1,
            )
        else:
            for grow, strength in ((7, 16), (4, 26), (2, 40)):
                halo = pill.adjusted(-grow, -grow, grow, grow)
                p.setBrush(alpha(acc, strength))
                p.drawRoundedRect(halo, halo.height() / 2, halo.height() / 2)
            p.setBrush(acc)
            p.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
        p.setFont(self.font_)
        for i, (key, text, _icon) in enumerate(self.items):
            near = max(0.0, 1.0 - abs(self._x - i))
            base = "#ffffff" if i == self._hover_i else "#d2d2d6"
            r = self.seg_rect(i)
            if self.spacious:
                base = TEXT if i == self._hover_i else DIM
            p.setPen(mix(base, TEXT if self.spacious else inks[i], near))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)
            if key in self.badges:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(mix(acc, UI["ink"], near))
                p.drawEllipse(QPointF(r.right() - 11, r.top() + 11), 3, 3)


class CoverView(QWidget):
    def __init__(self, size, radius=18, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.radius = radius
        self.img = None
        self.old = None
        self._fade = 1.0
        self._anim = make_anim(self, self._set_fade, 420)

    def _set_fade(self, v):
        self._fade = v
        self.update()

    def set_image(self, img):
        self.old = self.img
        self.img = img
        if self.isVisible():
            run_anim(self._anim, 0.0, 1.0)
        else:
            self._set_fade(1.0)

    def _draw(self, p, r, img):
        if img is not None and not img.isNull():
            p.drawImage(r, img)
            return
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor("#3a3a3e"))
        g.setColorAt(1, QColor("#161618"))
        p.fillRect(r, QBrush(g))
        p.setPen(QColor(255, 255, 255, 150))
        p.setFont(
            ui_font(
                int(r.width() * 0.26), QFont.Weight.Normal, "Segoe UI Symbol"
            )
        )
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, "♪")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if _modern_ui:
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(r, self.radius, self.radius)
        p.setClipPath(path)
        if self._fade < 1.0:
            self._draw(p, r, self.old)
            p.setOpacity(self._fade)
        self._draw(p, r, self.img)


class Equalizer(QWidget):
    SPEEDS: ClassVar[dict[str, float]] = {
        "calm": 0.6,
        "normal": 1.0,
        "lively": 1.6,
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(40, 24)
        self.playing = False
        self.mode = "bars"
        self.speed = "normal"

    def configure(self, mode="bars", speed="normal"):
        self.mode = mode if mode in ("bars", "wave", "off") else "bars"
        self.speed = speed if speed in self.SPEEDS else "normal"
        self.setVisible(self.mode != "off")
        self.update()

    def paintEvent(self, _):
        if self.mode == "off":
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if _modern_ui:
            painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        accent = QColor(UI["accent"])
        t = time.monotonic() * self.SPEEDS[self.speed]
        if self.mode == "wave":
            path = QPainterPath()
            points = 25
            for index in range(points):
                x = 2 + index * (self.width() - 4) / (points - 1)
                amplitude = (
                    5.5
                    * math.sin(t * 3.2 + index * 0.4)
                    * (0.65 + 0.35 * math.sin(index * 0.31 + t * 1.7))
                    if self.playing
                    else 0.5 * math.sin(index * 0.32)
                )
                y = self.height() / 2 - amplitude
                if index == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            glow = QColor(accent)
            glow.setAlpha(50)
            painter.setPen(
                QPen(glow, 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            )
            painter.drawPath(path)
            painter.setPen(
                QPen(
                    accent, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap
                )
            )
            painter.drawPath(path)
        else:
            count = 7
            spacing = 5.6
            for index in range(count):
                phase = t * (4.1 + (index % 3) * 0.4) + index * 0.88
                level = 0.5 + 0.5 * math.sin(phase)
                height = 4 + 16 * level**1.5 if self.playing else 4
                x = 1.5 + index * spacing
                y = (self.height() - height) / 2
                soft = QColor(accent)
                soft.setAlpha(50)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(soft)
                painter.drawRoundedRect(
                    QRectF(x - 1, y - 1, 5, height + 2), 2.5, 2.5
                )
                painter.setBrush(accent if self.playing else QColor(DIM))
                painter.drawRoundedRect(QRectF(x, y, 3, height), 1.5, 1.5)
        painter.end()


class ProgressView(QWidget):
    STYLES = ("smooth", "minimal", "segments")
    TIME_DISPLAYS = ("elapsed", "remaining", "off")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(40)
        self.elapsed, self.duration = 0.0, 0.0
        self.progress_style = "smooth"
        self.time_display = "elapsed"

    def configure(self, style="smooth", time_display="elapsed"):
        self.progress_style = style if style in self.STYLES else "smooth"
        self.time_display = (
            time_display if time_display in self.TIME_DISPLAYS else "elapsed"
        )
        self.setFixedHeight(21 if self.time_display == "off" else 40)
        self.update()

    def set_values(self, pos, dur):
        self.elapsed = max(0.0, float(pos or 0))
        self.duration = max(0.0, float(dur or 0))
        self.update()

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if _modern_ui:
            painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        width = max(1.0, float(self.width()) - 4)
        fraction = (
            max(0.0, min(1.0, self.elapsed / self.duration))
            if self.duration > 0
            else 0.0
        )
        accent = QColor(UI["accent"])
        background = QColor("#48ffffff")
        painter.setPen(Qt.PenStyle.NoPen)

        if self.progress_style == "segments":
            segments = 28
            gap = 3.0
            segment_width = max(1.0, (width - gap * (segments - 1)) / segments)
            for index in range(segments):
                x = 2 + index * (segment_width + gap)
                painter.setBrush(
                    accent
                    if (index + 0.5) / segments <= fraction
                    else background
                )
                painter.drawRoundedRect(QRectF(x, 6, segment_width, 6), 2, 2)
        else:
            thickness = 3.5 if self.progress_style == "minimal" else 6.0
            track = QRectF(2, 6, width, thickness)
            painter.setBrush(background)
            painter.drawRoundedRect(track, thickness / 2, thickness / 2)
            if fraction > 0:
                fill = QRectF(2, 6, max(1.0, width * fraction), thickness)
                if self.progress_style == "smooth":
                    gradient = QLinearGradient(fill.topLeft(), fill.topRight())
                    gradient.setColorAt(0, accent.lighter(120))
                    gradient.setColorAt(1, accent)
                    painter.setBrush(gradient)
                else:
                    painter.setBrush(accent)
                painter.drawRoundedRect(fill, thickness / 2, thickness / 2)
                if self.progress_style == "smooth":
                    tip = 2 + width * fraction
                    glow = QColor(accent)
                    glow.setAlpha(90)
                    painter.setBrush(glow)
                    painter.drawEllipse(QPointF(tip, 9), 5, 5)
                    painter.setBrush(accent)
                    painter.drawEllipse(QPointF(tip, 9), 2.5, 2.5)

        if self.duration > 0 and self.time_display != "off":
            painter.setPen(QColor(DIM))
            painter.setFont(ui_font(11))
            painter.drawText(
                QRectF(2, 17, width / 2, 19),
                Qt.AlignmentFlag.AlignLeft,
                fmt_time(self.elapsed),
            )
            if self.time_display == "remaining":
                right = "-" + fmt_time(max(0, self.duration - self.elapsed))
            else:
                right = fmt_time(self.duration)
            painter.drawText(
                QRectF(2 + width / 2, 17, width / 2, 19),
                Qt.AlignmentFlag.AlignRight,
                right,
            )
        painter.end()


class MiniPlayer(Hover, QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_hover()
        self.setFixedSize(196, 46)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.img = None
        self.title, self.artist = "", ""

    def set_track(self, title, artist, img):
        if (title, artist) != (self.title, self.artist) or img is not self.img:
            self.title, self.artist, self.img = title, artist, img
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if _modern_ui:
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(mix(CARD_BORDER, "#70ffffff", self._hover), 1))
        p.setBrush(mix(FIELD, "#22ffffff", self._hover))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        cov = QRectF(6, 6, 34, 34)
        path = QPainterPath()
        path.addEllipse(cov)
        p.save()
        p.setClipPath(path)
        if self.img is not None and not self.img.isNull():
            p.drawImage(cov, self.img)
        else:
            p.fillRect(cov, QColor("#3a3a3e"))
            p.setPen(QColor(255, 255, 255, 190))
            p.setFont(ui_font(15, QFont.Weight.Normal, "Segoe UI Symbol"))
            p.drawText(cov, Qt.AlignmentFlag.AlignCenter, "♪")
        p.restore()
        tw = self.width() - 66
        f1 = ui_font(12, QFont.Weight.DemiBold)
        p.setFont(f1)
        p.setPen(QColor(TEXT))
        p.drawText(
            QRectF(49, 7, tw, 17),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            QFontMetricsF(f1).elidedText(
                self.title, Qt.TextElideMode.ElideRight, tw
            ),
        )
        f2 = ui_font(11)
        p.setFont(f2)
        p.setPen(QColor(DIM))
        p.drawText(
            QRectF(49, 23, tw, 16),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            QFontMetricsF(f2).elidedText(
                self.artist, Qt.TextElideMode.ElideRight, tw
            ),
        )


class WindowButton(Hover, QAbstractButton):
    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self.init_hover()
        self.kind = kind
        self.setFixedSize(34, 34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_kind(self, kind):
        if kind != self.kind:
            self.kind = kind
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if _modern_ui:
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        hot = "#d9e5484d" if self.kind == "close" else "#22ffffff"
        p.setPen(QPen(mix(CARD_BORDER, "#70ffffff", self._hover), 1))
        p.setBrush(mix(FIELD, hot, self._hover))
        p.drawEllipse(r)
        pen = QPen(QColor(TEXT), 1.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        c = r.center()
        k = 4.5
        if self.kind == "min":
            p.drawLine(QPointF(c.x() - k, c.y()), QPointF(c.x() + k, c.y()))
        elif self.kind == "max":
            p.drawRoundedRect(QRectF(c.x() - k, c.y() - k, 2 * k, 2 * k), 2, 2)
        elif self.kind == "restore":
            p.drawRoundedRect(
                QRectF(c.x() - k, c.y() - k + 2.5, 2 * k - 2.5, 2 * k - 2.5),
                1.5,
                1.5,
            )
            p.drawLine(
                QPointF(c.x() - k + 2.5, c.y() - k),
                QPointF(c.x() + k, c.y() - k),
            )
            p.drawLine(
                QPointF(c.x() + k, c.y() - k),
                QPointF(c.x() + k, c.y() + k - 2.5),
            )
        else:
            p.drawLine(
                QPointF(c.x() - k, c.y() - k), QPointF(c.x() + k, c.y() + k)
            )
            p.drawLine(
                QPointF(c.x() + k, c.y() - k), QPointF(c.x() - k, c.y() + k)
            )


class ModeCard(Hover, QAbstractButton):
    def __init__(self, key, title, desc, parent=None):
        super().__init__(parent)
        self.init_hover()
        self.key, self.title, self.desc = key, title, desc
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(170, 196)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self._sel = 0.0
        self._sel_anim = make_anim(self, self._set_sel, 200)
        self.toggled.connect(
            lambda on: (
                run_anim(self._sel_anim, self._sel, 1.0 if on else 0.0)
                if self.isVisible()
                else self._set_sel(1.0 if on else 0.0)
            )
        )

    def _set_sel(self, v):
        self._sel = v
        self.update()

    def alive(self):
        return self.isChecked() or self.underMouse()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if _modern_ui:
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        acc = UI["accent"]
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(
            QPen(
                mix(mix(CARD_BORDER, "#58ffffff", self._hover), acc, self._sel),
                1 + 0.4 * self._sel,
            )
        )
        p.setBrush(
            mix(mix(FIELD, "#20ffffff", self._hover), acc, 0.10 * self._sel)
        )
        p.drawRoundedRect(r, 22, 22)

        scr = QRectF(r.left() + 12, r.top() + 12, r.width() - 24, 96)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(WELL))
        p.drawRoundedRect(scr, 14, 14)
        p.setPen(Qt.PenStyle.NoPen)
        dim = QColor(255, 255, 255, 62)
        w = scr.width()
        now = time.monotonic() if self.alive() else 1.95
        p.save()
        p.setClipRect(scr.adjusted(2, 2, -2, -2))

        def bar(x, y, length, col, h=6.0, rot=0.0):
            if length <= 0:
                return
            p.save()
            p.translate(scr.left() + x, scr.top() + y)
            p.rotate(rot)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(0, -h / 2, length, h), h / 2, h / 2)
            p.restore()

        if self.key == "classic":
            t = (now % 3.0) / 3.0
            slide = max(0.0, (t - 0.86) / 0.14) * 15
            bar(12, 18 - slide, w * 0.32, alpha(dim, 62 * (1 - slide / 15)), 5)
            bar(12, 33 - slide, w * 0.52, dim, 7)
            bar(12, 33 - slide, w * 0.52 * min(1.0, t / 0.8), acc, 7)
            bar(12, 48 - slide, w * 0.40, alpha(dim, 34), 5)
            bar(12, 63 - slide, w * 0.30, alpha(dim, 34 * slide / 15), 5)
        elif self.key == "block":
            rows = (
                (0.0, 0.34, 6, 14),
                (0.0, 0.52, 11, 24),
                (0.0, 0.44, 15, 41),
                (0.0, 0.62, 20, 62),
            )
            local = now % 2.6
            left = max(0.0, 1 - max(0.0, local - 2.3) / 0.2)
            for i, (x, length, high, y) in enumerate(rows):
                k = min(1.0, max(0.0, local - 0.15 - i * 0.38) / 0.16)
                if k <= 0:
                    continue
                grow = 1 + 0.25 * (1 - k) ** 2
                shift = 0 if left == 1 else (8 if i % 2 else -8) * (1 - left)
                p.setBrush(alpha(QColor("white"), 235 * k * left))
                wide = w * length * grow
                p.drawRect(
                    QRectF(
                        scr.left() + w * 0.2 + x + shift,
                        scr.top() + y,
                        wide,
                        high * grow,
                    )
                )
        elif self.key == "paper":
            scraps = (
                (0.36, 20, 0.2, -7),
                (0.6, 34, 0.26, 6),
                (0.32, 52, 0.3, 4),
                (0.62, 66, 0.2, -9),
                (0.44, 80, 0.26, 3),
            )
            local = now % 3.0
            for i, (x, y, length, rot) in enumerate(scraps):
                k = min(1.0, max(0.0, local - 0.1 - i * 0.36) / 0.34)
                if k <= 0:
                    continue
                e = 1 - (1 - k) ** 3
                out = min(1.0, max(0.0, local - 2.45 - i * 0.05) / 0.3)
                p.save()
                p.translate(
                    scr.left() + w * x,
                    scr.top() + y + 6 * (1 - e) + 16 * out * out,
                )
                p.rotate(rot + 30 * (1 - e) + 40 * out * out)
                p.scale(1.2 - 0.2 * e, 1.2 - 0.2 * e)
                wide = w * length
                p.setBrush(alpha(QColor("#f4f0e9"), 245 * e * (1 - out)))
                p.drawRoundedRect(QRectF(-wide / 2, -7, wide, 14), 3, 3)
                p.setBrush(alpha(QColor("#1a191c"), 230 * e * (1 - out)))
                p.drawRoundedRect(
                    QRectF(-wide / 2 + 5, -1.5, wide - 10, 3), 1.5, 1.5
                )
                p.restore()
        elif self.key in ("edit", "original"):
            slots = (
                (12, 22, 0.36, -5),
                (w * 0.52, 34, 0.38, 4),
                (w * 0.2, 66, 0.44, -2),
                (w * 0.44, 78, 0.34, 3),
            )
            k = int(now / 1.05) % len(slots)
            local = (now % 1.05) / 1.05
            x, y, length, rot = slots[k]
            grow = ease_out_back(local * 3.5)
            fade = 1.0 if local < 0.82 else max(0.0, (1 - local) / 0.18)
            bar(x, y, w * length * grow, alpha(dim, 62 * fade), 8, rot)
            bar(
                x,
                y,
                w * length * grow * min(1.0, local / 0.7),
                alpha(acc, 255 * fade),
                8,
                rot,
            )
        else:
            t = (now % 2.8) / 2.8
            steps = 11
            shown = min(steps, int(t * 1.3 * steps))
            length = w * 0.5 * shown / steps
            bar(w * 0.22, 26, w * 0.34, alpha(dim, 40), 5)
            bar(w * 0.22, 46, length, acc, 7)
            if int(now * 2.6) % 2 == 0 or shown < steps:
                p.setBrush(QColor("white"))
                p.drawRoundedRect(
                    QRectF(
                        scr.left() + w * 0.22 + length + 3,
                        scr.top() + 39,
                        2.5,
                        14,
                    ),
                    1,
                    1,
                )
        p.restore()

        p.setPen(QColor(TEXT))
        p.setFont(ui_font(15, QFont.Weight.DemiBold))
        p.drawText(
            QRectF(r.left() + 14, scr.bottom() + 10, r.width() - 50, 22),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.title,
        )
        c = QPointF(r.right() - 22, scr.bottom() + 21)
        p.setPen(QPen(mix("#66666b", acc, self._sel), 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(c, 8, 8)
        if self._sel > 0.01:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(acc)
            p.drawEllipse(c, 4.6 * self._sel, 4.6 * self._sel)
        p.setPen(QColor(DIM))
        p.setFont(ui_font(12))
        p.drawText(
            QRectF(r.left() + 14, scr.bottom() + 36, r.width() - 28, 40),
            Qt.AlignmentFlag.AlignLeft
            | Qt.AlignmentFlag.AlignTop
            | Qt.TextFlag.TextWordWrap,
            self.desc,
        )


class ColorCard(Hover, QAbstractButton):
    def __init__(self, key, title, desc, colors_fn, parent=None):
        super().__init__(parent)
        self.init_hover()
        self.key, self.title, self.desc = key, title, desc
        self.colors_fn = colors_fn
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(116)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self._sel = 0.0
        self._sel_anim = make_anim(self, self._set_sel, 200)
        self.toggled.connect(
            lambda on: (
                run_anim(self._sel_anim, self._sel, 1.0 if on else 0.0)
                if self.isVisible()
                else self._set_sel(1.0 if on else 0.0)
            )
        )

    def _set_sel(self, v):
        self._sel = v
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if _modern_ui:
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        acc = UI["accent"]
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(
            QPen(
                mix(mix(CARD_BORDER, "#58ffffff", self._hover), acc, self._sel),
                1 + 0.4 * self._sel,
            )
        )
        p.setBrush(
            mix(mix(FIELD, "#20ffffff", self._hover), acc, 0.10 * self._sel)
        )
        p.drawRoundedRect(r, 22, 22)
        cols = [QColor(c) for c in self.colors_fn()] or [QColor("white")]
        font = ui_font(27, QFont.Weight.DemiBold)
        path = QPainterPath()
        path.addText(
            QPointF(r.left() + 18, r.top() + 44), font, i18n.tr("Paroles")
        )
        br = path.boundingRect()
        g = QLinearGradient(br.topLeft(), br.topRight())
        for i, c in enumerate(cols):
            g.setColorAt(i / max(1, len(cols) - 1) if len(cols) > 1 else 0.0, c)
        p.fillPath(path, QBrush(g))
        x = br.right() + 18
        for c in cols[:3]:
            p.setPen(QPen(QColor(0, 0, 0, 90), 1))
            p.setBrush(c)
            p.drawEllipse(QPointF(x + 7, br.center().y() + 2), 7, 7)
            x += 20
        radio = QPointF(r.right() - 22, r.top() + 24)
        p.setPen(QPen(mix("#66666b", acc, self._sel), 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(radio, 8, 8)
        if self._sel > 0.01:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(acc)
            p.drawEllipse(radio, 4.6 * self._sel, 4.6 * self._sel)
        p.setPen(QColor(TEXT))
        p.setFont(ui_font(14, QFont.Weight.DemiBold))
        p.drawText(
            QRectF(r.left() + 18, r.top() + 62, r.width() - 36, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.title,
        )
        p.setPen(QColor(DIM))
        p.setFont(ui_font(12))
        p.drawText(
            QRectF(r.left() + 18, r.top() + 83, r.width() - 36, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.desc,
        )


class NavTile(Hover, QAbstractButton):
    def __init__(self, icon, caption, parent=None):
        super().__init__(parent)
        self.init_hover()
        self.glyph, self.caption, self.value = icon, caption, ""
        self.logo = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(84)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )

    def set_value(self, text):
        if text != self.value:
            self.value = text
            self.update()

    def set_logo(self, pixmap):
        if pixmap is not self.logo:
            self.logo = pixmap
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if _modern_ui:
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        acc = UI["accent"]
        h = self._hover
        r = (
            QRectF(self.rect())
            .adjusted(0.5, 0.5, -0.5, -0.5 - 2 * (1 - h))
            .translated(0, 2 * (1 - h))
        )
        p.setPen(QPen(mix(CARD_BORDER, "#66ffffff", h), 1))
        p.setBrush(mix(CARD, "#22ffffff", h))
        p.drawRoundedRect(r, 24, 24)
        box = QRectF(r.left() + 16, r.center().y() - 21, 42, 42)
        p.setPen(Qt.PenStyle.NoPen)
        if self.logo is not None:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawPixmap(
                box.adjusted(5, 5, -5, -5), self.logo, QRectF(self.logo.rect())
            )
        else:
            p.setBrush(mix("#1cffffff", acc, h))
            p.drawEllipse(box)
            draw_icon(
                p,
                self.glyph,
                box.adjusted(11, 11, -11, -11),
                mix(TEXT, UI["ink"], h),
            )
        tw = r.width() - 104
        p.setPen(QColor(DIM))
        p.setFont(ui_font(12))
        p.drawText(
            QRectF(box.right() + 12, r.center().y() - 21, tw, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.caption,
        )
        f = ui_font(15, QFont.Weight.Medium)
        p.setFont(f)
        p.setPen(QColor(TEXT))
        p.drawText(
            QRectF(box.right() + 12, r.center().y() - 1, tw, 22),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            QFontMetricsF(f).elidedText(
                self.value, Qt.TextElideMode.ElideRight, tw
            ),
        )
        draw_icon(
            p,
            "chevron",
            QRectF(r.right() - 30 + 3 * h, r.center().y() - 9, 18, 18),
            mix(DIM, TEXT, h),
        )


class HotkeyButton(Hover, QWidget):
    captured = pyqtSignal(str)
    started = pyqtSignal()
    ended = pyqtSignal()

    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.init_hover()
        self.manager = manager
        self.combo = ""
        self.error = False
        self.listening = False
        self.live = []
        self.note = ""
        self.setFixedSize(250, 42)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.pulse = QTimer(self)
        self.pulse.setInterval(33)
        self.pulse.timeout.connect(self.update)

    def set_combo(self, combo, error=False):
        self.combo, self.error = combo, error
        self.update()

    def start(self):
        if self.listening:
            return
        self.listening, self.live, self.note = True, [], ""
        self.started.emit()
        self.setFocus()
        self.grabKeyboard()
        self.pulse.start()
        self.update()

    def finish(self, combo=None):
        if not self.listening:
            return
        self.listening = False
        self.pulse.stop()
        self.releaseKeyboard()
        self.ended.emit()
        if combo is not None:
            self.captured.emit(combo)
        self.update()

    def mousePressEvent(self, e):
        if self.listening:
            self.finish()
        else:
            self.start()

    def focusOutEvent(self, e):
        self.finish()
        super().focusOutEvent(e)

    def hideEvent(self, e):
        self.finish()
        super().hideEvent(e)

    @staticmethod
    def _mods(e):
        m, out = e.modifiers(), 0
        if m & Qt.KeyboardModifier.ControlModifier:
            out |= hotkeys.MOD_CTRL
        if m & Qt.KeyboardModifier.AltModifier:
            out |= hotkeys.MOD_ALT
        if m & Qt.KeyboardModifier.ShiftModifier:
            out |= hotkeys.MOD_SHIFT
        return out

    def keyPressEvent(self, e):
        if not self.listening:
            return super().keyPressEvent(e)
        if e.isAutoRepeat():
            return None
        vk = self.manager.keyboard.virtual_key(
            int(e.nativeVirtualKey()), e.key()
        )
        mods = self._mods(e)
        if vk == 0x1B:
            return self.finish()
        if vk in (0x08, 0x2E) and not mods:
            return self.finish("")
        held = [
            hotkeys.pretty_key(n) for n, flag in hotkeys.MODS if mods & flag
        ]
        if not vk or vk in hotkeys.MODIFIER_VKS:
            self.live, self.note = held, ""
        elif not hotkeys.allowed(mods, vk):
            self.live, self.note = [], i18n.tr("Ajoute Ctrl ou Alt")
        else:
            return self.finish(hotkeys.make(mods, vk))
        self.update()
        return None

    def keyReleaseEvent(self, e):
        if self.listening and not e.isAutoRepeat():
            mods = self._mods(e)
            self.live = [
                hotkeys.pretty_key(n) for n, flag in hotkeys.MODS if mods & flag
            ]
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if _modern_ui:
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        acc = UI["accent"]
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.listening:
            beat = 0.5 + 0.5 * math.sin(time.monotonic() * 6.0)
            p.setPen(QPen(alpha(acc, 150 + 105 * beat), 1.4))
            p.setBrush(mix(FIELD, acc, 0.10 + 0.10 * beat))
        elif self.error:
            p.setPen(QPen(QColor(255, 170, 60, 200), 1.4))
            p.setBrush(QColor(FIELD))
        else:
            p.setPen(QPen(mix(CARD_BORDER, "#70ffffff", self._hover), 1))
            p.setBrush(mix(FIELD, "#20ffffff", self._hover))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        cy = r.center().y()
        if self.listening:
            if self.live:
                x = draw_keycaps(p, self.live, r.left() + 10, cy)
                p.setPen(acc)
                p.setFont(ui_font(13, QFont.Weight.DemiBold))
                p.drawText(
                    QRectF(x + 8, r.top(), 60, r.height()),
                    Qt.AlignmentFlag.AlignVCenter,
                    "+ …",
                )
            else:
                p.setPen(QColor(255, 190, 110) if self.note else acc)
                p.setFont(ui_font(13, QFont.Weight.DemiBold))
                p.drawText(
                    r.adjusted(18, 0, -10, 0),
                    Qt.AlignmentFlag.AlignVCenter,
                    self.note or i18n.tr("Appuie sur les touches…"),
                )
        elif self.combo:
            draw_keycaps(
                p, self.manager.key_names(self.combo), r.left() + 10, cy
            )
        else:
            p.setPen(QColor(DIM))
            p.setFont(ui_font(13))
            p.drawText(
                r.adjusted(18, 0, -10, 0),
                Qt.AlignmentFlag.AlignVCenter,
                i18n.tr("Aucun · clique pour choisir"),
            )
        if not self.listening and self._hover > 0.05 and self.combo:
            p.setPen(alpha(acc, 255 * self._hover))
            p.setFont(ui_font(12, QFont.Weight.DemiBold))
            p.drawText(
                r.adjusted(0, 0, -16, 0),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                i18n.tr("Modifier"),
            )

    def sizeHint(self):
        return QSize(250, 42)
