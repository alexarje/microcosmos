from __future__ import annotations
import logging, threading
from .config import Config
from .calibration import Calibration
from .types import Sample, Event
from .features.emg import EmgFeatures
from .features.imu import ImuFeatures
from .features.eeg import EegFeatures
from .features.optics import OpticsFeatures
from .features.mic import MicFeatures
from .features.cam import CamFeatures
from .features.belt import BeltFeatures
from .features.fusion import BodyState, ArmPair, ArmHeight

log = logging.getLogger(__name__)
ERROR_LOG_PERIOD = 10.0
# The sign of the armband's y axis that points down with the arm hanging; see ImuFeatures.
ARM_DOWN_SIGN = {"L": -1.0, "R": 1.0}

class Pipeline:
    def __init__(self, config: Config, calibration: Calibration):
        self.cfg, self.cal = config, calibration
        self.rate = config.feature_rate
        self.extractors: dict[tuple, object] = {}
        self.body = BodyState(self.rate)
        self.arms = ArmPair(self.rate)
        self.arm_height = ArmHeight(self.rate, calibration)
        self.lock = threading.Lock()
        self.names: list[str] | None = None
        self.scale: dict[str, float] = {}
        self.last_t = None
        # Per-extractor fallback state for exception containment: the last
        # frame() that succeeded, and the last time we logged a failure for
        # that extractor (so a persistently broken extractor logs at most
        # once every ERROR_LOG_PERIOD seconds instead of spamming per tick).
        self.last_frames: dict[tuple, dict] = {}
        self._err_log_t: dict[tuple, float] = {}

    def _make(self, sensor: str, stream: str, rate: float):
        if stream == "emg" and sensor.startswith("arm_"):
            return EmgFeatures(sensor[-1], fs=rate, feature_rate=self.rate, calibration=self.cal)
        if stream == "imu" and sensor.startswith("arm_"):
            return ImuFeatures(f"/arm/{sensor[-1]}/imu", fs=rate, feature_rate=self.rate, calibration=self.cal, layout="sifi",
                               down_sign=ARM_DOWN_SIGN.get(sensor[-1]))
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
        if stream == "belt":
            return BeltFeatures(fs=rate, feature_rate=self.rate, calibration=self.cal,
                                invert=bool(self.cfg.sensors.get(sensor, {}).get("invert", False)))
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
            for key, ex in self.extractors.items():
                sensor, stream = key
                if ex is None:
                    continue
                try:
                    f = ex.frame(t)
                    events += ex.events()
                    self.last_frames[key] = f
                except Exception:
                    last_log = self._err_log_t.get(key, -1e9)
                    if t - last_log > ERROR_LOG_PERIOD:
                        log.exception("extractor %s/%s failed; reusing last good frame", sensor, stream)
                        self._err_log_t[key] = t
                    f = self.last_frames.get(key)
                    if f is None:
                        continue
                if alive.get(sensor, True):
                    self.scale[sensor] = 1.0
                else:
                    self.scale[sensor] = max(0.0, self.scale.get(sensor, 1.0) - dt / 2.0)
                    scale = self.scale[sensor]
                    rest = getattr(ex, "rest_values", {})
                    f = {k: rest.get(k, 0.0) + (v - rest.get(k, 0.0)) * scale for k, v in f.items()}
                frame.update(f)
        frame.update(self.arms.update(t, frame))
        frame.update(self.arm_height.update(t, frame, alive))
        frame.update(self.body.update(t, frame))
        events += self.body.events()
        frame.update(extra)
        names = sorted(frame)
        changed = names != self.names
        self.names = names
        return names, [float(frame[n]) for n in names], events, changed
