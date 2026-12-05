import logging

from PyQt6.QtDBus import QDBusArgument
from PyQt6.QtDBus import QDBusConnection
from PyQt6.QtDBus import QDBusMessage
from PyQt6.QtDBus import QDBusVariant

from followthelyrics.desktop.linux import mpris

logger = logging.getLogger(__name__)

LONG_LONG = 4


class MprisControl:
    def __init__(self):
        self._bus = QDBusConnection.sessionBus()

    def _service(self, app_id):
        names = self._names()
        if app_id and mpris.SERVICE_PREFIX + app_id in names:
            return mpris.SERVICE_PREFIX + app_id
        for name in names:
            props = self._props(name)
            if props and props.get("PlaybackStatus") == "Playing":
                return name
        return names[0] if names else None

    def _names(self):
        interface = self._bus.interface()
        if interface is None:
            return []
        reply = interface.registeredServiceNames()
        if not reply.isValid():
            return []
        return [n for n in reply.value() if n.startswith(mpris.SERVICE_PREFIX)]

    def _call(self, service, interface, name, args=()):
        message = QDBusMessage.createMethodCall(
            service, mpris.OBJECT_PATH, interface, name
        )
        message.setArguments(list(args))
        reply = self._bus.call(message, timeout=mpris.CALL_TIMEOUT_MS)
        return reply.type() == QDBusMessage.MessageType.ReplyMessage, reply

    def _props(self, service):
        ok, reply = self._call(
            service, mpris.PROPERTIES, "GetAll", [mpris.PLAYER]
        )
        args = reply.arguments() if ok else []
        return args[0] if args and isinstance(args[0], dict) else None

    def capabilities(self, app_id):
        service = self._service(app_id)
        props = self._props(service) if service else None
        if not props:
            return {}
        return {
            "app": service[len(mpris.SERVICE_PREFIX) :],
            "playing": props.get("PlaybackStatus") == "Playing",
            "play_pause": bool(
                props.get("CanPause", True) or props.get("CanPlay", True)
            ),
            "next": bool(props.get("CanGoNext", False)),
            "previous": bool(props.get("CanGoPrevious", False)),
            "seek": bool(props.get("CanSeek", False)),
        }

    def _player(self, app_id, name, args=()):
        service = self._service(app_id)
        return (
            bool(service) and self._call(service, mpris.PLAYER, name, args)[0]
        )

    def play_pause(self, app_id):
        return self._player(app_id, "PlayPause")

    def next(self, app_id):
        return self._player(app_id, "Next")

    def previous(self, app_id):
        return self._player(app_id, "Previous")

    def seek(self, app_id, delta):
        offset = QDBusArgument()
        offset.add(int(delta * mpris.MICROSECONDS), LONG_LONG)
        return self._player(app_id, "Seek", [offset])

    def get_volume(self, app_id):
        service = self._service(app_id)
        props = self._props(service) if service else None
        value = props.get("Volume") if props else None
        if isinstance(value, (int, float)):
            return round(max(0.0, min(1.0, float(value))), 3)
        return None

    def set_volume(self, app_id, value):
        service = self._service(app_id)
        if not service:
            return None
        value = max(0.0, min(1.0, float(value)))
        ok, _ = self._call(
            service,
            mpris.PROPERTIES,
            "Set",
            [mpris.PLAYER, "Volume", QDBusVariant(value)],
        )
        return value if ok else None

    def close(self):
        pass
