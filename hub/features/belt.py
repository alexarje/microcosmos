from __future__ import annotations
from collections import deque
import numpy as np
from ..types import Event
from ..calibration import Calibration
from .dsp import SosFilter, bandpass_sos, RunningBaseline, clamp01

class BeltFeatures:
    """Breath from a chest belt: the strain band-passed to breathing rates, an inhale event on each
    upward zero crossing, and the phase within the breath. invert=True if the belt reads lower on
    the inhale."""
    def __init__(self, fs: float = 10, feature_rate: float = 50, calibration: Calibration | None = None, invert: bool = False):
        self.fs = fs
        self.sign = -1.0 if invert else 1.0
        self.bp = SosFilter(bandpass_sos(fs, 0.08, 0.8), 1)
        self.level = RunningBaseline(feature_rate, 30.0)
        self.periods = deque([4.0], maxlen=5)
        self.x = 0.0
        self.prev = 0.0
        self.last_in = None
        self._events: list[Event] = []
        self.rest_values = {"/belt/breath": 0.5}

    def push(self, data, t: float) -> None:
        x = self.sign * np.asarray(data, dtype=float).reshape(-1, 1)
        if len(x) == 0:
            return
        y = self.bp.process(x)[:, 0]
        n = len(y)
        for i, v in enumerate(y):
            ts = t - (n - 1 - i) / self.fs
            # an inhale starts where the filtered strain crosses zero going up, at most one per 1.5 s
            if self.prev <= 0 < v and (self.last_in is None or ts - self.last_in > 1.5):
                if self.last_in is not None and ts - self.last_in < 15:
                    self.periods.append(ts - self.last_in)
                self.last_in = ts
                self._events.append(Event("/belt/breath/in", ts, [self.period]))
            self.prev = v
        self.x = float(y[-1])

    @property
    def period(self) -> float:
        """Median of the last five breaths, so one missed or doubled crossing does not move it."""
        return float(np.median(self.periods))

    def frame(self, t: float) -> dict:
        per = max(1.0, self.period)
        phase = ((t - self.last_in) / per) % 1.0 if self.last_in is not None else 0.0
        return {"/belt/breath": self.level.update(self.x), "/belt/breath/phase": clamp01(phase),
                "/belt/breath/rate": clamp01(60.0 / per / 30.0)}

    def events(self) -> list[Event]:
        ev, self._events = self._events, []
        return ev
