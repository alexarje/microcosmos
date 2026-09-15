from __future__ import annotations
import threading
from .config import Config
from .calibration import Calibration
from .types import Sample, Event
from .features.emg import EmgFeatures
from .features.imu import ImuFeatures
from .features.eeg import EegFeatures
from .features.optics import OpticsFeatures
from .features.mic import MicFeatures
from .features.cam import CamFeatures
from .features.fusion import BodyState, ArmPair

class Pipeline:
    def __init__(self, config: Config, calibration: Calibration):
        self.cfg, self.cal = config, calibration
        self.rate = config.feature_rate
        self.extractors: dict[tuple, object] = {}
        self.body = BodyState(self.rate)
        self.arms = ArmPair(self.rate)
        self.lock = threading.Lock()
        self.names: list[str] | None = None
        self.scale: dict[str, float] = {}
        self.last_t = None

    def _make(self, sensor: str, stream: str, rate: float):
        if stream == "emg" and sensor.startswith("arm_"):
            return EmgFeatures(sensor[-1], fs=rate, feature_rate=self.rate, calibration=self.cal)
        if stream == "imu" and sensor.startswith("arm_"):
            return ImuFeatures(f"/arm/{sensor[-1]}/imu", fs=rate, feature_rate=self.rate, calibration=self.cal, layout="sifi")
        if stream == "imu":
            return ImuFeatures(f"/{sensor}/imu", fs=rate, feature_rate=self.rate, calibration=self.cal, layout="sifi")
        if stream == "accgyro":
            return ImuFeatures("/head/imu", fs=rate, feature_rate=self.rate, calibration=self.cal, layout="accgyro")
        if stream == "eeg":
            return EegFeatures(fs=rate, feature_rate=self.rate, calibration=self.cal)
        if stream == "optics":
            return OpticsFeatures(fs=rate, feature_rate=self.rate, calibration=self.cal)
        if stream == "audio":
            return MicFeatures(fs=rate, feature_rate=self.rate, calibration=self.cal)
        if stream == "frame":
            c = self.cfg.sensors.get("cam", {})
            return CamFeatures(width=int(c.get("width", 80)), height=int(c.get("height", 60)), feature_rate=self.rate, calibration=self.cal)
        return None

    def push(self, s: Sample) -> None:
        key = (s.sensor, s.stream)
        with self.lock:
            ex = self.extractors.get(key)
            if ex is None and key not in self.extractors:
                ex = self._make(s.sensor, s.stream, s.rate)
                self.extractors[key] = ex
            if ex is not None:
                ex.push(s.data, s.t)

    def tick(self, t: float, alive: dict, extra: dict):
        dt = 1.0 / self.rate if self.last_t is None else max(0.0, t - self.last_t)
        self.last_t = t
        frame: dict[str, float] = {}
        events: list[Event] = []
        with self.lock:
            for (sensor, stream), ex in self.extractors.items():
                if ex is None:
                    continue
                f = ex.frame(t)
                events += ex.events()
                if alive.get(sensor, True):
                    self.scale[sensor] = 1.0
                else:
                    self.scale[sensor] = max(0.0, self.scale.get(sensor, 1.0) - dt / 2.0)
                    f = {k: v * self.scale[sensor] for k, v in f.items()}
                frame.update(f)
        frame.update(self.arms.update(t, frame))
        frame.update(self.body.update(t, frame))
        events += self.body.events()
        frame.update(extra)
        names = sorted(frame)
        changed = names != self.names
        self.names = names
        return names, [float(frame[n]) for n in names], events, changed
