from __future__ import annotations
import threading, time
import numpy as np
from ..types import Sample
from .base import Sensor

KINDS = {"Muse-EEG": "eeg", "Muse-ACCGYRO": "accgyro", "Muse-OPTICS": "optics"}

class MuseLslSensor(Sensor):
    def __init__(self, name: str = "head", match: str = "Muse"):
        super().__init__(name)
        self.match = match
        self._thread = None

    def start(self, on_sample):
        super().start(on_sample)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        super().stop()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _run(self):
        import pylsl
        inlets = []
        while self.running and not inlets:
            for info in pylsl.resolve_streams(wait_time=1.0):
                nm = info.name()
                if self.match not in nm:
                    continue
                for prefix, stream in KINDS.items():
                    if nm.startswith(prefix):
                        inlets.append((stream, pylsl.StreamInlet(info, max_chunklen=64), float(info.nominal_srate())))
        while self.running:
            got = False
            for stream, inlet, rate in inlets:
                chunk, ts = inlet.pull_chunk(timeout=0.0)
                if ts:
                    got = True
                    self._emit(Sample(self.name, stream, time.monotonic(), np.asarray(chunk, dtype=np.float32), rate))
            if not got:
                time.sleep(0.005)
