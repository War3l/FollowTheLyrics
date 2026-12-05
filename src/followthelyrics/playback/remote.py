import logging
import queue
import threading
import time

logger = logging.getLogger(__name__)

ACTIONS = ("play_pause", "next", "previous", "seek", "set_volume")


class PlayerControl:
    REFRESH = 0.8
    WATCH = 3.0

    def __init__(self, backend, clock=time.monotonic):
        self.backend = backend
        self.clock = clock
        self.app_id = ""
        self.jobs: queue.Queue = queue.Queue()
        self.lock = threading.Lock()
        self.current: dict = {}
        self.asked = -self.WATCH
        self.stopped = False
        self.thread: threading.Thread | None = None

    @property
    def available(self):
        return self.backend is not None

    def state(self):
        self.asked = self.clock()
        self._start()
        with self.lock:
            return dict(self.current)

    def play_pause(self):
        self._put("play_pause")

    def next(self):
        self._put("next")

    def previous(self):
        self._put("previous")

    def seek(self, seconds):
        self._put("seek", float(seconds))

    def set_volume(self, value):
        value = max(0.0, min(1.0, float(value)))
        with self.lock:
            if self.current.get("volume") is not None:
                self.current["volume"] = value
        self._put("set_volume", value)

    def stop(self):
        self.stopped = True
        self.jobs.put(None)

    def _put(self, action, *args):
        if self.backend is None:
            return
        self._start()
        self.jobs.put((action, args))

    def _start(self):
        if self.backend is None or self.thread is not None:
            return
        self.thread = threading.Thread(
            target=self._run, name="player-control", daemon=True
        )
        self.thread.start()

    def _next_job(self):
        try:
            job = self.jobs.get(timeout=self.REFRESH)
        except queue.Empty:
            return None
        if job is not None and job[0] == "set_volume":
            while True:
                try:
                    later = self.jobs.get_nowait()
                except queue.Empty:
                    break
                if later is None or later[0] != "set_volume":
                    self.jobs.put(later)
                    break
                job = later
        return job

    def _run(self):
        try:
            remote = self.backend.open()
        except Exception:
            logger.warning("player control unavailable", exc_info=True)
            return
        try:
            while not self.stopped:
                job = self._next_job()
                if self.stopped:
                    break
                if job is not None:
                    self._do(remote, *job)
                if job is not None or self.clock() - self.asked < self.WATCH:
                    self._refresh(remote)
        finally:
            try:
                remote.close()
            except Exception:
                logger.debug("player control close failed", exc_info=True)

    def _target(self):
        with self.lock:
            return self.current.get("app") or self.app_id

    def _do(self, remote, action, args):
        if action not in ACTIONS:
            return
        app = self.app_id if action != "set_volume" else self._target()
        try:
            getattr(remote, action)(app, *args)
        except Exception:
            logger.debug("player %s failed", action, exc_info=True)

    def _refresh(self, remote):
        try:
            caps = remote.capabilities(self.app_id)
        except Exception:
            logger.debug("player capabilities failed", exc_info=True)
            caps = {}
        vol = None
        if caps:
            try:
                vol = remote.get_volume(caps.get("app") or self.app_id)
            except Exception:
                logger.debug("player volume failed", exc_info=True)
        state = dict(caps)
        state["volume"] = vol
        with self.lock:
            self.current = state if caps else {}
