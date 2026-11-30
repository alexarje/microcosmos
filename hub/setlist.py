from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
import logging
import yaml

log = logging.getLogger(__name__)

@dataclass
class SceneSpec:
    name: str
    duration: float
    crossfade: float = 4.0
    requires: tuple = ()
    trigger_allowed: bool = True
    visual: str = "dark"
    ghost: str | None = None
    # Let /cam/presence fade the scene in and out; the scene decides what that means.
    presence_gate: bool = False

@dataclass
class SetList:
    name: str
    scenes: list = field(default_factory=list)

    @classmethod
    def load(cls, path) -> "SetList":
        raw = yaml.safe_load(Path(path).read_text()) or {}
        scenes = [SceneSpec(name=s["name"], duration=float(s["duration"]), crossfade=float(s.get("crossfade", 4.0)),
                            requires=tuple(s.get("requires", [])), trigger_allowed=bool(s.get("trigger_allowed", True)),
                            visual=s.get("visual", "dark"), ghost=s.get("ghost"),
                            presence_gate=bool(s.get("presence_gate", False))) for s in raw.get("scenes", [])]
        return cls(name=raw.get("name", Path(path).stem), scenes=scenes)

class SceneRunner:
    def __init__(self, setlist: SetList, send: Callable, now: Callable[[], float]):
        self.setlist, self.send, self.now = setlist, send, now
        self.index = -1
        self.t_start = 0.0
        self.paused = False
        self.pause_t = 0.0
        self.finished = False

    @property
    def current(self) -> SceneSpec | None:
        return self.setlist.scenes[self.index] if 0 <= self.index < len(self.setlist.scenes) else None

    @property
    def elapsed(self) -> float:
        if self.current is None:
            return 0.0
        return (self.pause_t if self.paused else self.now()) - self.t_start

    @property
    def progress(self) -> float:
        c = self.current
        return min(1.0, self.elapsed / c.duration) if c and c.duration > 0 else 0.0

    def start(self) -> None:
        self.goto(0)

    def goto(self, index: int) -> None:
        if not (0 <= index < len(self.setlist.scenes)):
            log.warning("goto: index %d out of range (0..%d)", index, len(self.setlist.scenes) - 1)
            return
        if self.current is not None:
            self.send("exit", self.current.crossfade)
        self.index = index
        self.t_start = self.now()
        self.paused = False
        self.finished = False
        self.send("load", self.current.name)

    def next(self) -> None:
        if self.index + 1 < len(self.setlist.scenes):
            self.goto(self.index + 1)
        else:
            self.finished = True

    def prev(self) -> None:
        self.goto(max(0, self.index - 1))

    def toggle_pause(self) -> None:
        if self.paused:
            self.t_start += self.now() - self.pause_t
            self.paused = False
        else:
            self.pause_t = self.now()
            self.paused = True

    def tick(self) -> None:
        c = self.current
        if c is None or self.paused or self.finished:
            return
        if self.elapsed >= c.duration:
            self.next()
            return
        self.send("progress", self.progress)

    def state(self) -> dict:
        c = self.current
        return {"index": self.index, "name": c.name if c else None, "elapsed": round(self.elapsed, 1),
                "duration": c.duration if c else 0, "progress": round(self.progress, 3), "paused": self.paused,
                "finished": self.finished, "scenes": [s.name for s in self.setlist.scenes],
                "visual": c.visual if c else "dark"}

class ClenchTrigger:
    L, R = "/arm/L/emg/total/fast", "/arm/R/emg/total/fast"

    def __init__(self, threshold: float, hold_s: float = 2.0, lockout_s: float = 20.0, refractory_s: float = 5.0):
        self.threshold, self.hold_s, self.lockout_s, self.refractory_s = threshold, hold_s, lockout_s, refractory_s
        self.above_since = None
        self.held_s = 0.0
        self.last_fire = -1e9

    def update(self, t: float, frame: dict, scene_elapsed: float) -> bool:
        # Both arms, not the average: the spec's trigger is a two-arm clench,
        # and an average lets one hard-clenched arm carry a relaxed one.
        v = min(frame.get(self.L, 0.0), frame.get(self.R, 0.0))
        fired = False
        if v >= self.threshold:
            if self.above_since is None:
                self.above_since = t
            self.held_s = t - self.above_since
        elif v < self.threshold * 0.5:
            if self.above_since is not None and self.held_s >= self.hold_s \
                    and scene_elapsed >= self.lockout_s and t - self.last_fire >= self.refractory_s:
                fired = True
                self.last_fire = t
            self.above_since = None
            self.held_s = 0.0
        return fired
