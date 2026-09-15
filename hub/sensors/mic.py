from __future__ import annotations
import logging, time
import numpy as np
from ..types import Sample
from .base import Sensor

log = logging.getLogger(__name__)

class MicSensor(Sensor):
    def __init__(self, name: str = "mic", samplerate: int = 48000, blocksize: int = 960, device=None):
        super().__init__(name)
        self.sr, self.block, self.device = samplerate, blocksize, device
        self.stream = None

    def start(self, on_sample):
        super().start(on_sample)
        try:
            import sounddevice as sd
            self.stream = sd.InputStream(samplerate=self.sr, blocksize=self.block, channels=1, device=self.device,
                                         dtype="float32", callback=self._cb)
            self.stream.start()
        except Exception as e:  # noqa: BLE001
            log.warning("microphone not started: %s", e)
            self.stream = None

    def _cb(self, indata, frames, t, status):
        self._emit(Sample(self.name, "audio", time.monotonic(), np.array(indata, dtype=np.float32), float(self.sr)))

    def stop(self):
        super().stop()
        if self.stream:
            self.stream.stop(); self.stream.close()
