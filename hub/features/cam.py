from __future__ import annotations
import numpy as np
from ..calibration import Calibration
from .dsp import Ladder, clamp01

class CamFeatures:
    def __init__(self, width: int = 80, height: int = 60, feature_rate: float = 50, calibration: Calibration | None = None):
        self.w, self.h = width, height
        self.cal = calibration or Calibration.empty()
        self.prev = None
        self.motion = 0.0
        self.cx = self.cy = 0.5
        self.ladder = Ladder(feature_rate)

    def push(self, data, t: float) -> None:
        x = np.asarray(data, dtype=float).reshape(-1)[-self.w * self.h:]
        if x.size != self.w * self.h:
            return
        img = x.reshape(self.h, self.w)
        if self.prev is not None:
            d = np.abs(img - self.prev)
            self.motion = float(d.mean() / 255.0)
            s = d.sum()
            if s > 1e-6:
                yy, xx = np.mgrid[0:self.h, 0:self.w]
                self.cx = float((d * xx).sum() / s / max(self.w - 1, 1))
                self.cy = float((d * yy).sum() / s / max(self.h - 1, 1))
        self.prev = img

    def frame(self, t: float) -> dict:
        raw = self.cal.normalize("/cam/qom/fast", self.motion) if "/cam/qom/fast" in self.cal.max else self.motion
        fast, mid, slow = self.ladder.process(raw)
        return {"/cam/qom/fast": clamp01(fast), "/cam/qom/mid": clamp01(mid), "/cam/qom/slow": clamp01(slow),
                "/cam/motion/x": clamp01(self.cx), "/cam/motion/y": clamp01(self.cy)}

    def events(self):
        return []
