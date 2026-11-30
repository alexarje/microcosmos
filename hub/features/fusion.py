from __future__ import annotations
from collections import deque
import numpy as np
from ..types import Event
from .dsp import Ladder, Hysteresis, OnePole, clamp01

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

class ArmHeight:
    """/body/arms/height: the mean forearm elevation of the two armbands, 0 with the arms
    hanging down and 1 with them raised, smoothed over about half a second.

    The endpoints are elevations in the units of /arm/<side>/imu/elevation (0 down, 0.5
    horizontal, 1 straight up). The defaults come from the sessions of 28 and 29 November
    2026, where hanging arms sat near 0.05 to 0.1 and arms raised forward or sideways near 0.45.
    A calibration file overrides them with rest["/body/arms/height"] (arms down) and
    max["/body/arms/height"] (arms up); the control page's arms down and arms up buttons set them.
    """
    ADDRESS = "/body/arms/height"
    SIDES = (("arm_L", "/arm/L/imu/elevation"), ("arm_R", "/arm/R/imu/elevation"))
    DOWN, UP = 0.1, 0.45

    def __init__(self, feature_rate: float = 50, calibration=None, tau: float = 0.5):
        self.cal = calibration
        self.smooth = OnePole(feature_rate, tau)
        self.raw = None
        self.value = 0.0
        self.flip = False                  # the control page's flip button: arms up gives 0

    def endpoints(self) -> tuple[float, float]:
        rest = getattr(self.cal, "rest", {}) or {}
        mx = getattr(self.cal, "max", {}) or {}
        return float(rest.get(self.ADDRESS, self.DOWN)), float(mx.get(self.ADDRESS, self.UP))

    def update(self, t: float, frame: dict, alive: dict | None = None) -> dict:
        alive = alive or {}
        vals = [frame[k] for s, k in self.SIDES if k in frame and alive.get(s, True)]
        if not vals:
            # No band: hold the last height rather than dropping to arms down.
            return {self.ADDRESS: self.value} if self.raw is not None else {}
        self.raw = float(np.mean(vals))
        down, up = self.endpoints()
        if abs(up - down) < 0.05:          # endpoints set without moving the arms: use the defaults
            down, up = self.DOWN, self.UP
        h = clamp01((self.raw - down) / (up - down))
        if self.flip:
            h = 1.0 - h
        self.value = clamp01(float(self.smooth.process(np.array([h]))[0]))
        return {self.ADDRESS: self.value}
