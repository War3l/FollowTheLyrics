import itertools
import json
import math
import os
import sys

from PyQt6.QtCore import QPointF
from PyQt6.QtCore import QRectF
from PyQt6.QtCore import Qt
from PyQt6.QtCore import QTimer
from PyQt6.QtCore import QUrl
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtGui import QFont
from PyQt6.QtGui import QLinearGradient
from PyQt6.QtGui import QPainter
from PyQt6.QtGui import QPainterPath
from PyQt6.QtGui import QPen
from PyQt6.QtWidgets import QHBoxLayout
from PyQt6.QtWidgets import QLabel
from PyQt6.QtWidgets import QSlider
from PyQt6.QtWidgets import QWidget

if sys.platform == "win32":
    import winreg

BANDS = (31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
LIMIT = 12.0
SHELF_LIMIT = 12.0
BASS_HZ = 105
TREBLE_HZ = 6000
FILE_NAME = "followthelyrics.txt"
INCLUDE = f"Include: {FILE_NAME}"
APO_URL = "https://sourceforge.net/projects/equalizerapo/"
PRESETS = {
    "flat": (0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
    "bass": (7, 6, 5, 3, 1, 0, 0, 0, 0, 0),
    "vocal": (-2, -2, -1, 1, 3, 4, 4, 3, 1, 0),
    "treble": (0, 0, 0, 0, 0, 1, 2, 4, 5, 6),
    "loudness": (6, 5, 2, 0, -1, -1, 0, 2, 4, 5),
    "club": (5, 4, 3, 1, 0, -1, 0, 2, 3, 3),
}
TEXTS = {
    "flat": ("Flat", "Plat", "Plano", "平直", "Ровно", "フラット"),
    "bass": ("Bass", "Basses", "Graves", "低音", "Басы", "低音"),
    "vocal": ("Vocals", "Voix", "Voces", "人声", "Вокал", "ボーカル"),
    "treble": ("Treble", "Aigus", "Agudos", "高音", "Высокие", "高音"),
    "loudness": (
        "Loudness",
        "Loudness",
        "Loudness",
        "响度",
        "Громкость",
        "ラウドネス",
    ),
    "club": ("Club", "Club", "Club", "俱乐部", "Клуб", "クラブ"),
    "custom": ("Custom", "Perso", "Personal", "自定义", "Своё", "カスタム"),
    "mixer": (
        "Mixer",
        "Table de mixage",
        "Mezclador",
        "混音台",
        "Микшер",
        "ミキサー",
    ),
    "mixer_hint": (
        "Drag the faders. Changes are heard right away.",
        "Bouge les curseurs. Le changement s'entend tout de suite.",
        "Mueve los faders. El cambio se oye al instante.",
        "拖动推子，改动会立即生效。",
        "Двигайте ползунки. Изменения слышны сразу.",
        "フェーダーを動かすと、すぐに反映されます。",
    ),
    "on": (
        "Equalizer on",
        "Égaliseur activé",
        "Ecualizador activado",
        "启用均衡器",
        "Эквалайзер включён",
        "イコライザーをオン",
    ),
    "on_hint": (
        "Turn it off to hear the sound as it was.",
        "Désactive-le pour retrouver le son d'origine.",
        "Desactívalo para volver al sonido original.",
        "关闭后恢复原始声音。",
        "Выключите, чтобы вернуть исходный звук.",
        "オフにすると元の音に戻ります。",
    ),
    "preset": (
        "Preset",
        "Préréglage",
        "Preajuste",
        "预设",
        "Пресет",
        "プリセット",
    ),
    "tone": ("Tone", "Tonalité", "Tono", "音调", "Тембр", "トーン"),
    "bass_knob": ("Bass", "Basses", "Graves", "低音", "Басы", "低音"),
    "treble_knob": ("Treble", "Aigus", "Agudos", "高音", "Высокие", "高音"),
    "safe": (
        "Avoid clipping",
        "Éviter la saturation",
        "Evitar saturación",
        "防止削波",
        "Без перегрузки",
        "クリップ防止",
    ),
    "safe_hint": (
        "Lowers the overall level when you boost, so the sound doesn't crackle.",
        "Baisse le niveau général quand tu montes des fréquences, pour que le son ne grésille pas.",
        "Baja el nivel general al subir frecuencias, para que no cruja.",
        "提升频段时降低整体电平，避免爆音。",
        "Снижает общий уровень при усилении, чтобы звук не хрипел.",
        "ブースト時に全体の音量を下げ、音割れを防ぎます。",
    ),
    "reset": (
        "Reset",
        "Réinitialiser",
        "Restablecer",
        "重置",
        "Сбросить",
        "リセット",
    ),
    "engine": (
        "Sound engine",
        "Moteur audio",
        "Motor de audio",
        "音频引擎",
        "Звуковой движок",
        "サウンドエンジン",
    ),
    "apo_ok": (
        "Equalizer APO is installed: the mixer changes the sound of the whole PC.",
        "Equalizer APO est installé : la table de mixage change le son de tout le PC.",
        "Equalizer APO está instalado: el mezclador cambia el sonido de todo el PC.",
        "已安装 Equalizer APO：混音台会改变整台电脑的声音。",
        "Equalizer APO установлен: микшер меняет звук всего ПК.",
        "Equalizer APO がインストールされています。ミキサーは PC 全体の音を変えます。",
    ),
    "apo_missing": (
        "The mixer needs Equalizer APO, a free equalizer for Windows. Install it, tick your speakers or headset in its Device Selector, restart the PC, then come back here.",
        "La table de mixage a besoin d'Equalizer APO, un égaliseur gratuit pour Windows. Installe-le, coche ton casque ou tes enceintes dans son Device Selector, redémarre le PC, puis reviens ici.",
        "El mezclador necesita Equalizer APO, un ecualizador gratuito para Windows. Instálalo, marca tus auriculares o altavoces en su Device Selector, reinicia el PC y vuelve aquí.",
        "混音台需要 Equalizer APO（Windows 免费均衡器）。安装后在 Device Selector 中勾选你的耳机或音箱，重启电脑，再回到这里。",
        "Микшеру нужен Equalizer APO — бесплатный эквалайзер для Windows. Установите его, отметьте наушники или колонки в Device Selector, перезагрузите ПК и вернитесь сюда.",
        "ミキサーには Windows 用の無料イコライザー Equalizer APO が必要です。インストールして Device Selector でヘッドセットやスピーカーにチェックを入れ、PC を再起動してからここに戻ってください。",
    ),
    "apo_denied": (
        "Equalizer APO's config folder is write-protected. Run the app as administrator once.",
        "Le dossier de réglages d'Equalizer APO est protégé. Lance l'appli une fois en administrateur.",
        "La carpeta de ajustes de Equalizer APO está protegida. Abre la app una vez como administrador.",
        "Equalizer APO 的配置文件夹受保护。请以管理员身份运行一次应用。",
        "Папка настроек Equalizer APO защищена. Запустите приложение один раз от имени администратора.",
        "Equalizer APO の設定フォルダーが保護されています。一度アプリを管理者として実行してください。",
    ),
    "linux": (
        "For now the mixer works on Windows, with Equalizer APO.",
        "Pour l'instant, la table de mixage marche sous Windows, avec Equalizer APO.",
        "Por ahora el mezclador funciona en Windows, con Equalizer APO.",
        "目前混音台仅支持 Windows（配合 Equalizer APO）。",
        "Пока микшер работает только в Windows с Equalizer APO.",
        "現在、ミキサーは Windows（Equalizer APO）でのみ動作します。",
    ),
    "get_apo": (
        "Get Equalizer APO",
        "Télécharger Equalizer APO",
        "Descargar Equalizer APO",
        "下载 Equalizer APO",
        "Скачать Equalizer APO",
        "Equalizer APO を入手",
    ),
    "check": (
        "Check again",
        "Vérifier",
        "Comprobar",
        "重新检测",
        "Проверить",
        "再確認",
    ),
}
LANGS = ("en", "fr", "es", "zh", "ru", "ja")

api = None
_lang = "en"
_mixer = None


def t(key):
    values = TEXTS[key]
    return values[LANGS.index(_lang)] if _lang in LANGS else values[0]


def fmt_hz(hz):
    return f"{hz // 1000}k" if hz >= 1000 else str(hz)


def default_settings():
    return {
        "enabled": True,
        "preset": "flat",
        "gains": list(PRESETS["flat"]),
        "bass": 0.0,
        "treble": 0.0,
        "safe": True,
    }


def clean(data):
    out = default_settings()
    if not isinstance(data, dict):
        return out
    out["enabled"] = bool(data.get("enabled", True))
    out["safe"] = bool(data.get("safe", True))
    preset = data.get("preset")
    out["preset"] = (
        preset if preset in PRESETS or preset == "custom" else "flat"
    )
    gains = data.get("gains")
    if isinstance(gains, list) and len(gains) == len(BANDS):
        out["gains"] = [clamp(g, LIMIT) for g in gains]
    out["bass"] = clamp(data.get("bass", 0), SHELF_LIMIT)
    out["treble"] = clamp(data.get("treble", 0), SHELF_LIMIT)
    return out


def clamp(value, limit):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(value):
        return 0.0
    return round(max(-limit, min(limit, value)), 1)


def preamp(settings):
    if not settings["safe"]:
        return 0.0
    boost = max(0.0, *settings["gains"]) + max(
        0.0, settings["bass"], settings["treble"]
    )
    return -round(boost, 1)


def render_config(settings):
    lines = ["# Written by FollowTheLyrics (Equalizer add-on)"]
    if not settings["enabled"]:
        lines.append("Preamp: 0 dB")
        return "\n".join(lines) + "\n"
    lines.append(f"Preamp: {preamp(settings):.1f} dB")
    if settings["bass"]:
        lines.append(
            f"Filter: ON LSC Fc {BASS_HZ} Hz Gain {settings['bass']:.1f} dB"
        )
    if settings["treble"]:
        lines.append(
            f"Filter: ON HSC Fc {TREBLE_HZ} Hz Gain {settings['treble']:.1f} dB"
        )
    bands = "; ".join(
        f"{hz} {g:.1f}" for hz, g in zip(BANDS, settings["gains"], strict=True)
    )
    lines.append(f"GraphicEQ: {bands}")
    return "\n".join(lines) + "\n"


def apo_config_dir():
    if sys.platform != "win32":
        return None
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\EqualizerAPO",
                0,
                winreg.KEY_READ | view,
            ) as key:
                for name in ("ConfigPath", "InstallPath"):
                    try:
                        value, _ = winreg.QueryValueEx(key, name)
                    except OSError:
                        continue
                    path = str(value)
                    if name == "InstallPath":
                        path = os.path.join(path, "config")
                    if os.path.isdir(path):
                        return path
        except OSError:
            continue
    fallback = os.path.join(
        os.environ.get("PROGRAMFILES", r"C:\Program Files"),
        "EqualizerAPO",
        "config",
    )
    return fallback if os.path.isdir(fallback) else None


def write_apo(folder, settings):
    with open(os.path.join(folder, FILE_NAME), "w", encoding="utf-8") as f:
        f.write(render_config(settings))
    main = os.path.join(folder, "config.txt")
    try:
        with open(main, encoding="utf-8-sig") as f:
            current = f.read()
    except FileNotFoundError:
        current = ""
    if INCLUDE not in current.splitlines():
        sep = "" if not current or current.endswith("\n") else "\n"
        with open(main, "a", encoding="utf-8") as f:
            f.write(f"{sep}{INCLUDE}\n")


class Store:
    def __init__(self, folder):
        self.path = os.path.join(folder, "settings.json") if folder else None
        self.data = default_settings()
        if self.path:
            try:
                with open(self.path, encoding="utf-8") as f:
                    self.data = clean(json.load(f))
            except (OSError, ValueError):
                pass

    def save(self):
        if not self.path:
            return
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f)
        except OSError:
            pass


class Board(QWidget):
    changed = pyqtSignal()

    def __init__(self, gains):
        super().__init__()
        self.gains = list(gains)
        self.grab = -1
        self.hover = -1
        self.dim = False
        self.setMinimumHeight(300)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_gains(self, gains):
        self.gains = list(gains)
        self.update()

    def lanes(self):
        r = QRectF(self.rect()).adjusted(8, 34, -8, -34)
        step = r.width() / len(BANDS)
        return r, step

    def lane_at(self, x):
        r, step = self.lanes()
        i = int((x - r.left()) // step)
        return i if 0 <= i < len(BANDS) else -1

    def value_at(self, y):
        r, _ = self.lanes()
        frac = (y - r.top()) / max(1.0, r.height())
        return clamp(LIMIT - frac * 2 * LIMIT, LIMIT)

    def y_of(self, gain):
        r, _ = self.lanes()
        return r.top() + (LIMIT - gain) / (2 * LIMIT) * r.height()

    def mousePressEvent(self, e):
        self.grab = self.lane_at(e.position().x())
        self.drag(e)

    def mouseMoveEvent(self, e):
        if self.grab >= 0:
            self.drag(e)
            return
        lane = self.lane_at(e.position().x())
        if lane != self.hover:
            self.hover = lane
            self.update()

    def mouseReleaseEvent(self, _):
        self.grab = -1
        self.update()

    def mouseDoubleClickEvent(self, e):
        lane = self.lane_at(e.position().x())
        if lane >= 0:
            self.gains[lane] = 0.0
            self.update()
            self.changed.emit()

    def leaveEvent(self, _):
        self.hover = -1
        self.update()

    def drag(self, e):
        if self.grab < 0:
            return
        value = round(self.value_at(e.position().y()) * 2) / 2
        if value != self.gains[self.grab]:
            self.gains[self.grab] = value
            self.update()
            self.changed.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(0.45 if self.dim else 1.0)
        r, step = self.lanes()
        mid = self.y_of(0)
        small = QFont(self.font())
        small.setPixelSize(11)
        p.setFont(small)
        for db in (12, 6, 0, -6, -12):
            y = self.y_of(db)
            p.setPen(QPen(QColor(255, 255, 255, 34 if db else 70), 1))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
        points = []
        for i, gain in enumerate(self.gains):
            cx = r.left() + step * (i + 0.5)
            track = QRectF(cx - 3, r.top(), 6, r.height())
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 22))
            p.drawRoundedRect(track, 3, 3)
            y = self.y_of(gain)
            fill = QRectF(cx - 3, min(y, mid), 6, abs(mid - y))
            grad = QLinearGradient(0, r.top(), 0, r.bottom())
            grad.setColorAt(0, QColor(255, 255, 255, 230))
            grad.setColorAt(1, QColor(255, 255, 255, 120))
            p.setBrush(grad)
            p.drawRoundedRect(fill, 3, 3)
            points.append(QPointF(cx, y))
        if points:
            path = QPainterPath(points[0])
            for a, b in itertools.pairwise(points):
                mx = (a.x() + b.x()) / 2
                path.cubicTo(QPointF(mx, a.y()), QPointF(mx, b.y()), b)
            for width, alpha in ((10, 22), (5, 40), (2, 210)):
                p.setPen(QPen(QColor(255, 255, 255, alpha), width))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(path)
        bold = QFont(small)
        bold.setWeight(QFont.Weight.DemiBold)
        for i, pt in enumerate(points):
            active = i in (self.grab, self.hover)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 60 if active else 30))
            p.drawEllipse(pt, 15, 15)
            p.setBrush(QColor("#ffffff"))
            p.drawEllipse(pt, 9, 9)
            p.setBrush(QColor("#0b0b0d"))
            p.drawEllipse(pt, 3, 3)
            cx = pt.x()
            p.setFont(bold)
            p.setPen(QColor(255, 255, 255, 235 if active else 160))
            gain = self.gains[i]
            label = f"{gain:+.1f}" if gain else "0"
            p.drawText(
                QRectF(cx - step / 2, r.top() - 30, step, 20),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
            p.setFont(small)
            p.setPen(QColor(255, 255, 255, 140))
            p.drawText(
                QRectF(cx - step / 2, r.bottom() + 10, step, 20),
                Qt.AlignmentFlag.AlignCenter,
                fmt_hz(BANDS[i]),
            )
        p.end()


class Mixer:
    def __init__(self, ui):
        self.ui = ui
        self.store = Store(str(api.data_dir) if api else None)
        self.folder = apo_config_dir()
        self.denied = False
        self.timer = QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self.apply)
        self.building = True
        self.cards = [self.engine_card(), self.mixer_card(), self.tone_card()]
        self.building = False
        self.refresh_engine()

    def engine_card(self):
        ui = self.ui
        card = ui.Card(t("engine"))
        self.engine_text = QLabel()
        self.engine_text.setWordWrap(True)
        self.engine_text.setProperty("role", "hint")
        card.add(self.engine_text)
        self.get_btn = ui.button(t("get_apo"), "main")
        self.get_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(APO_URL))
        )
        self.check_btn = ui.button(t("check"))
        self.check_btn.clicked.connect(self.recheck)
        card.add(ui.hbox(self.get_btn, self.check_btn))
        return card

    def mixer_card(self):
        ui = self.ui
        d = self.store.data
        card = ui.Card(t("mixer"), t("mixer_hint"))
        self.toggle = ui.widgets.Toggle()
        self.toggle.setChecked(d["enabled"])
        self.toggle.toggled.connect(self.on_toggle)
        card.add_row(t("on"), self.toggle, t("on_hint"))
        names = {k: t(k) for k in (*PRESETS, "custom")}
        self.presets = ui.widgets.Segmented(names)
        self.presets.set_value(d["preset"])
        self.presets.changed.connect(self.on_preset)
        card.add_row(t("preset"), self.presets)
        self.board = Board(d["gains"])
        self.board.changed.connect(self.on_board)
        card.add(self.board)
        reset = ui.button(t("reset"))
        reset.clicked.connect(lambda: self.on_preset("flat"))
        card.add(ui.hbox(reset))
        return card

    def tone_card(self):
        ui = self.ui
        d = self.store.data
        card = ui.Card(t("tone"))
        self.bass = self.knob(d["bass"], "bass")
        self.treble = self.knob(d["treble"], "treble")
        card.add_row(t("bass_knob"), self.bass[0])
        card.add_row(t("treble_knob"), self.treble[0])
        self.safe = ui.widgets.Toggle()
        self.safe.setChecked(d["safe"])
        self.safe.toggled.connect(self.on_safe)
        card.add_row(t("safe"), self.safe, t("safe_hint"))
        return card

    def knob(self, value, key):
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(-24, 24)
        slider.setFixedWidth(260)
        slider.setValue(round(value * 2))
        label = QLabel()
        label.setProperty("role", "value")
        label.setFixedWidth(70)

        def changed(v):
            db = v / 2
            label.setText(f"{db:+.1f} dB" if db else "0 dB")
            if not self.building:
                self.store.data[key] = db
                self.schedule()

        slider.valueChanged.connect(changed)
        changed(slider.value())
        lay.addWidget(slider)
        lay.addWidget(label)
        return box, slider

    def on_toggle(self, on):
        self.store.data["enabled"] = bool(on)
        self.board.dim = not on
        self.board.update()
        self.schedule()

    def on_safe(self, on):
        self.store.data["safe"] = bool(on)
        self.schedule()

    def on_preset(self, key):
        if key == "custom":
            self.store.data["preset"] = "custom"
            self.store.save()
            return
        gains = list(PRESETS.get(key, PRESETS["flat"]))
        self.store.data["preset"] = key
        self.store.data["gains"] = [float(g) for g in gains]
        self.presets.set_value(key)
        self.board.set_gains(gains)
        self.schedule()

    def on_board(self):
        self.store.data["gains"] = list(self.board.gains)
        if self.store.data["preset"] != "custom":
            self.store.data["preset"] = "custom"
            self.presets.set_value("custom")
        self.schedule()

    def schedule(self):
        if not self.building:
            self.timer.start()

    def apply(self):
        self.store.save()
        if self.folder is None:
            return
        try:
            write_apo(self.folder, self.store.data)
            self.denied = False
        except PermissionError:
            self.denied = True
        except OSError as exc:
            if api:
                api.log(f"could not write Equalizer APO config: {exc}")
        self.refresh_engine()

    def recheck(self):
        self.folder = apo_config_dir()
        if self.folder is not None:
            self.apply()
        self.refresh_engine()

    def refresh_engine(self):
        self.board.dim = not self.store.data["enabled"]
        if sys.platform != "win32":
            self.engine_text.setText(t("linux"))
            self.get_btn.hide()
            self.check_btn.hide()
        elif self.folder is None:
            self.engine_text.setText(t("apo_missing"))
            self.get_btn.show()
            self.check_btn.show()
        elif self.denied:
            self.engine_text.setText(t("apo_denied"))
            self.get_btn.hide()
            self.check_btn.show()
        else:
            self.engine_text.setText(t("apo_ok"))
            self.get_btn.hide()
            self.check_btn.hide()


def on_enable(app_api):
    global api
    api = app_api
    folder = apo_config_dir()
    if folder is None:
        return
    try:
        write_apo(folder, Store(str(app_api.data_dir)).data)
    except OSError as exc:
        app_api.log(f"could not write Equalizer APO config: {exc}")


def tab_widgets(ui):
    global _lang, _mixer
    _lang = getattr(ui, "lang", "en")
    _mixer = Mixer(ui)
    return _mixer.cards


def on_disable():
    folder = apo_config_dir()
    if folder is None:
        return
    path = os.path.join(folder, FILE_NAME)
    try:
        if os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                f.write("Preamp: 0 dB\n")
    except OSError:
        pass
