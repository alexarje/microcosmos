from __future__ import annotations
from collections import deque
import numpy as np
from ..types import Event
from ..calibration import Calibration
from .dsp import OnePole, Ladder, clamp01

class MicFeatures:
    def __init__(self, fs: float = 48000, feature_rate: float = 50, calibration: Calibration | None = None):
        self.fs = fs
        self.cal = calibration or Calibration.empty()
        self.level = 0.0
        self.ladder = Ladder(feature_rate)
        self.breath_lp = OnePole(feature_rate, 0.5)
        self.breath_mean = OnePole(feature_rate, 10.0)
        self.periods = deque([4.0], maxlen=5)
        self.above = False
        self.last_in = None
        self.onset_t = -1.0
        self._events: list[Event] = []

    def push(self, data, t: float) -> None:
        x = np.asarray(data, dtype=float).reshape(-1)
        if len(x) == 0:
            return
        rms = float(np.sqrt(np.mean(x * x)) + 1e-9)
        db = 20 * np.log10(rms)
        self.level = clamp01((db + 60.0) / 60.0)

    @property
    def period(self) -> float:
        """Median of the last five breaths. A one-pole filter here was tuned for 50 updates a second but
        updated once per breath, so it never left its initial 4 s."""
        return float(np.median(self.periods))

    def frame(self, t: float) -> dict:
        lvl = self.cal.normalize("/mic/level/fast", self.level)
        fast, mid, slow = self.ladder.process(lvl)
        if fast - mid > 0.2 and t - self.onset_t > 0.15:
            self.onset_t = t
            self._events.append(Event("/mic/onset", t, [clamp01(fast - mid)]))
        b = float(self.breath_lp.process(np.array([lvl]))[0])
        bm = float(self.breath_mean.process(np.array([b]))[0])
        above = b > bm
        if above and not self.above and (self.last_in is None or t - self.last_in > 1.5):
            if self.last_in is not None and t - self.last_in < 15:
                self.periods.append(t - self.last_in)
            self.last_in = t
            self._events.append(Event("/mic/breath/in", t, [self.period]))
        self.above = above
        per = max(0.5, self.period)
        phase = ((t - self.last_in) / per) % 1.0 if self.last_in is not None else 0.0
        return {"/mic/level/fast": clamp01(fast), "/mic/level/mid": clamp01(mid), "/mic/level/slow": clamp01(slow),
                "/mic/breath": clamp01(b), "/mic/breath/phase": clamp01(phase)}

    def events(self) -> list[Event]:
        ev, self._events = self._events, []
        return ev
