from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np
import logging
import yaml
log = logging.getLogger(__name__)

@dataclass
class Calibration:
    rest: dict = field(default_factory=dict)
    max: dict = field(default_factory=dict)
    trigger_threshold: float = 0.6
    # While a calibration routine runs, the extractors must see the raw units
    # they measure, not the previous session's normalised scale: otherwise the
    # routine learns rest/max of already-normalised values and the next session
    # squashes everything (a raw clench lands mid-range). Not persisted.
    raw: bool = False

    @classmethod
    def empty(cls) -> "Calibration":
        return cls()

    def normalize(self, address: str, value: float) -> float:
        if self.raw:
            return float(value)
        lo = self.rest.get(address, 0.0)
        hi = self.max.get(address, 1.0)
        if hi - lo < 1e-9:
            return 0.0
        v = (value - lo) / (hi - lo)
        return float(min(1.0, max(0.0, v)))

    def save(self, path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(yaml.safe_dump({"rest": self.rest, "max": self.max,
                                              "trigger_threshold": self.trigger_threshold}))

    @classmethod
    def load(cls, path) -> "Calibration":
        raw = yaml.safe_load(Path(path).read_text()) or {}
        # A value that is not a finite number (a session with lost samples wrote some) is left out,
        # so its feature falls back to the default scale and does not sit at zero.
        finite = lambda d: {k: v for k, v in (d or {}).items() if isinstance(v, (int, float)) and np.isfinite(v)}
        rest, mx = finite(raw.get("rest")), finite(raw.get("max"))
        # A motion or muscle maximum that is barely above its rest value means that phase of the
        # calibration caught no movement (the camera at a new angle, a clench that did not come).
        # Normalising by it would put every small motion at full scale, so the body would never
        # count as still; the feature falls back to its default scale instead.
        for k in [k for k, hi in mx.items() if any(s in k for s in ("/qom/", "/emg/"))]:
            lo = rest.get(k, 0.0)
            if mx[k] - lo < max(1e-12, 0.5 * abs(lo)):
                log.warning("calibration: %s has no range (rest %.3g, max %.3g); default scale used", k, lo, mx[k])
                del mx[k]
        return cls(rest=rest, max=mx, trigger_threshold=float(raw.get("trigger_threshold", 0.6)))

class CalibrationRoutine:
    TRIGGER_ADDRS = ("/arm/L/emg/total/fast", "/arm/R/emg/total/fast")
    # Not learned here: the routine has no phase with the arms raised. Their endpoints are set
    # with the control page's arms down and arms up buttons and carried over by the app.
    SKIP = ("/body/arms/height",)

    def __init__(self, phases: list[tuple[str, float]]):
        self.phases = phases
        self.t0 = None
        self.samples: dict[str, dict[str, list]] = {name: {} for name, _ in phases}

    def start(self, t: float) -> None:
        self.t0 = t

    def progress(self, t: float) -> tuple[str, float, str | None] | None:
        """The running phase, the seconds left of it and the phase that follows; None when not running."""
        if self.t0 is None:
            return None
        e = t - self.t0
        for i, (name, dur) in enumerate(self.phases):
            if e < dur:
                return name, dur - e, (self.phases[i + 1][0] if i + 1 < len(self.phases) else None)
            e -= dur
        return None

    def phase(self, t: float) -> str | None:
        if self.t0 is None:
            return None
        e = t - self.t0
        for name, dur in self.phases:
            if e < dur:
                return name
            e -= dur
        return None

    def observe(self, t: float, frame: dict) -> None:
        ph = self.phase(t)
        if ph is None:
            return
        store = self.samples[ph]
        for k, v in frame.items():
            store.setdefault(k, []).append(float(v))

    def result(self) -> Calibration:
        rest, mx = {}, {}
        for k, vals in self.samples.get("rest", {}).items():
            if k in self.SKIP:
                continue
            rest[k] = float(np.percentile(vals, 90))
        for name, _ in self.phases:
            if name == "rest":
                continue
            for k, vals in self.samples[name].items():
                if k in self.SKIP:
                    continue
                mx[k] = max(mx.get(k, -np.inf), float(np.percentile(vals, 95)))
        rest = {k: v for k, v in rest.items() if np.isfinite(v)}
        cal = Calibration(rest=rest, max={k: v for k, v in mx.items() if np.isfinite(v) and v > rest.get(k, 0.0)})
        trig = self.samples.get("trigger", {})
        if all(a in trig for a in self.TRIGGER_ADDRS):
            # The trigger is the weaker arm, so calibrate against the weaker arm.
            both = [min(cal.normalize(self.TRIGGER_ADDRS[0], a), cal.normalize(self.TRIGGER_ADDRS[1], b))
                    for a, b in zip(trig[self.TRIGGER_ADDRS[0]], trig[self.TRIGGER_ADDRS[1]])]
            cal.trigger_threshold = 0.6 * float(np.percentile(both, 95))
        return cal
