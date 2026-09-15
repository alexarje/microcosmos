from __future__ import annotations
import time
from typing import Callable
from ..types import Sample

class Sensor:
    name: str = "sensor"
    def __init__(self, name: str):
        self.name = name
        self.last_t = -1e9
        self._on_sample: Callable[[Sample], None] | None = None
        self.running = False
    def start(self, on_sample: Callable[[Sample], None]) -> None:
        self._on_sample = on_sample
        self.running = True
    def stop(self) -> None:
        self.running = False
    @property
    def alive(self) -> bool:
        return time.monotonic() - self.last_t < 1.0
    def _emit(self, sample: Sample) -> None:
        self.last_t = time.monotonic()
        if self._on_sample:
            self._on_sample(sample)
