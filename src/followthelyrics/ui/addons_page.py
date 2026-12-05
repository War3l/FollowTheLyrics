import logging
import math
import os
import tempfile
from pathlib import Path

from PyQt6.QtCore import QPointF
from PyQt6.QtCore import QRectF
from PyQt6.QtCore import Qt
from PyQt6.QtCore import QThread
from PyQt6.QtCore import QUrl
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtGui import QFont
from PyQt6.QtGui import QPainter
from PyQt6.QtGui import QPainterPath
from PyQt6.QtGui import QPixmap
from PyQt6.QtGui import QPolygonF
from PyQt6.QtWidgets import QDialog
from PyQt6.QtWidgets import QFileDialog
from PyQt6.QtWidgets import QFrame
from PyQt6.QtWidgets import QGridLayout
from PyQt6.QtWidgets import QHBoxLayout
from PyQt6.QtWidgets import QLabel
from PyQt6.QtWidgets import QMessageBox
from PyQt6.QtWidgets import QScrollArea
from PyQt6.QtWidgets import QVBoxLayout
from PyQt6.QtWidgets import QWidget

from followthelyrics import i18n
from followthelyrics.addons import catalogue as cat
from followthelyrics.ui import widgets

logger = logging.getLogger(__name__)
GOOD = "#7ee2a8"
WARN = "#f2c14e"
MAX_IMAGE = 6 * 1024 * 1024


class Task(QThread):
    completed = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, job, parent=None):
        super().__init__(parent)
        self.job = job

    def run(self):
        try:
            self.completed.emit(self.job())
        except Exception as exc:
            logger.exception("Add-on action failed")
            logger.warning("Add-on task failed", exc_info=True)
            self.failed.emit(str(exc))


def label(text, role="hint", wrap=True):
    w = QLabel(text)
    w.setProperty("role", role)
    w.setWordWrap(wrap)
    return w


def star(color, size=14):
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    c, outer, inner = size, size * 0.95, size * 0.4
    pts = []
    for i in range(10):
        r = outer if i % 2 == 0 else inner
        a = -math.pi / 2 + i * math.pi / 5
        pts.append(QPointF(c + r * math.cos(a), c + r * math.sin(a)))
    p.drawPolygon(QPolygonF(pts))
    p.end()
    pm.setDevicePixelRatio(2.0)
    return pm


def badge(verified):
    box = QWidget()
    lay = QHBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(6)
    color = GOOD if verified else WARN
    if verified:
        icon = QLabel()
        icon.setPixmap(star(GOOD))
        lay.addWidget(icon)
    text = QLabel(
        i18n.tr("Utilisateur vérifié") if verified else i18n.tr("Non vérifié")
    )
    text.setStyleSheet(f"color: {color}; font-weight: 700;")
    lay.addWidget(text)
    return box


def author_link(login):
    if not login:
        return label(i18n.tr("Auteur inconnu"))
    w = QLabel(
        f'<a style="color: {widgets.TEXT}; text-decoration: none;" '
        f'href="{cat.profile_url(login)}">@{login}</a>'
    )
    w.setOpenExternalLinks(True)
    return w


def round_pixmap(data, size):
    src = QPixmap()
    if not data or not src.loadFromData(data):
        return None
    scale = 2
    src = src.scaled(
        size * scale,
        size * scale,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addEllipse(QRectF(0, 0, size * scale, size * scale))
    p.setClipPath(path)
    p.drawPixmap(0, 0, src)
    p.end()
    pm.setDevicePixelRatio(scale)
    return pm


class AddonTile(QFrame):
    RADIUS = 26

    def __init__(self, addon, kind, on_click):
        super().__init__()
        self.setProperty("role", "card")
        self.setObjectName("AddonTile")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.on_click = on_click
        self.kind = kind
        self.name = addon.name
        self.image = None
        self.thumb = 160
        self.lay = QVBoxLayout(self)
        self.lay.setSpacing(8)
        self.place()

    def place(self):
        self.thumb = max(120, int(self.width() * 0.5))
        self.lay.setContentsMargins(20, self.thumb + 16, 20, 20)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.place()

    def set_image(self, data):
        pm = QPixmap()
        if data and pm.loadFromData(data):
            self.image = pm
            self.update()

    def enterEvent(self, event):
        self.setStyleSheet(
            "QFrame#AddonTile { border-color: rgba(255,255,255,0.32); }"
        )
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setStyleSheet("")
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self.on_click()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.thumb
        outline = QPainterPath()
        outline.addRoundedRect(
            QRectF(0.5, 0.5, w - 1, self.height() - 1), self.RADIUS, self.RADIUS
        )
        top = QPainterPath()
        top.addRect(QRectF(0, 0, w, h))
        p.setClipPath(outline.intersected(top))
        p.fillRect(0, 0, w, h, QColor("#0b0b0d"))
        if self.image is not None:
            img = self.image.scaled(
                w,
                h,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            p.drawPixmap((w - img.width()) // 2, (h - img.height()) // 2, img)
        else:
            size = min(56, h // 3)
            widgets.draw_logo_glow(
                p, QRectF((w - size) / 2, (h - size) / 2, size, size)
            )
        p.setClipping(False)
        p.setPen(QColor(255, 255, 255, 36))
        p.drawLine(0, h, w, h)
        if self.kind:
            font = widgets.ui_font(12, QFont.Weight.Bold)
            p.setFont(font)
            tw = p.fontMetrics().horizontalAdvance(self.kind)
            pill = QRectF(14, 14, tw + 22, 26)
            p.setPen(QColor(255, 255, 255, 50))
            p.setBrush(QColor(0, 0, 0, 150))
            p.drawRoundedRect(pill, 13, 13)
            p.setPen(QColor(widgets.TEXT))
            p.drawText(pill, Qt.AlignmentFlag.AlignCenter, self.kind)
        p.end()


class AddonsPage:
    def __init__(self, app, card, button, hbox):
        self.app = app
        self.Card = card
        self.button = button
        self.hbox = hbox
        self.catalogue = cat.Catalogue()
        self.listing = cat.Listing([], frozenset({cat.OWNER}))
        self.loaded = False
        self.tasks = set()
        self.dialog = None
        self.images = {}

    def cards(self):
        top = self.Card(
            i18n.tr("Catalogue"),
            i18n.tr(
                "Des add-ons faits par la communauté. Ceux des auteurs "
                "vérifiés sont relus et sûrs ; les autres, installe-les "
                "seulement si tu leur fais confiance."
            ),
        )
        self.refresh_btn = self.button(i18n.tr("Actualiser"))
        self.refresh_btn.clicked.connect(self.refresh)
        site = self.button(i18n.tr("Voir le site des add-ons"))
        site.clicked.connect(lambda: self.open_url(cat.SITE_URL))
        zip_btn = self.button(i18n.tr("Installer un ZIP"))
        zip_btn.clicked.connect(self.install_zip)
        top.add(self.hbox(self.refresh_btn, site, zip_btn))
        self.status = top.add(label(i18n.tr("Pas encore chargé.")))
        self.list_box = QWidget()
        self.list_lay = QGridLayout(self.list_box)
        self.list_lay.setContentsMargins(0, 0, 0, 0)
        self.list_lay.setHorizontalSpacing(16)
        self.list_lay.setVerticalSpacing(16)
        self.list_lay.setColumnStretch(0, 1)
        self.list_lay.setColumnStretch(1, 1)
        self.installed = self.Card(i18n.tr("Installés"))
        self.installed_box = QWidget()
        self.installed_lay = QVBoxLayout(self.installed_box)
        self.installed_lay.setContentsMargins(0, 0, 0, 0)
        self.installed_lay.setSpacing(12)
        self.installed.add(self.installed_box)
        make = self.Card(
            i18n.tr("Créer un add-on"),
            i18n.tr(
                "Publie ton add-on avec ton compte GitHub : il apparaîtra "
                "ici pour tout le monde."
            ),
        )
        submit = self.button(i18n.tr("Proposer un add-on"))
        submit.clicked.connect(lambda: self.open_url(cat.SUBMIT_URL))
        guide = self.button(i18n.tr("Le guide"))
        guide.clicked.connect(
            lambda: self.open_url(
                f"https://github.com/{cat.REPO}/blob/main/how-to.md"
            )
        )
        make.add(self.hbox(submit, guide))
        self.render_installed()
        return [top, self.list_box, self.installed, make]

    def open_url(self, url):
        QDesktopServices.openUrl(QUrl(url))

    def shown(self):
        if not self.loaded:
            self.loaded = True
            self.refresh()

    def run(self, job, done, failed=None):
        task = Task(job)
        self.tasks.add(task)
        task.completed.connect(done)
        task.failed.connect(failed or self.failed)
        task.finished.connect(lambda: self.tasks.discard(task))
        task.start()
        return task

    def failed(self, message):
        self.status.setText(i18n.tr("Ça n'a pas marché : {}").format(message))
        self.refresh_btn.setEnabled(True)

    def refresh(self):
        self.status.setText(i18n.tr("Chargement du catalogue…"))
        self.refresh_btn.setEnabled(False)
        self.run(self.catalogue.fetch, self.show_listing)

    @staticmethod
    def clear(layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def show_listing(self, listing):
        self.listing = listing
        self.refresh_btn.setEnabled(True)
        n = len(listing.addons)
        self.status.setText(
            i18n.tr("{} add-on(s) disponible(s).").format(n)
            if n
            else i18n.tr("Aucun add-on publié pour l'instant.")
        )
        self.clear(self.list_lay)
        ordered = sorted(
            listing.addons,
            key=lambda a: (not listing.is_verified(a.author), a.name.lower()),
        )
        for n, addon in enumerate(ordered):
            self.list_lay.addWidget(self.entry_card(addon), n // 2, n % 2)

    def local(self, addon):
        return self.app.addons.get(addon.id)

    def action_text(self, addon):
        local = self.local(addon)
        if addon.kind == "external":
            before = self.app.addons.external_version(addon.id)
            if before and cat.is_newer(before, addon.version):
                return i18n.tr("Télécharger la mise à jour"), True
            return i18n.tr("Télécharger"), True
        if local is None:
            return i18n.tr("Installer"), True
        if cat.is_newer(local.version, addon.version):
            return i18n.tr("Mettre à jour"), True
        return i18n.tr("Installé"), False

    def load_image(self, url, done):
        if not url:
            return
        if url in self.images:
            done(self.images[url])
            return

        def keep(data, u=url):
            self.images[u] = data
            done(data)

        self.run(lambda: self.fetch_image(url), keep, lambda _msg: None)

    def kind_text(self, addon):
        if addon.integration:
            return cat.INTEGRATIONS.get(addon.integration, "")
        if addon.kind == "external":
            return i18n.tr("Téléchargement")
        return i18n.tr("Fonction")

    def by_line(self, login):
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        if login:
            pic = QLabel()
            pic.setFixedSize(22, 22)
            lay.addWidget(pic)

            def show(data, target=pic):
                pm = round_pixmap(data, 22)
                if pm is not None:
                    target.setPixmap(pm)

            self.load_image(f"https://github.com/{login}.png?size=64", show)
        lay.addWidget(author_link(login))
        lay.addWidget(badge(self.listing.is_verified(login)))
        lay.addStretch(1)
        return row

    def entry_card(self, addon):
        tile = AddonTile(
            addon, self.kind_text(addon), lambda a=addon: self.details(a)
        )
        gallery = addon.gallery()
        if gallery:
            self.load_image(gallery[0], tile.set_image)
        name = label(addon.name, "cardtitle", False)
        name.setStyleSheet("font-size: 21px; font-weight: 700;")
        tile.lay.addWidget(name)
        tile.lay.addWidget(label(f"v{addon.version}", "hint", False))
        tile.lay.addWidget(self.by_line(addon.author))
        short = addon.description.split("\n", 1)[0]
        if len(short) > 190:
            short = short[:190].rsplit(" ", 1)[0] + "…"
        desc = label(short)
        desc.setStyleSheet("font-size: 13px;")
        tile.lay.addWidget(desc)
        tile.lay.addStretch(1)
        text, enabled = self.action_text(addon)
        act = self.button(text, "main" if enabled else "ghost")
        act.setEnabled(enabled)
        act.clicked.connect(lambda _=False, a=addon: self.get(a))
        tile.lay.addWidget(self.hbox(act))
        return tile

    def details(self, addon):
        d = QDialog(self.installed.window())
        d.setWindowTitle(addon.name)
        d.setObjectName("AddonDialog")
        d.setStyleSheet("QDialog#AddonDialog { background: #121214; }")
        d.resize(760, 720)
        outer = QVBoxLayout(d)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        inner = QWidget()
        inner.setObjectName("Content")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(24, 22, 24, 22)
        lay.setSpacing(12)
        scroll.setWidget(inner)
        outer.addWidget(scroll)
        pics = []
        for _url in addon.gallery():
            pic = QLabel()
            pic.hide()
            pics.append(pic)
        title = label(f"{addon.name}  ·  v{addon.version}", "cardtitle", False)
        title.setStyleSheet("font-size: 22px; font-weight: 700;")
        lay.addWidget(title)
        lay.addWidget(self.by_line(addon.author))
        lay.addWidget(label(addon.description, "text"))
        if addon.credits:
            lay.addWidget(label(i18n.tr("Crédits : {}").format(addon.credits)))
        if addon.instructions:
            lay.addWidget(label(addon.instructions))
        if not self.listing.is_verified(addon.author):
            lay.addWidget(
                label(
                    i18n.tr(
                        "Cet auteur n'est pas vérifié. Un add-on peut lire "
                        "tes fichiers et utiliser internet : installe-le "
                        "seulement si tu lui fais confiance."
                    )
                )
            )
        row = []
        text, enabled = self.action_text(addon)
        act = self.button(text, "main")
        act.setEnabled(enabled)
        act.clicked.connect(lambda: self.accept_and_get(d, addon))
        row.append(act)
        if addon.homepage:
            page = self.button(i18n.tr("Page de l'add-on"))
            page.clicked.connect(lambda: self.open_url(addon.homepage))
            row.append(page)
        lay.addWidget(self.hbox(*row))
        for n, (url, pic) in enumerate(zip(addon.gallery(), pics, strict=True)):
            if n == 0:
                lay.insertWidget(0, pic)
            else:
                lay.addWidget(pic)
            self.load_image(url, lambda data, t=pic: self.set_image(t, data))
        lay.addStretch(1)
        self.dialog = d
        d.show()

    def accept_and_get(self, dialog, addon):
        dialog.accept()
        self.get(addon)

    def fetch_image(self, url):
        with self.catalogue._open(url) as reply:
            data = reply.read(MAX_IMAGE + 1)
        return data if len(data) <= MAX_IMAGE else b""

    @staticmethod
    def set_image(target, data):
        pm = QPixmap()
        if data and pm.loadFromData(data):
            target.setPixmap(
                pm.scaledToWidth(
                    700, Qt.TransformationMode.SmoothTransformation
                )
            )
            target.show()

    def trusted(self, addon):
        if self.listing.is_verified(addon.author):
            return True
        answer = QMessageBox.warning(
            self.installed.window(),
            i18n.tr("Auteur non vérifié"),
            i18n.tr(
                "{} n'est pas un auteur vérifié. Son add-on pourra lire tes "
                "fichiers et utiliser internet. Continuer ?"
            ).format(addon.author or "?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def get(self, addon):
        if not self.trusted(addon):
            return
        if addon.kind == "external":
            chosen, _ = QFileDialog.getSaveFileName(
                self.installed.window(),
                i18n.tr("Enregistrer l'add-on"),
                f"{addon.id}-{addon.version}.zip",
                "ZIP (*.zip)",
            )
            if not chosen:
                return
            dest = Path(chosen)
        else:
            fd, name = tempfile.mkstemp(prefix="ftl-addon-", suffix=".zip")
            os.close(fd)
            os.unlink(name)
            dest = Path(name)
        self.status.setText(i18n.tr("Téléchargement de {}…").format(addon.name))

        def job():
            self.catalogue.download(addon, dest)
            return dest

        self.run(job, lambda path, a=addon: self.downloaded(a, path))

    def downloaded(self, addon, path):
        verified = self.listing.is_verified(addon.author)
        if addon.kind == "external":
            self.app.addons.mark_external_download(addon.id, addon.version)
            QMessageBox.information(
                self.installed.window(),
                addon.name,
                i18n.tr("Enregistré ici :\n{}").format(path)
                + (f"\n\n{addon.instructions}" if addon.instructions else ""),
            )
            self.status.setText(i18n.tr("{} téléchargé.").format(addon.name))
            self.show_listing(self.listing)
            return
        try:
            if self.app.addons.peek(path)["id"] != addon.id:
                raise ValueError(
                    i18n.tr("Le ZIP ne correspond pas au catalogue")
                )
            if self.local(addon) is not None:
                self.app.addons.update(addon.id, path, approved=verified)
            else:
                self.app.addons.install(path, approved=verified, enable=True)
            self.status.setText(i18n.tr("{} est installé.").format(addon.name))
            self.after_change(addon.id)
        except Exception as exc:
            logger.exception("Add-on action failed")
            self.failed(str(exc))
        finally:
            Path(path).unlink(missing_ok=True)
        self.render_installed()
        self.show_listing(self.listing)

    def install_zip(self):
        chosen, _ = QFileDialog.getOpenFileName(
            self.installed.window(),
            i18n.tr("Installer un ZIP"),
            "",
            "ZIP (*.zip)",
        )
        if not chosen:
            return
        answer = QMessageBox.warning(
            self.installed.window(),
            i18n.tr("Add-on hors catalogue"),
            i18n.tr(
                "Ce ZIP ne vient pas du catalogue. Un add-on peut lire tes "
                "fichiers et utiliser internet : installe-le seulement si "
                "tu as confiance en son auteur. Continuer ?"
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            manifest = self.app.addons.peek(chosen)
            if self.app.addons.get(manifest["id"]) is not None:
                info = self.app.addons.update(manifest["id"], chosen)
            else:
                info = self.app.addons.install(chosen, enable=True)
            self.status.setText(i18n.tr("{} est installé.").format(info.name))
            self.after_change(info.id)
        except Exception as exc:
            logger.exception("Add-on action failed")
            QMessageBox.warning(
                self.installed.window(), i18n.tr("Installer un ZIP"), str(exc)
            )
        self.render_installed()
        self.show_listing(self.listing)

    def render_installed(self):
        self.clear(self.installed_lay)
        items = self.app.addons.list_addons()
        if not items:
            self.installed_lay.addWidget(
                label(i18n.tr("Rien d'installé pour l'instant."))
            )
            return
        for info in items:
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(14)
            box = QVBoxLayout()
            box.setSpacing(2)
            box.addWidget(
                label(f"{info.name}  ·  v{info.version}", "rowtitle", False)
            )
            sub = i18n.tr("par {}").format(
                f"@{info.author}" if info.author else "?"
            )
            if info.kind == "game":
                sub += "  ·  " + cat.INTEGRATIONS.get(info.integration, "")
            box.addWidget(label(sub))
            if info.error:
                box.addWidget(label(i18n.tr("Erreur : {}").format(info.error)))
            line.addLayout(box, 1)
            toggle = widgets.Toggle()
            toggle.setChecked(info.enabled)
            toggle.toggled.connect(lambda on, i=info.id: self.toggle(i, on))
            line.addWidget(toggle)
            remove = self.button(i18n.tr("Retirer"))
            remove.clicked.connect(lambda _=False, i=info.id: self.remove(i))
            line.addWidget(remove)
            self.installed_lay.addWidget(row)

    def toggle(self, addon_id, on):
        try:
            if on:
                self.app.addons.enable(addon_id)
            else:
                self.app.addons.disable(addon_id)
        except Exception as exc:
            logger.exception("Add-on action failed")
            QMessageBox.warning(
                self.installed.window(), i18n.tr("Add-ons"), str(exc)
            )
        self.after_change(addon_id)
        self.render_installed()

    def remove(self, addon_id):
        info = self.app.addons.get(addon_id)
        answer = QMessageBox.question(
            self.installed.window(),
            i18n.tr("Retirer"),
            i18n.tr("Retirer {} ?").format(info.name if info else addon_id),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.app.addons.uninstall(addon_id)
        except Exception as exc:
            logger.exception("Add-on action failed")
            QMessageBox.warning(
                self.installed.window(), i18n.tr("Retirer"), str(exc)
            )
        if info is not None and info.kind == "game":
            self.ask_restart()
        self.render_installed()
        self.show_listing(self.listing)

    def after_change(self, addon_id):
        info = self.app.addons.get(addon_id)
        if info is not None and info.kind == "game":
            self.ask_restart()

    def ask_restart(self):
        answer = QMessageBox.question(
            self.installed.window(),
            i18n.tr("Redémarrer l'appli"),
            i18n.tr(
                "Il faut redémarrer l'appli pour afficher ou retirer "
                "l'onglet du jeu. Redémarrer maintenant ?"
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.app.restart()
