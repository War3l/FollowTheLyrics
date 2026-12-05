from PyQt6.QtCore import QPointF
from PyQt6.QtCore import QRectF
from PyQt6.QtCore import Qt
from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtGui import QFont
from PyQt6.QtGui import QPainter
from PyQt6.QtGui import QPainterPath
from PyQt6.QtGui import QPen
from PyQt6.QtWidgets import QAbstractButton
from PyQt6.QtWidgets import QHBoxLayout
from PyQt6.QtWidgets import QLabel
from PyQt6.QtWidgets import QSlider
from PyQt6.QtWidgets import QWidget

SKIP = 10
TEXTS = {
    "title": {
        "en": "Remote",
        "fr": "Télécommande",
        "es": "Mando",
        "zh": "遥控",
        "ru": "Пульт",
        "ja": "リモコン",
    },
    "hint": {
        "en": "Control the music that is playing.",
        "fr": "Contrôle la musique qui joue.",
        "es": "Controla la música que suena.",
        "zh": "控制正在播放的音乐。",
        "ru": "Управляйте играющей музыкой.",
        "ja": "再生中の音楽を操作します。",
    },
    "volume": {
        "en": "Volume",
        "fr": "Volume",
        "es": "Volumen",
        "zh": "音量",
        "ru": "Громкость",
        "ja": "音量",
    },
    "no_volume": {
        "en": "This player doesn't let the app change its volume.",
        "fr": "Ce lecteur ne laisse pas l'appli changer son volume.",
        "es": "Este reproductor no deja que la app cambie su volumen.",
        "zh": "此播放器不允许应用更改其音量。",
        "ru": "Этот плеер не даёт приложению менять громкость.",
        "ja": "このプレーヤーはアプリからの音量変更に対応していません。",
    },
    "idle": {
        "en": "Start some music to control it from here.",
        "fr": "Lance une musique pour la contrôler d'ici.",
        "es": "Pon música para controlarla desde aquí.",
        "zh": "播放音乐后即可在这里控制。",
        "ru": "Включите музыку, чтобы управлять ею отсюда.",
        "ja": "音楽を再生すると、ここから操作できます。",
    },
}

api = None


def text(key, lang):
    item = TEXTS[key]
    return item.get(lang) or item["en"]


class RoundButton(QAbstractButton):
    def __init__(self, kind, size, main=False):
        super().__init__()
        self.kind = kind
        self.main = main
        self.playing = False
        self.hover = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def enterEvent(self, e):
        self.hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.hover = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        on = self.isEnabled()
        p.setOpacity(1.0 if on else 0.32)
        if self.main:
            if self.hover and on:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 40))
                p.drawEllipse(r.adjusted(-2, -2, 2, 2))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#ffffff"))
            p.drawEllipse(r)
            ink = QColor("#0b0b0d")
        else:
            alpha = 36 if self.hover and on else 18
            p.setPen(QPen(QColor(255, 255, 255, 46), 1))
            p.setBrush(QColor(255, 255, 255, alpha))
            p.drawEllipse(r)
            ink = QColor("#ffffff")
        c = r.center()
        s = r.width() * (0.2 if self.main else 0.22)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ink)
        if self.kind == "play":
            if self.playing:
                w, h = s * 0.55, s * 1.9
                p.drawRoundedRect(
                    QRectF(c.x() - s * 0.8, c.y() - h / 2, w, h), 2, 2
                )
                p.drawRoundedRect(
                    QRectF(c.x() + s * 0.25, c.y() - h / 2, w, h), 2, 2
                )
            else:
                self.triangle(p, c.x() + s * 0.15, c.y(), s * 1.05, 1)
        elif self.kind in ("next", "previous"):
            d = 1 if self.kind == "next" else -1
            self.triangle(p, c.x() - d * s * 0.15, c.y(), s * 0.9, d)
            p.drawRoundedRect(
                QRectF(
                    c.x() + d * s * 0.75 - s * 0.14,
                    c.y() - s * 0.9,
                    s * 0.28,
                    s * 1.8,
                ),
                1.5,
                1.5,
            )
        else:
            d = 1 if self.kind == "forward" else -1
            pen = QPen(ink, max(1.6, r.width() / 22))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            arc = QRectF(c.x() - s * 1.55, c.y() - s * 1.55, s * 3.1, s * 3.1)
            p.drawArc(
                arc, (60 if d > 0 else 120) * 16, (-300 if d > 0 else 300) * 16
            )
            tip = QPointF(c.x() + d * s * 0.75, c.y() - s * 1.35)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(ink)
            head = QPainterPath()
            head.moveTo(tip + QPointF(d * s * 0.55, 0))
            head.lineTo(tip + QPointF(-d * s * 0.15, -s * 0.5))
            head.lineTo(tip + QPointF(-d * s * 0.15, s * 0.5))
            head.closeSubpath()
            p.drawPath(head)
            f = QFont(self.font())
            f.setPixelSize(max(9, int(s * 1.05)))
            f.setWeight(QFont.Weight.DemiBold)
            p.setFont(f)
            p.setPen(ink)
            p.drawText(arc, Qt.AlignmentFlag.AlignCenter, str(SKIP))
        p.end()

    @staticmethod
    def triangle(p, cx, cy, s, d):
        path = QPainterPath()
        path.moveTo(cx + d * s, cy)
        path.lineTo(cx - d * s * 0.75, cy - s)
        path.lineTo(cx - d * s * 0.75, cy + s)
        path.closeSubpath()
        p.drawPath(path)


class Remote(QWidget):
    def __init__(self, ui):
        super().__init__()
        self.ui = ui
        self.player = ui.player
        lang = ui.lang
        card = ui.Card(text("title", lang), text("hint", lang))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(card)
        self.buttons = {
            "previous": RoundButton("previous", 46),
            "back": RoundButton("back", 46),
            "play": RoundButton("play", 62, main=True),
            "forward": RoundButton("forward", 46),
            "next": RoundButton("next", 46),
        }
        self.buttons["previous"].clicked.connect(self.player.previous)
        self.buttons["back"].clicked.connect(lambda: self.player.seek(-SKIP))
        self.buttons["play"].clicked.connect(self.toggle)
        self.buttons["forward"].clicked.connect(lambda: self.player.seek(SKIP))
        self.buttons["next"].clicked.connect(self.player.next)
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 4, 0, 4)
        rl.setSpacing(16)
        rl.addStretch(1)
        for b in self.buttons.values():
            rl.addWidget(b, 0, Qt.AlignmentFlag.AlignVCenter)
        rl.addStretch(1)
        card.add(row)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setFixedWidth(260)
        self.slider.valueChanged.connect(self.on_volume)
        self.level = QLabel("–")
        self.level.setProperty("role", "value")
        self.level.setFixedWidth(52)
        vol = QWidget()
        vl = QHBoxLayout(vol)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(12)
        vl.addWidget(self.slider)
        vl.addWidget(self.level)
        card.add_row(text("volume", lang), vol)
        self.note = QLabel(text("idle", lang))
        self.note.setProperty("role", "hint")
        self.note.setWordWrap(True)
        card.add(self.note)
        self.dragging = False
        self.updating = False
        self.slider.sliderPressed.connect(
            lambda: setattr(self, "dragging", True)
        )
        self.slider.sliderReleased.connect(
            lambda: setattr(self, "dragging", False)
        )
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(500)
        self.refresh()

    def toggle(self):
        b = self.buttons["play"]
        b.playing = not b.playing
        b.update()
        self.player.play_pause()

    def on_volume(self, value):
        self.level.setText(f"{value} %")
        if self.slider.isEnabled() and not self.updating:
            self.player.set_volume(value / 100)

    def refresh(self):
        if not self.isVisible():
            return
        state = self.player.state() if self.player is not None else {}
        lang = self.ui.lang
        for key, cap in (
            ("previous", "previous"),
            ("back", "seek"),
            ("play", "play_pause"),
            ("forward", "seek"),
            ("next", "next"),
        ):
            self.buttons[key].setEnabled(bool(state.get(cap)))
        play = self.buttons["play"]
        if bool(state.get("playing")) != play.playing:
            play.playing = bool(state.get("playing"))
            play.update()
        volume = state.get("volume")
        self.slider.setEnabled(volume is not None)
        if volume is not None and not self.dragging:
            self.updating = True
            self.slider.setValue(round(volume * 100))
            self.updating = False
            self.level.setText(f"{round(volume * 100)} %")
        elif volume is None:
            self.level.setText("–")
        if not state:
            self.note.setText(text("idle", lang))
            self.note.show()
        elif volume is None:
            self.note.setText(text("no_volume", lang))
            self.note.show()
        else:
            self.note.hide()


def on_enable(app_api):
    global api
    api = app_api


def home_widget(ui):
    if getattr(ui, "player", None) is None:
        return None
    return Remote(ui)
