from __future__ import annotations
from collections import deque
import numpy as np
from ..types import Event
from ..calibration import Calibration
from .dsp import SosFilter, bandpass_sos, lowpass_sos, OnePole, RunningBaseline, clamp01

IR_16, NIR_16 = (2, 3, 6, 7), (0, 1, 4, 5)

class OpticsFeatures:
    def __init__(self, fs: float = 64, feature_rate: float = 50, calibration: Calibration | None = None):
        self.fs = fs
        self.bp = SosFilter(bandpass_sos(fs, 0.7, 3.0), 1)
        self.lp_hbo = SosFilter(lowpass_sos(fs, 0.1), 1)
        self.lp_hbr = SosFilter(lowpass_sos(fs, 0.1), 1)
        self.hbo_base = RunningBaseline(feature_rate, 120.0)
        self.hbr_base = RunningBaseline(feature_rate, 120.0)
        self.hbo = self.hbr = 0.0
        self.prev = 0.0; self.prev_d = 0.0
        self.peak_max = OnePole(fs, 3.0, initial=1.0)
        self.last_beat = None
        self.periods = deque(maxlen=20)
        self.hr = OnePole(feature_rate, 3.0, initial=70.0)
        self.t_sample = 0.0
        self._events: list[Event] = []
        # fNIRS levels are baseline-relative and centered at 0.5; a dead
        # sensor should decay toward that rest level, not toward 0.
        self.rest_values = {"/head/fnirs/hbo": 0.5, "/head/fnirs/hbr": 0.5}

    def push(self, data, t: float) -> None:
        x = np.asarray(data, dtype=float)
        if x.ndim != 2 or len(x) == 0:
            return
        c = x.shape[1]
        ir = x[:, list(IR_16)].mean(axis=1) if c >= 16 else x[:, 0]
        nir = x[:, list(NIR_16)].mean(axis=1) if c >= 16 else x[:, min(1, c - 1)]
        self.hbo = float(self.lp_hbo.process(-np.log(np.maximum(ir, 1e-6)))[-1])
        self.hbr = float(self.lp_hbr.process(-np.log(np.maximum(nir, 1e-6)))[-1])
        p = self.bp.process(ir)
        n = len(p)
        for i in range(n):
            ts = t - (n - 1 - i) / self.fs
            v = p[i]
            self.peak_max.process(np.array([abs(v)]))
            d = v - self.prev
            # a beat is a local maximum above 30 percent of the running peak level, at least 0.33 s after the last
            if self.prev_d > 0 and d <= 0 and self.prev > 0.3 * float(self.peak_max.value) and (self.last_beat is None or ts - self.last_beat > 0.33):
                if self.last_beat is not None:
                    per = ts - self.last_beat
                    if 0.33 < per < 2.0:
                        self.periods.append(per)
                        self._events.append(Event("/head/ppg/beat", ts, [float(per)]))
                self.last_beat = ts
            self.prev, self.prev_d = v, d
        self.t_sample = t

    def frame(self, t: float) -> dict:
        if self.periods:
            bpm = 60.0 / float(np.mean(self.periods))
            hr = float(self.hr.process(np.array([bpm]))[0])
        else:
            hr = float(self.hr.value)
        rmssd = float(np.sqrt(np.mean(np.diff(self.periods) ** 2)) * 1000) if len(self.periods) > 2 else 0.0
        per = float(np.mean(self.periods)) if self.periods else 1.0
        phase = ((t - self.last_beat) / per) % 1.0 if self.last_beat is not None else 0.0
        return {"/head/ppg/hr": clamp01((hr - 40) / 100), "/head/ppg/hrv": clamp01(rmssd / 200),
                "/head/ppg/phase": clamp01(phase),
                "/head/fnirs/hbo": self.hbo_base.update(self.hbo), "/head/fnirs/hbr": self.hbr_base.update(self.hbr)}

    def events(self) -> list[Event]:
        ev, self._events = self._events, []
        return ev
