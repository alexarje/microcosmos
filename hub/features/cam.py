from __future__ import annotations
import numpy as np
from ..calibration import Calibration
from .dsp import Ladder, Hysteresis, clamp01

class Presence:
    """Whether a person is in the camera's view: the share of pixels that differ from a
    reference frame of the empty view, with hysteresis and a hold, so a moment in which the
    person matches the background does not count as leaving. The reference is the mean of the
    first frames after start or after reset(), so take it with the view empty."""
    def __init__(self, ref_frames: int = 10, pixel_threshold: float = 25.0, on: float = 0.04, off: float = 0.02,
                 hold_s: float = 2.0):
        self.ref_frames, self.pixel_threshold, self.hold_s = ref_frames, pixel_threshold, hold_s
        self.h = Hysteresis(on=on, off=off)
        self.reset()

    def reset(self) -> None:
        self.ref = None
        self._acc, self._n = None, 0
        self.share = 0.0
        self.present = False
        self.h.state = False
        self.absent_since = None

    def push(self, img: np.ndarray, t: float) -> None:
        if self.ref is None:
            self._acc = img.copy() if self._acc is None else self._acc + img
            self._n += 1
            if self._n >= self.ref_frames:
                self.ref = self._acc / self._n
            return
        self.share = float((np.abs(img - self.ref) > self.pixel_threshold).mean())
        if self.h.update(self.share):
            self.present, self.absent_since = True, None
        elif self.present:
            if self.absent_since is None:
                self.absent_since = t
            if t - self.absent_since >= self.hold_s:
                self.present, self.absent_since = False, None

class CamFeatures:
    def __init__(self, width: int = 80, height: int = 60, feature_rate: float = 50, calibration: Calibration | None = None):
        self.w, self.h = width, height
        self.cal = calibration or Calibration.empty()
        self.prev = None
        self.motion = 0.0
        self.cx = self.cy = 0.5
        self.ladder = Ladder(feature_rate)
        self.presence = Presence()

    def push(self, data, t: float) -> None:
        x = np.asarray(data, dtype=float).reshape(-1)[-self.w * self.h:]
        if x.size != self.w * self.h:
            return
        img = x.reshape(self.h, self.w)
        self.presence.push(img, t)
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
                "/cam/motion/x": clamp01(self.cx), "/cam/motion/y": clamp01(self.cy),
                "/cam/presence": 1.0 if self.presence.present else 0.0}

    def events(self):
        return []
