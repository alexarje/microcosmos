from __future__ import annotations
import threading, time
from pathlib import Path
from ..log import SessionReader
from ..types import Sample
from .base import Sensor

class ReplaySensor(Sensor):
    def __init__(self, session_dir, speed: float = 1.0, loop: bool = False, streams=None):
        super().__init__("replay")
        self.reader = SessionReader(Path(session_dir))
        self.speed, self.loop, self.streams = speed, loop, streams
        self._thread = None

    def start(self, on_sample):
        super().start(on_sample)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        super().stop()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _run(self):
        while self.running:
            wall0 = time.monotonic()
            # Recorded times are the hub's monotonic clock, not seconds from the start of the
            # session: play them relative to the first sample, or a real session never starts.
            t_first = None
            for s in self.reader.iter_samples():
                if not self.running:
                    return
                if self.streams and (s.sensor, s.stream) not in self.streams:
                    continue
                if t_first is None:
                    t_first = s.t
                due = wall0 + (s.t - t_first) / self.speed
                # Sleep in short increments so a long delay (e.g. at low
                # speed) doesn't block past stop() being called.
                while self.running:
                    remaining = due - time.monotonic()
                    if remaining <= 0:
                        break
                    time.sleep(min(remaining, 0.1))
                if not self.running:
                    return
                self._emit(Sample(s.sensor, s.stream, time.monotonic(), s.data, s.rate))
            if not self.loop:
                break
        self.running = False
