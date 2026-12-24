from followthelyrics.playback import track

READS = (0.8, 1.6, 2.4, 3.5, 6.0, 10.0, 20.0, 40.0)
SETTLED = 3.5
SLOW = 0.3
SLOW_READS = 2


class CoverWatch:
    def __init__(self):
        self._started = 0.0
        self._step = len(READS)
        self._slow_reads = 0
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
        self._slow_reads = 0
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
        self._skip_reads_until(elapsed)
        if ended - began > SLOW:
            self._spare_the_loop()
        if not data or self._belongs_to_another_album(data):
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

    def _skip_reads_until(self, elapsed: float):
        while self._step < len(READS) and READS[self._step] <= elapsed:
            self._step += 1

    def _spare_the_loop(self):
        self._slow_reads += 1
        if self._slow_reads >= SLOW_READS:
            self._stop()
        while self._step < len(READS) and READS[self._step] < SETTLED:
            self._step += 1

    def _belongs_to_another_album(self, data: bytes) -> bool:
        return (
            data == self._previous
            and self._both_albums_known()
            and self._album != self._previous_album
        )

    def _may_be_left_over(self, data: bytes) -> bool:
        return data == self._previous and not self._both_albums_known()

    def _both_albums_known(self) -> bool:
        return bool(self._album and self._previous_album)

    def _stop(self):
        self._step = len(READS)
