import asyncio
import logging
import sys
import time

from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as SessionManager,
)
from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
)

from followthelyrics.desktop.windows import volume

assert sys.platform == "win32"

logger = logging.getLogger(__name__)

TICKS = 10_000_000


def _app_id(session):
    try:
        return session.source_app_user_model_id or ""
    except Exception:
        logger.debug("_app_id failed", exc_info=True)
        return ""


class SmtcControl:
    def __init__(self):
        volume.init_com()
        self._loop = asyncio.new_event_loop()
        self._manager = self._loop.run_until_complete(
            SessionManager.request_async()
        )

    def _session(self, app_id):
        if app_id:
            for session in self._manager.get_sessions():
                if _app_id(session) == app_id:
                    return session
        try:
            return self._manager.get_current_session()
        except Exception:
            logger.debug("no current media session", exc_info=True)
            return None

    def _run(self, operation):
        return bool(self._loop.run_until_complete(operation))

    def capabilities(self, app_id):
        session = self._session(app_id)
        if session is None:
            return {}
        info = session.get_playback_info()
        if info is None:
            return {}
        c = info.controls
        return {
            "app": _app_id(session),
            "playing": info.playback_status == PlaybackStatus.PLAYING,
            "play_pause": bool(
                c.is_play_pause_toggle_enabled
                or c.is_play_enabled
                or c.is_pause_enabled
            ),
            "next": bool(c.is_next_enabled),
            "previous": bool(c.is_previous_enabled),
            "seek": bool(c.is_playback_position_enabled),
        }

    def play_pause(self, app_id):
        session = self._session(app_id)
        return session is not None and self._run(
            session.try_toggle_play_pause_async()
        )

    def next(self, app_id):
        session = self._session(app_id)
        return session is not None and self._run(session.try_skip_next_async())

    def previous(self, app_id):
        session = self._session(app_id)
        return session is not None and self._run(
            session.try_skip_previous_async()
        )

    def seek(self, app_id, delta):
        session = self._session(app_id)
        if session is None:
            return False
        timeline = session.get_timeline_properties()
        info = session.get_playback_info()
        if timeline is None:
            return False
        pos = timeline.position.total_seconds()
        if info is not None and info.playback_status == PlaybackStatus.PLAYING:
            try:
                elapsed = time.time() - timeline.last_updated_time.timestamp()
                if 0 < elapsed < 3600:
                    pos += elapsed
            except Exception:
                logger.debug("timeline clock failed", exc_info=True)
        start = timeline.start_time.total_seconds()
        end = timeline.end_time.total_seconds()
        target = max(start, pos + float(delta))
        if end > start:
            target = min(target, end - 0.5)
        return self._run(
            session.try_change_playback_position_async(int(target * TICKS))
        )

    def get_volume(self, app_id):
        return volume.get_volume(app_id)

    def set_volume(self, app_id, value):
        return volume.set_volume(app_id, value)

    def close(self):
        self._loop.close()
