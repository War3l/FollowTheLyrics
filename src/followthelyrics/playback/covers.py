from followthelyrics.playback import track

READS = (0.8, 1.6, 2.4, 3.5, 6.0, 10.0, 20.0, 40.0)
SETTLED = 3.5
BUDGET = 10.0


class CoverWatch:
    def __init__(self):
        self._started = 0.0
        self._step = len(READS)
        self._spent = 0.0
        self._album = ""
        self._shown: bytes | None = None
        self._previous: bytes | None = None
        self._previous_album = ""

    def restart(self, np: track.NowPlaying, now: float):
        if self._shown is not None:
            self._previous = self._shown
            self._previous_album = self._album
        self._started = now
        self._step = 0
        self._spent = 0.0
        self._album = np.album
        self._shown = None

    def due(self, now: float) -> bool:
        return (
            self._step < len(READS) and now - self._started >= READS[self._step]
        )

    def accept(
        self, data: bytes | None, began: float, ended: float
    ) -> bytes | None:
        elapsed = began - self._started
        while self._step < len(READS) and READS[self._step] <= elapsed:
            self._step += 1
        self._spent += ended - began
        if self._spent >= BUDGET:
            self._stop()
        if not data:
            return None
        settled = elapsed >= SETTLED
        doubtful = self._may_be_left_over(data)
        if doubtful and not settled:
            return None
        if settled and not doubtful:
            self._stop()
        if data == self._shown:
            return None
        self._shown = data
        return data

    def _may_be_left_over(self, data: bytes) -> bool:
        same_album = bool(self._album) and self._album == self._previous_album
        return data == self._previous and not same_album

    def _stop(self):
        self._step = len(READS)
