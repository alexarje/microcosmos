from __future__ import annotations
import numpy as np
from ..types import Event
from ..calibration import Calibration
from .dsp import SosFilter, highpass_sos, lowpass_sos, Ladder, OnePole, clamp01

# Full scale of the EMG envelope before any calibration, in volts: sifibridge 2.0.2 and later report
# EMG in volts, where a hard clench gives an envelope of the order of 0.1 mV. A calibration replaces it.
DEFAULT_FULL_SCALE = 2e-4


class EmgFeatures:
    def __init__(self, side: str, fs: float = 2000, feature_rate: float = 50, calibration: Calibration | None = None):
        self.side, self.fs = side, fs
        self.cal = calibration or Calibration.empty()
        self.hp = SosFilter(highpass_sos(fs, 20, order=2), 8)
        self.lp = SosFilter(lowpass_sos(fs, 10, order=2), 8)
        self.env = np.zeros(8)
        self.ladder = Ladder(feature_rate)
        self.env_mid = OnePole(feature_rate, 2.0)
        self.onset_t = -1.0
        self._events: list[Event] = []
        self.p = f"/arm/{side}/emg"

    def push(self, data: np.ndarray, t: float) -> None:
        x = np.asarray(data, dtype=float)
        if x.ndim != 2 or x.shape[1] != 8 or len(x) == 0:
            return
        x = x[np.isfinite(x).all(axis=1)]
        if len(x) == 0:
            return
        y = self.lp.process(np.abs(self.hp.process(x)))
        if not np.isfinite(y[-1]).all():      # a filter state gone bad would silence the arm for good
            self.hp = SosFilter(highpass_sos(self.fs, 20, order=2), 8)
            self.lp = SosFilter(lowpass_sos(self.fs, 10, order=2), 8)
            return
        self.env = y[-1]

    def _norm(self, address: str, value: float) -> float:
        if not self.cal.raw and address not in self.cal.max:
            return clamp01(value / DEFAULT_FULL_SCALE)
        return self.cal.normalize(address, value)

    def frame(self, t: float) -> dict:
        f = {}
        env = np.array([self._norm(f"{self.p}/env/{i}", self.env[i]) for i in range(8)])
        for i in range(8):
            f[f"{self.p}/env/{i}"] = float(env[i])
        total = float(env.mean())
        fast, mid, slow = self.ladder.process(total)
        f[f"{self.p}/total/fast"] = clamp01(fast)
        f[f"{self.p}/total/mid"] = clamp01(mid)
        f[f"{self.p}/total/slow"] = clamp01(slow)
        ang = 2 * np.pi * np.arange(8) / 8
        if env.sum() > 1e-6:
            c = np.arctan2((env * np.sin(ang)).sum(), (env * np.cos(ang)).sum()) / (2 * np.pi)
            f[f"{self.p}/centroid"] = float(c % 1.0)
        else:
            f[f"{self.p}/centroid"] = 0.0
        mid_per_channel = self.env_mid.process(env[None, :])[0]
        rise = env - mid_per_channel
        if rise.max() > 0.25 and t - self.onset_t > 0.3:
            self.onset_t = t
            self._events.append(Event(f"{self.p}/onset", t, [int(rise.argmax()), clamp01(rise.max())]))
        return f

    def events(self) -> list[Event]:
        ev, self._events = self._events, []
        return ev
