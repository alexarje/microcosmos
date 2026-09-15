from __future__ import annotations
from collections import deque
import numpy as np
from ..types import Event
from .dsp import Ladder, Hysteresis, clamp01

STATES = ["still", "swaying", "adjusting", "tense"]

class BodyState:
    def __init__(self, feature_rate: float = 50):
        self.dt = 1.0 / feature_rate
        self.ladder = Ladder(feature_rate)
        self.still_h = Hysteresis(on=0.35, off=0.25)   # tracks MOTION; still = not motion
        self.still_seconds = 0.0
        self.state = "swaying"
        self._events: list[Event] = []
        self._last_t = None

    def update(self, t: float, frame: dict) -> dict:
        keys = [k for k in frame if k.endswith("/qom/fast") and not k.startswith("/body") and not k.startswith("/ghost")]
        raw = float(np.mean([frame[k] for k in keys])) if keys else 0.0
        fast, mid, slow = self.ladder.process(raw)
        moving = self.still_h.update(mid)
        dt = self.dt if self._last_t is None else max(0.0, t - self._last_t)
        self._last_t = t
        self.still_seconds = 0.0 if moving else self.still_seconds + dt
        tense = max(frame.get("/arm/L/emg/total/mid", 0.0), frame.get("/arm/R/emg/total/mid", 0.0)) > 0.5
        if not moving:
            new = "still"
        elif tense:
            new = "tense"
        elif fast > 0.6:
            new = "adjusting"
        else:
            new = "swaying"
        if new != self.state:
            self._events.append(Event("/body/state/change", t, [self.state, new]))
            self.state = new
        return {
            "/body/qom/fast": clamp01(fast), "/body/qom/mid": clamp01(mid), "/body/qom/slow": clamp01(slow),
            "/body/still": 0.0 if moving else 1.0,
            "/body/still_time": clamp01(self.still_seconds / 300.0),
            "/body/state": STATES.index(new) / 3.0,
        }

    def events(self) -> list[Event]:
        ev, self._events = self._events, []
        return ev

class ArmPair:
    def __init__(self, feature_rate: float = 50, window_s: float = 10.0):
        n = int(feature_rate * window_s)
        self.L, self.R = deque(maxlen=n), deque(maxlen=n)

    def update(self, t: float, frame: dict) -> dict:
        l = frame.get("/arm/L/imu/qom/mid"); r = frame.get("/arm/R/imu/qom/mid")
        coh = 0.5
        if l is not None and r is not None:
            self.L.append(l); self.R.append(r)
            if len(self.L) > 10 and np.std(self.L) > 1e-6 and np.std(self.R) > 1e-6:
                coh = float((np.corrcoef(self.L, self.R)[0, 1] + 1) / 2)
        tl = frame.get("/arm/L/emg/total/mid", 0.0); tr = frame.get("/arm/R/emg/total/mid", 0.0)
        return {"/arms/asym": clamp01((tl - tr + 1) / 2), "/arms/coherence": clamp01(coh)}
