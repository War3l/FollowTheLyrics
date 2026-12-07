import importlib.util
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from pathlib import PurePosixPath
from types import ModuleType

from PyQt6.QtCore import QRect
from PyQt6.QtGui import QBrush
from PyQt6.QtWidgets import QWidget

from followthelyrics.addons.catalogue import INTEGRATIONS
from followthelyrics.addons.catalogue import LOGIN_RE

logger = logging.getLogger(__name__)
ID_PATTERN = re.compile(r"[a-z0-9][a-z0-9_-]{1,63}\Z")
MAX_ARCHIVE_BYTES = 80 * 1024 * 1024
MAX_EXPANDED_BYTES = 160 * 1024 * 1024
EVENTS = ("on_track", "on_lyrics")
TAB_TEXT_MAX = 160


def _localized_ok(value, limit):
    if isinstance(value, str):
        return 0 < len(value.strip()) <= limit
    return (
        isinstance(value, dict)
        and bool(value)
        and all(
            isinstance(k, str) and isinstance(v, str) and 0 < len(v) <= limit
            for k, v in value.items()
        )
    )


def localized(value, lang):
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return str(
            value.get(lang) or value.get("en") or next(iter(value.values()))
        )
    return ""


SETTING_KEY = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")
MAX_SETTINGS = 30


class AddonError(ValueError):
    pass


@dataclass
class AddonInfo:
    id: str
    name: str
    version: str
    description: str = ""
    kind: str = "ftl"
    integration: str = ""
    author: str = ""
    enabled: bool = False
    approved: bool = False
    error: str = ""
    tab: bool = False


class AddonAPI:
    api_version = 1

    def __init__(
        self, addon_id: str, data_dir: Path, app_version: str, manager=None
    ):
        self.addon_id = addon_id
        self.data_dir = data_dir
        self.app_version = app_version
        self._manager = manager

    @property
    def player(self):
        return getattr(self._manager, "player", None)

    def get_settings(self) -> dict:
        if self._manager is None:
            return {}
        return self._manager.get_settings(self.addon_id)

    def get_setting(self, key: str, default=None):
        return self.get_settings().get(key, default)

    def log(self, message: str) -> None:
        logger.info("Add-on %s: %s", self.addon_id, message)


class AddonManager:
    def __init__(self, data_dir: str | Path, app_version: str = ""):
        self.root = Path(data_dir) / "addons"
        self.root.mkdir(parents=True, exist_ok=True)
        self.store = Path(data_dir) / "addon-data"
        self.app_version = app_version
        self.state_path = self.root / "state.json"
        self.modules: dict[str, ModuleType] = {}
        self.errors: dict[str, str] = {}
        self.player: object | None = None
        self.state = self._read_state()
        for addon_id, state in list(self.state.items()):
            if state.get("enabled") and ID_PATTERN.fullmatch(addon_id):
                try:
                    if self._kind(addon_id) == "ftl":
                        self._load(addon_id)
                except Exception as exc:
                    self.errors[addon_id] = str(exc)
                    logger.exception("Could not start add-on %s", addon_id)

    def _read_state(self) -> dict:
        try:
            value = json.loads(self.state_path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_state(self) -> None:
        fd, temp = tempfile.mkstemp(
            prefix="state-", suffix=".json", dir=self.root
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(self.state, stream, indent=2)
            os.replace(temp, self.state_path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)

    @staticmethod
    def _manifest(data: object) -> dict:
        if not isinstance(data, dict):
            raise AddonError("Invalid add-on manifest")
        addon_id = data.get("id")
        if not isinstance(addon_id, str) or not ID_PATTERN.fullmatch(addon_id):
            raise AddonError("Invalid add-on ID")
        if data.get("api_version") != 1:
            raise AddonError("Unsupported add-on API version")
        if not isinstance(data.get("name"), str) or not data["name"].strip():
            raise AddonError("Missing add-on name")
        if not isinstance(data.get("version"), str) or not data["version"]:
            raise AddonError("Missing add-on version")
        kind = data.get("type", "ftl")
        if kind not in ("ftl", "game"):
            raise AddonError("Unknown add-on type")
        if kind == "game":
            if data.get("integration") not in INTEGRATIONS:
                raise AddonError("Unknown game integration")
        else:
            entry = data.get("entry")
            if not isinstance(entry, str) or not re.fullmatch(
                r"[a-zA-Z0-9_-]+\.py", entry
            ):
                raise AddonError("Invalid add-on entry file")
        tab = data.get("tab")
        if tab is not None and (
            not isinstance(tab, dict)
            or not _localized_ok(tab.get("title"), 32)
            or not _localized_ok(tab.get("hint", "-"), TAB_TEXT_MAX)
        ):
            raise AddonError("Invalid add-on tab")
        options = data.get("settings", [])
        if not isinstance(options, list) or len(options) > MAX_SETTINGS:
            raise AddonError("Invalid add-on settings")
        keys = set()
        for option in options:
            if not isinstance(option, dict):
                raise AddonError("Invalid add-on setting")
            key = option.get("key")
            kind = option.get("type")
            if (
                not isinstance(key, str)
                or not SETTING_KEY.fullmatch(key)
                or key in keys
                or kind not in ("text", "boolean", "color")
            ):
                raise AddonError("Invalid add-on setting")
            label = option.get("label")
            if label is not None and not _localized_ok(label, 80):
                raise AddonError("Invalid add-on setting label")
            if option.get("page") not in (
                None,
                "display",
                "style",
                "music",
                "games",
                "general",
            ):
                raise AddonError("Invalid add-on settings page")
            default = option.get("default", False if kind == "boolean" else "")
            expected = bool if kind == "boolean" else str
            if not isinstance(default, expected):
                raise AddonError("Invalid add-on setting default")
            if isinstance(default, str) and len(default) > 2048:
                raise AddonError("Add-on setting default is too long")
            if kind == "color" and (
                not isinstance(default, str)
                or not re.fullmatch(r"#[0-9a-fA-F]{6}", default)
            ):
                raise AddonError("Invalid add-on colour default")
            placement = option.get("placement")
            if placement is not None and (
                placement not in ("style.colors", "style.animation", "style.font")
                or (
                    placement == "style.colors" and kind != "color"
                )
            ):
                raise AddonError("Invalid add-on setting placement")
            if option.get("hidden", False) not in (True, False):
                raise AddonError("Invalid hidden add-on setting")
            keys.add(key)
        for option in options:
            active_key = option.get("active_setting")
            if active_key is None:
                continue
            if option.get("placement") != "style.colors" or not any(
                other["key"] == active_key and other["type"] == "boolean"
                for other in options
            ):
                raise AddonError("Invalid colour choice activation setting")
        if data.get("theme_layout", "default") not in ("default", "sidebar"):
            raise AddonError("Unsupported theme layout")
        theme_accent = data.get("theme_accent")
        if theme_accent is not None and (
            not isinstance(theme_accent, str)
            or not re.fullmatch(r"#[0-9a-fA-F]{6}", theme_accent)
        ):
            raise AddonError("Invalid theme accent")
        ui = data.get("theme_ui", {})
        allowed_labels = {
            "brand",
            "subtitle",
            "header",
            "footer",
            "home_label",
            "settings_label",
            "now_playing_label",
            "lyrics_label",
        }
        if not isinstance(ui, dict) or set(ui) - (
            allowed_labels | {"background", "aura"}
        ):
            raise AddonError("Invalid theme UI metadata")
        for key in allowed_labels:
            value = ui.get(key)
            if value is not None and (
                not isinstance(value, str) or len(value) > 160
            ):
                raise AddonError("Invalid theme UI label")
        background = ui.get("background")
        if background is not None and (
            not isinstance(background, str)
            or not re.fullmatch(r"#[0-9a-fA-F]{6}", background)
        ):
            raise AddonError("Invalid theme background")
        aura = ui.get("aura")
        if aura is not None and (
            not isinstance(aura, list)
            or len(aura) != 3
            or any(
                not isinstance(color, str)
                or not re.fullmatch(r"#[0-9a-fA-F]{6}", color)
                for color in aura
            )
        ):
            raise AddonError("Invalid theme aura")
        sections = data.get("theme_sections", {})
        allowed_sections = {
            "sidebar",
            "header",
            "labels",
            "track",
            "lyrics",
            "quick_settings",
            "typography",
            "controls",
            "accent",
            "background",
        }
        if (
            not isinstance(sections, dict)
            or set(sections) - allowed_sections
            or any(
                not isinstance(key, str)
                or key not in keys
                or next(
                    (item["type"] for item in options if item["key"] == key),
                    None,
                )
                != "boolean"
                for key in sections.values()
            )
        ):
            raise AddonError("Invalid theme section settings")
        parts = data.get("theme_qss_parts", {})
        if (
            not isinstance(parts, dict)
            or set(parts) - allowed_sections
            or any(
                not isinstance(filename, str)
                or not re.fullmatch(r"[a-zA-Z0-9_-]+\.qss", filename)
                for filename in parts.values()
            )
        ):
            raise AddonError("Invalid theme stylesheet sections")
        skin = data.get("theme_qss")
        if skin is not None and (
            not isinstance(skin, str)
            or not re.fullmatch(r"[a-zA-Z0-9_-]+\.qss", skin)
        ):
            raise AddonError("Invalid theme stylesheet filename")
        author = data.get("author", "")
        if not isinstance(author, str) or (
            author and not re.fullmatch(LOGIN_RE, author)
        ):
            raise AddonError("Invalid add-on author")
        return data

    def _installed_manifest(self, addon_id: str) -> dict:
        if not ID_PATTERN.fullmatch(addon_id):
            raise AddonError("Invalid add-on ID")
        path = self.root / addon_id / "manifest.json"
        try:
            return self._manifest(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            raise AddonError(f"Cannot read add-on {addon_id}: {exc}") from exc

    def setting_definitions(self, addon_id: str) -> list[dict]:
        return list(self._installed_manifest(addon_id).get("settings", []))

    def inline_color_choices(self) -> list[dict]:
        """Manifest-defined lyric colour choices for the native Style card."""
        choices = []
        for info in self.list_addons():
            if info.kind != "ftl" or not info.enabled:
                continue
            try:
                definitions = self.setting_definitions(info.id)
                values = self.get_settings(info.id)
                for item in definitions:
                    if (
                        item.get("placement") == "style.colors"
                        and item.get("active_setting")
                    ):
                        choices.append(
                            {
                                "addon_id": info.id,
                                "setting": item["key"],
                                "active_setting": item["active_setting"],
                                "label": item.get("label") or info.name,
                                "value": values[item["key"]],
                                "active": values[item["active_setting"]],
                            }
                        )
            except AddonError:
                logger.exception("Could not read add-on color choice")
        return choices

    def get_settings(self, addon_id: str) -> dict:
        definitions = self.setting_definitions(addon_id)
        saved = self.state.get(addon_id, {}).get("settings", {})
        if not isinstance(saved, dict):
            saved = {}
        values = {}
        for item in definitions:
            kind = item["type"]
            default = item.get("default", False if kind == "boolean" else "")
            value = saved.get(item["key"], default)
            expected = bool if kind == "boolean" else str
            values[item["key"]] = (
                value if isinstance(value, expected) else default
            )
        return values

    def set_settings(self, addon_id: str, changes: dict) -> None:
        if not isinstance(changes, dict):
            raise AddonError("Invalid add-on settings")
        definitions = {
            item["key"]: item for item in self.setting_definitions(addon_id)
        }
        for key, value in changes.items():
            item = definitions.get(key)
            if item is None:
                raise AddonError(f"Unknown add-on setting: {key}")
            expected = bool if item["type"] == "boolean" else str
            if not isinstance(value, expected):
                raise AddonError(f"Invalid value for {key}")
            if isinstance(value, str) and len(value) > 2048:
                raise AddonError(f"Setting too long: {key}")
            if item["type"] == "color" and (
                not isinstance(value, str)
                or not re.fullmatch(r"#[0-9a-fA-F]{6}", value)
            ):
                raise AddonError(f"Invalid colour: {key}")
        values = self.get_settings(addon_id)
        values.update(changes)
        state = self.state.setdefault(addon_id, {})
        state["settings"] = values
        self._write_state()
        module = self.modules.get(addon_id)
        callback = (
            getattr(module, "on_settings_changed", None) if module else None
        )
        if callable(callback):
            try:
                callback(dict(values))
            except Exception as exc:
                self.errors[addon_id] = str(exc)
                logger.exception("Add-on %s failed updating settings", addon_id)

    def _kind(self, addon_id: str) -> str:
        return self._installed_manifest(addon_id).get("type", "ftl")

    def _enabled(self, addon_id: str, kind: str) -> bool:
        if kind == "game":
            return bool(self.state.get(addon_id, {}).get("enabled"))
        return addon_id in self.modules

    def list_addons(self) -> list[AddonInfo]:
        items = []
        for path in sorted(self.root.iterdir()):
            if not path.is_dir() or not ID_PATTERN.fullmatch(path.name):
                continue
            try:
                manifest = self._installed_manifest(path.name)
            except AddonError:
                continue
            state = self.state.get(path.name, {})
            kind = manifest.get("type", "ftl")
            items.append(
                AddonInfo(
                    id=path.name,
                    name=manifest["name"],
                    version=manifest["version"],
                    description=str(manifest.get("description", "")),
                    kind=kind,
                    integration=str(manifest.get("integration", "")),
                    author=str(manifest.get("author", "")),
                    enabled=self._enabled(path.name, kind),
                    approved=bool(state.get("approved")),
                    error=self.errors.get(path.name, ""),
                    tab=isinstance(manifest.get("tab"), dict),
                )
            )
        return items

    def get(self, addon_id: str) -> AddonInfo | None:
        return next((a for a in self.list_addons() if a.id == addon_id), None)

    def integration_dir(self, integration: str) -> Path | None:
        for info in self.list_addons():
            if (
                info.kind == "game"
                and info.integration == integration
                and info.enabled
            ):
                folder = self.root / info.id / "game"
                if folder.is_dir():
                    return folder
        return None

    def _prepare_archive(self, archive: str | Path) -> tuple[dict, Path]:
        archive = Path(archive)
        if archive.stat().st_size > MAX_ARCHIVE_BYTES:
            raise AddonError("Add-on ZIP exceeds size limit")
        with zipfile.ZipFile(archive) as source:
            members = source.infolist()
            names = source.namelist()
            if (
                len(members) > 512
                or sum(i.file_size for i in members) > MAX_EXPANDED_BYTES
            ):
                raise AddonError("Add-on ZIP exceeds extraction limits")
            if "manifest.json" not in names:
                raise AddonError("ZIP must contain manifest.json at its root")
            manifest = self._manifest(json.loads(source.read("manifest.json")))
            if manifest.get("type", "ftl") == "game":
                if not any(n.startswith("game/") for n in names):
                    raise AddonError("Game add-on has no game folder")
            elif manifest["entry"] not in names:
                raise AddonError("Entry file is missing from the ZIP")
            for member in members:
                name = member.filename
                path = PurePosixPath(name)
                if (
                    path.is_absolute()
                    or ".." in path.parts
                    or "\\" in name
                    or ":" in name
                    or (member.external_attr >> 16) & 0o170000 == 0o120000
                ):
                    raise AddonError("ZIP contains an unsafe file path")
            temporary = Path(tempfile.mkdtemp(prefix="addon-", dir=self.root))
            try:
                source.extractall(temporary)
            except Exception:
                shutil.rmtree(temporary)
                raise
        return manifest, temporary

    def peek(self, archive: str | Path) -> dict:
        with zipfile.ZipFile(archive) as source:
            return self._manifest(json.loads(source.read("manifest.json")))

    def install(
        self, archive: str | Path, approved: bool = False, enable: bool = False
    ) -> AddonInfo:
        manifest, temporary = self._prepare_archive(archive)
        addon_id = manifest["id"]
        target = self.root / addon_id
        try:
            if target.exists():
                raise AddonError(f"Add-on {addon_id} is already installed")
            temporary.rename(target)
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
        self.state[addon_id] = {"enabled": False, "approved": bool(approved)}
        self._write_state()
        if enable:
            try:
                self.enable(addon_id)
            except Exception as exc:
                self.errors[addon_id] = str(exc)
                logger.exception("Could not start add-on %s", addon_id)
        info = self.get(addon_id)
        assert info is not None
        return info

    def update(
        self, addon_id: str, archive: str | Path, approved: bool = False
    ) -> AddonInfo:
        self._installed_manifest(addon_id)
        manifest, staged = self._prepare_archive(archive)
        if manifest["id"] != addon_id:
            shutil.rmtree(staged)
            raise AddonError("Updated add-on ID does not match installation")
        original_state = dict(self.state.get(addon_id, {}))
        was_loaded = addon_id in self.modules
        target = self.root / addon_id
        backup = Path(tempfile.mkdtemp(prefix="addon-backup-", dir=self.root))
        backup.rmdir()
        moved_old = False
        try:
            if was_loaded:
                self._unload(addon_id)
            target.rename(backup)
            moved_old = True
            staged.rename(target)
            if was_loaded:
                self._load(addon_id)
            self.state[addon_id] = {
                **original_state,
                "approved": approved or bool(original_state.get("approved")),
            }
            self.errors.pop(addon_id, None)
            self._write_state()
        except Exception as exc:
            if moved_old:
                if target.exists():
                    shutil.rmtree(target)
                backup.rename(target)
            self.modules.pop(addon_id, None)
            if was_loaded:
                try:
                    self._load(addon_id)
                except Exception:
                    logger.exception(
                        "Could not restart original add-on %s", addon_id
                    )
            self.state[addon_id] = original_state
            self._write_state()
            raise AddonError(
                f"Update failed; previous add-on restored: {exc}"
            ) from exc
        finally:
            if staged.exists():
                shutil.rmtree(staged)
            if backup.exists():
                shutil.rmtree(backup)
        info = self.get(addon_id)
        assert info is not None
        return info

    def _load(self, addon_id: str) -> None:
        manifest = self._installed_manifest(addon_id)
        entry = self.root / addon_id / manifest["entry"]
        name = f"ftl_addon_{addon_id.replace('-', '_')}"
        spec = importlib.util.spec_from_file_location(name, entry)
        if spec is None or spec.loader is None:
            raise AddonError("Could not load add-on entry point")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
            callback = getattr(module, "on_enable", None)
            if callable(callback):
                folder = self.store / addon_id
                folder.mkdir(parents=True, exist_ok=True)
                callback(AddonAPI(addon_id, folder, self.app_version, self))
        except Exception:
            sys.modules.pop(spec.name, None)
            raise
        self.modules[addon_id] = module

    def _unload(self, addon_id: str) -> None:
        module = self.modules.pop(addon_id, None)
        if module is None:
            return
        callback = getattr(module, "on_disable", None)
        if callable(callback):
            try:
                callback()
            except Exception:
                logger.exception("Add-on %s failed during shutdown", addon_id)
        sys.modules.pop(module.__name__, None)

    def enable(self, addon_id: str) -> None:
        if self._kind(addon_id) == "ftl" and addon_id not in self.modules:
            self._load(addon_id)
        self.errors.pop(addon_id, None)
        self.state.setdefault(addon_id, {})["enabled"] = True
        self._write_state()

    def disable(self, addon_id: str) -> None:
        self._unload(addon_id)
        self.errors.pop(addon_id, None)
        self.state.setdefault(addon_id, {})["enabled"] = False
        self._write_state()

    def uninstall(self, addon_id: str) -> None:
        self._installed_manifest(addon_id)
        self.disable(addon_id)
        shutil.rmtree(self.root / addon_id)
        self.state.pop(addon_id, None)
        self._write_state()

    def external_version(self, addon_id: str) -> str | None:
        if not ID_PATTERN.fullmatch(addon_id):
            raise AddonError("Invalid add-on ID")
        value = self.state.get(f"external:{addon_id}", {}).get("downloaded")
        return value if isinstance(value, str) else None

    def mark_external_download(self, addon_id: str, version: str) -> None:
        if not ID_PATTERN.fullmatch(addon_id):
            raise AddonError("Invalid add-on ID")
        self.state[f"external:{addon_id}"] = {"downloaded": version}
        self._write_state()

    def screen_choices(self, choices: dict, screens: list) -> dict:
        for addon_id, module in list(self.modules.items()):
            callback = getattr(module, "on_screen_choices", None)
            if callable(callback):
                try:
                    callback(choices, screens)
                except Exception as exc:
                    self.errors[addon_id] = str(exc)
                    logger.exception(
                        "Add-on %s failed loading screen choices", addon_id
                    )
        return choices

    def screen_picker_widget(self, screens: list, selected: str, on_select):
        for addon_id, module in list(self.modules.items()):
            factory = getattr(module, "screen_picker_widget", None)
            if not callable(factory):
                continue
            try:
                control = factory(screens, selected, on_select)
                if control is None:
                    continue
                if not isinstance(control, QWidget):
                    raise ValueError("Screen picker must be a QWidget")
                return control
            except Exception as exc:
                self.errors[addon_id] = str(exc)
                logger.exception(
                    "Add-on %s failed creating screen picker", addon_id
                )
        return None

    def screen_layout(self, screens: list, selection: str):
        for addon_id, module in list(self.modules.items()):
            callback = getattr(module, "on_screen_layout", None)
            if not callable(callback):
                continue
            try:
                result = callback(screens, selection)
                if result is None:
                    continue
                bounds, areas = result
                if (
                    not isinstance(bounds, QRect)
                    or bounds.isEmpty()
                    or not isinstance(areas, list)
                    or len(areas) != len(screens)
                ):
                    raise ValueError("Invalid screen layout")
                return bounds, areas
            except Exception as exc:
                self.errors[addon_id] = str(exc)
                logger.exception(
                    "Add-on %s failed setting screen layout", addon_id
                )
        return None

    def theme_feature(self, feature: str) -> bool:
        for addon_id in list(self.modules):
            try:
                manifest = self._installed_manifest(addon_id)
                if not (
                    manifest.get("theme_qss")
                    or manifest.get("theme_qss_parts")
                    or manifest.get("theme_layout") == "sidebar"
                ):
                    continue
                setting = manifest.get("theme_sections", {}).get(feature)
                if setting:
                    return bool(self.get_settings(addon_id).get(setting, True))
                return True
            except AddonError:
                logger.exception("Could not read theme feature %s", feature)
        return False

    def theme_ui(self) -> dict:
        for addon_id in list(self.modules):
            try:
                manifest = self._installed_manifest(addon_id)
                if manifest.get("theme_layout") == "sidebar" or manifest.get(
                    "theme_qss_parts"
                ):
                    return dict(manifest.get("theme_ui", {}))
            except AddonError:
                logger.exception("Could not read UI metadata for %s", addon_id)
        return {}

    def theme_layout(self) -> str:
        for addon_id in list(self.modules):
            try:
                layout = self._installed_manifest(addon_id).get("theme_layout")
                if layout == "sidebar":
                    setting = (
                        self._installed_manifest(addon_id)
                        .get("theme_sections", {})
                        .get("sidebar")
                    )
                    if setting and not self.get_settings(addon_id).get(
                        setting, True
                    ):
                        continue
                    return "sidebar"
            except AddonError:
                logger.exception("Could not read layout for %s", addon_id)
        return "default"

    def theme_accent(self) -> str | None:
        for addon_id in list(self.modules):
            try:
                manifest = self._installed_manifest(addon_id)
                setting = manifest.get("theme_sections", {}).get("accent")
                if setting and not self.get_settings(addon_id).get(
                    setting, True
                ):
                    continue
                accent = manifest.get("theme_accent")
                if isinstance(accent, str):
                    return accent
            except AddonError:
                logger.exception("Could not read accent for %s", addon_id)
        return None

    def theme_stylesheet(self) -> str:
        for addon_id in list(self.modules):
            try:
                manifest = self._installed_manifest(addon_id)
                parts = manifest.get("theme_qss_parts")
                if isinstance(parts, dict) and parts:
                    settings = self.get_settings(addon_id)
                    sections = manifest.get("theme_sections", {})
                    filenames = [
                        filename
                        for feature, filename in parts.items()
                        if settings.get(sections.get(feature), True)
                    ]
                else:
                    filename = manifest.get("theme_qss")
                    filenames = [filename] if filename else []
                styles = []
                for filename in filenames:
                    path = self.root / addon_id / filename
                    if path.is_symlink() or not path.is_file():
                        continue
                    if path.stat().st_size > 64 * 1024:
                        raise AddonError("Theme stylesheet exceeds 64 KiB")
                    styles.append(path.read_text(encoding="utf-8"))
                if styles:
                    return "\n".join(styles)
            except (OSError, UnicodeError, AddonError):
                logger.exception(
                    "Could not load theme stylesheet for %s", addon_id
                )
        return ""

    def theme_icon_path(self) -> Path | None:
        for addon_id in list(self.modules):
            try:
                manifest = self._installed_manifest(addon_id)
                icon = manifest.get("theme_icon")
                if not isinstance(icon, str):
                    continue
                if not re.fullmatch(r"[a-zA-Z0-9_-]+\.png", icon):
                    continue
                path = self.root / addon_id / icon
                if path.is_file() and not path.is_symlink():
                    return path
            except (OSError, AddonError):
                continue
        return None

    def theme_startup_animation(self) -> bool:
        for addon_id in list(self.modules):
            try:
                manifest = self._installed_manifest(addon_id)
                if manifest.get("theme_icon"):
                    return bool(
                        self.get_settings(addon_id).get(
                            "startup_animation", True
                        )
                    )
            except AddonError:
                logger.exception("Could not read theme of %s", addon_id)
        return False

    def prepare_lyrics(self, lines) -> None:
        for addon_id, module in list(self.modules.items()):
            callback = getattr(module, "on_prepare_lyrics", None)
            if callable(callback):
                try:
                    callback(lines)
                except Exception as exc:
                    self.errors[addon_id] = str(exc)
                    logger.exception(
                        "Add-on %s failed preparing lyrics", addon_id
                    )

    def _stop_failed_render(self, addon_id: str, exc: Exception) -> None:
        try:
            self.disable(addon_id)
        except Exception:
            logger.exception("Could not disable failed add-on %s", addon_id)
        self.errors[addon_id] = str(exc)

    def text_style(self, brush, glow):
        for addon_id, module in list(self.modules.items()):
            callback = getattr(module, "on_text_style", None)
            if not callable(callback):
                continue
            try:
                result = callback(brush, glow)
                if result is None:
                    continue
                new_brush, new_glow = result
                if (
                    not isinstance(new_brush, QBrush)
                    or not isinstance(new_glow, (int, float))
                    or not 0 <= new_glow <= 20
                ):
                    raise ValueError("Invalid text style")
                brush, glow = new_brush, float(new_glow)
            except Exception as exc:
                logger.exception("Add-on %s failed styling text", addon_id)
                self._stop_failed_render(addon_id, exc)
        return brush, glow

    def render_text_effects(self, painter, path) -> None:
        for addon_id, module in list(self.modules.items()):
            callback = getattr(module, "on_text_effects", None)
            if callable(callback):
                painter.save()
                try:
                    callback(painter, path)
                except Exception as exc:
                    logger.exception(
                        "Add-on %s failed rendering text", addon_id
                    )
                    self._stop_failed_render(addon_id, exc)
                finally:
                    painter.restore()

    def hud_active(self, context: dict) -> bool:
        active = False
        for addon_id, module in list(self.modules.items()):
            callback = getattr(module, "on_hud_active", None)
            if callable(callback):
                try:
                    active = bool(callback(context)) or active
                except Exception as exc:
                    logger.exception("Add-on %s failed checking HUD", addon_id)
                    self._stop_failed_render(addon_id, exc)
        return active

    def render_hud(self, painter, context: dict) -> None:
        for addon_id, module in list(self.modules.items()):
            callback = getattr(module, "on_render_hud", None)
            if callable(callback):
                painter.save()
                try:
                    callback(painter, context)
                except Exception as exc:
                    logger.exception("Add-on %s failed rendering HUD", addon_id)
                    self._stop_failed_render(addon_id, exc)
                finally:
                    painter.restore()

    def emit(self, callback_name: str, *args) -> None:
        if callback_name not in EVENTS:
            raise AddonError("Unsupported add-on event")
        for addon_id, module in list(self.modules.items()):
            callback = getattr(module, callback_name, None)
            if callable(callback):
                try:
                    callback(*args)
                except Exception as exc:
                    self.errors[addon_id] = str(exc)
                    logger.exception(
                        "Add-on %s failed in %s", addon_id, callback_name
                    )

    def home_widgets(self, ui) -> list:
        out = []
        for addon_id, module in list(self.modules.items()):
            callback = getattr(module, "home_widget", None)
            if not callable(callback):
                continue
            try:
                widget = callback(ui)
            except Exception as exc:
                self.errors[addon_id] = str(exc)
                logger.exception("Add-on %s failed in home_widget", addon_id)
                continue
            if widget is not None:
                out.append((addon_id, widget))
        return out

    def tabs(self, lang: str) -> list[tuple[str, str, str]]:
        out = []
        for addon_id, module in list(self.modules.items()):
            if not callable(getattr(module, "tab_widgets", None)):
                continue
            try:
                tab = self._installed_manifest(addon_id).get("tab")
            except AddonError:
                continue
            if isinstance(tab, dict):
                out.append(
                    (
                        addon_id,
                        localized(tab.get("title"), lang),
                        localized(tab.get("hint", ""), lang),
                    )
                )
        return out

    def tab_widgets(self, addon_id: str, ui) -> list:
        module = self.modules.get(addon_id)
        callback = getattr(module, "tab_widgets", None) if module else None
        if not callable(callback):
            return []
        try:
            return [w for w in callback(ui) or [] if w is not None]
        except Exception as exc:
            self.errors[addon_id] = str(exc)
            logger.exception("Add-on %s failed in tab_widgets", addon_id)
            return []

    def shutdown(self) -> None:
        for addon_id in list(self.modules):
            self._unload(addon_id)
