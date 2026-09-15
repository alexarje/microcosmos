from __future__ import annotations
import logging, threading, time
import numpy as np
from ..types import Sample
from .base import Sensor

log = logging.getLogger(__name__)

class CameraSensor(Sensor):
    def __init__(self, name: str = "cam", device: int = 0, width: int = 80, height: int = 60, fps: float = 15):
        super().__init__(name)
        self.device, self.w, self.h, self.fps = device, width, height, fps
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
        try:
            import cv2
        except ImportError:
            log.warning("opencv not available; camera disabled")
            return
        cap = cv2.VideoCapture(self.device)
        if not cap.isOpened():
            log.warning("camera %s could not be opened", self.device)
            return
        period = 1.0 / self.fps
        while self.running:
            t0 = time.monotonic()
            # cap.read() can block past the usual ~0.1 s lifecycle budget if the
            # capture device stalls; this is inherent to OpenCV's blocking API.
            # The thread is a daemon, so it never blocks process exit.
            ok, frame = cap.read()
            if ok:
                g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                g = cv2.resize(g, (self.w, self.h), interpolation=cv2.INTER_AREA)
                self._emit(Sample(self.name, "frame", time.monotonic(), g.astype(np.float32).ravel()[None, :], self.fps))
            dt = period - (time.monotonic() - t0)
            if dt > 0:
                time.sleep(dt)
        cap.release()
