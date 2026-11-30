from __future__ import annotations
import numpy as np
from ..types import Event
from ..calibration import Calibration
from .dsp import SosFilter, highpass_sos, lowpass_sos, bandpass_sos, OnePole, Ladder, clamp01

class ImuFeatures:
    def __init__(self, prefix: str, fs: float, feature_rate: float = 50,
                 calibration: Calibration | None = None, layout: str = "sifi",
                 down_sign: float | None = None):
        self.p, self.fs, self.layout = prefix, fs, layout
        # Forearm elevation, for an armband only: the band's y axis lies along the forearm, and
        # down_sign is the sign of y that points to the ground with the arm hanging (-1 on the
        # left band, +1 on the right, as worn in the sessions of 28 and 29 November 2026).
        self.down_sign = down_sign
        self.acc_lp = OnePole(fs, 0.2)
        self.elevation = 0.0
        self.cal = calibration or Calibration.empty()
        self.hp1 = SosFilter(highpass_sos(fs, 0.2), 3)
        self.bp = SosFilter(bandpass_sos(fs, 0.2, 5.0), 3)
        self.vel = np.zeros(3)
        self.speed = 0.0
        self.ladder = Ladder(feature_rate)
        self.grav = OnePole(fs, 0.5)
        self.gyro_hp = SosFilter(highpass_sos(fs, 0.05), 1)
        self.yaw_acc = 0.0
        self.pitch = self.roll = self.yaw = 0.5
        self.prev_acc = None
        self.spike_t = -1.0
        self.jerk_max = 0.0
        self._primed = False
        self._events: list[Event] = []
        # Tilt/yaw are angles re-based to a 0..1 "level" range around 0.5, so a
        # dead sensor's contribution should decay toward level (0.5), not 0.
        self.rest_values = {f"{prefix}/tilt/pitch": 0.5, f"{prefix}/tilt/roll": 0.5, f"{prefix}/yaw": 0.5}

    def push(self, data: np.ndarray, t: float) -> None:
        x = np.asarray(data, dtype=float)
        if x.ndim != 2 or len(x) == 0:
            return
        if self.layout == "sifi":
            q, acc = x[:, 0:4], x[:, 4:7]
            qw, qx, qy, qz = q[-1]
            self.pitch = float(np.arcsin(np.clip(2 * (qw * qy - qz * qx), -1, 1)))
            self.roll = float(np.arctan2(2 * (qw * qx + qy * qz), 1 - 2 * (qx * qx + qy * qy)))
            self.yaw = float(np.arctan2(2 * (qw * qz + qx * qy), 1 - 2 * (qy * qy + qz * qz)))
            if self.down_sign is not None:
                g = self.acc_lp.process(acc)[-1]
                n = float(np.linalg.norm(g))
                if n > 1e-6:
                    self.elevation = float(np.arccos(np.clip(self.down_sign * g[1] / n, -1, 1)) / np.pi)
        else:
            acc, gyr = x[:, 0:3], x[:, 3:6]
            g = self.grav.process(acc)[-1]
            self.pitch = float(np.arctan2(g[0], np.hypot(g[1], g[2])))
            self.roll = float(np.arctan2(g[1], g[2] if abs(g[2]) > 1e-6 else 1e-6))
            gz = self.gyro_hp.process(gyr[:, 2])
            self.yaw_acc += float(gz.sum() / self.fs) * np.pi / 180.0
            self.yaw = float(((self.yaw_acc + np.pi) % (2 * np.pi)) - np.pi)
        # jerk for spikes
        jerk = np.abs(np.diff(acc, axis=0, prepend=acc[:1] if self.prev_acc is None else self.prev_acc[None, :])).max()
        self.prev_acc = acc[-1]
        self.jerk_max = max(self.jerk_max, float(jerk))
        # quantity of motion
        if not self._primed:
            self.hp1.prime(acc[0])
            self._primed = True
        a = self.hp1.process(acc)
        v = np.cumsum(a, axis=0) / self.fs + self.vel
        self.vel = v[-1]
        self.vel *= 0.999  # leak against drift
        v = self.bp.process(v)
        self.speed = float(np.linalg.norm(v, axis=1).mean())

    def frame(self, t: float) -> dict:
        raw = self.speed
        fast, mid, slow = self.ladder.process(raw)
        f = {
            f"{self.p}/qom/fast": self.cal.normalize(f"{self.p}/qom/fast", fast),
            f"{self.p}/qom/mid": self.cal.normalize(f"{self.p}/qom/fast", mid),
            f"{self.p}/qom/slow": self.cal.normalize(f"{self.p}/qom/fast", slow),
            f"{self.p}/tilt/pitch": clamp01(self.pitch / (np.pi / 2) * 0.5 + 0.5),
            f"{self.p}/tilt/roll": clamp01(self.roll / np.pi * 0.5 + 0.5),
            f"{self.p}/yaw": clamp01(self.yaw / np.pi * 0.5 + 0.5),
        }
        if self.down_sign is not None:
            # 0 hanging down, 0.5 horizontal (forward or sideways), 1 straight up.
            f[f"{self.p}/elevation"] = clamp01(self.elevation)
        jerk_n = self.cal.normalize(f"{self.p}/jerk", self.jerk_max)
        if jerk_n > 0.5 and t - self.spike_t > 1.0:
            self.spike_t = t
            self._events.append(Event(f"{self.p}/spike", t, [float(jerk_n)]))
        self.jerk_max = 0.0
        return f

    def events(self) -> list[Event]:
        ev, self._events = self._events, []
        return ev
