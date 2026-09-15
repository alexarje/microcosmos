from __future__ import annotations
import numpy as np
from scipy import signal
from ..calibration import Calibration
from .dsp import OnePole, RunningBaseline, clamp01

BANDS = {"delta": (1, 4), "theta": (4, 8), "alpha": (8, 13), "beta": (13, 30), "gamma": (30, 45)}

class EegFeatures:
    def __init__(self, fs: float = 256, feature_rate: float = 50, calibration: Calibration | None = None):
        self.fs = fs
        self.buf = np.zeros((int(2 * fs), 4))
        self.filled = 0
        self.last_psd_t = -1.0
        self.rel = {(b, h): 0.2 for b in BANDS for h in "LR"}
        self.smooth = {k: OnePole(feature_rate, 1.0, initial=0.2) for k in self.rel}
        self.base = {k: RunningBaseline(feature_rate, 60.0) for k in self.rel}
        self.asym_base = RunningBaseline(feature_rate, 60.0)
        self.quality = 1.0
        # Band/asymmetry outputs are baseline-relative and centered at 0.5;
        # quality defaults to fully-good (1.0). A dead sensor should decay
        # toward these rest levels, not toward 0.
        self.rest_values = {f"/head/eeg/band/{b}/{h}": 0.5 for b in BANDS for h in "LR"}
        self.rest_values["/head/eeg/alpha_asym"] = 0.5
        self.rest_values["/head/eeg/quality"] = 1.0

    def push(self, data, t: float) -> None:
        x = np.asarray(data, dtype=float)
        if x.ndim != 2 or x.shape[1] < 4 or len(x) == 0:
            return
        x = x[:, :4]
        n = len(x)
        if n >= len(self.buf):
            self.buf[:] = x[-len(self.buf):]
        else:
            self.buf = np.roll(self.buf, -n, axis=0)
            self.buf[-n:] = x
        self.filled = min(len(self.buf), self.filled + n)

    def _update_psd(self):
        if self.filled < self.fs:
            return
        x = self.buf - self.buf.mean(axis=0)
        f, p = signal.welch(x, fs=self.fs, nperseg=min(256, len(x)), axis=0)
        total = p[(f >= 1) & (f <= 45)].sum(axis=0) + 1e-12
        for b, (lo, hi) in BANDS.items():
            bp = p[(f >= lo) & (f < hi)].sum(axis=0) / total
            self.rel[(b, "L")] = float(bp[:2].mean())
            self.rel[(b, "R")] = float(bp[2:4].mean())
        ptp = np.ptp(x, axis=0).max()
        self.quality = clamp01(1.0 - (ptp - 200.0) / 800.0)

    def frame(self, t: float) -> dict:
        if t - self.last_psd_t >= 0.1:
            self.last_psd_t = t
            self._update_psd()
        out = {}
        for (b, h), v in self.rel.items():
            s = float(self.smooth[(b, h)].process(np.array([v]))[0])
            out[f"/head/eeg/rel/{b}/{h}"] = clamp01(s)
            out[f"/head/eeg/band/{b}/{h}"] = self.base[(b, h)].update(s)
        out["/head/eeg/alpha_asym"] = self.asym_base.update(out["/head/eeg/rel/alpha/R"] - out["/head/eeg/rel/alpha/L"])
        out["/head/eeg/quality"] = self.quality
        return out

    def events(self):
        return []
