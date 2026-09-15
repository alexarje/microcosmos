import time
import numpy as np
import cv2
from microcosmos_hub.sensors.camera import CameraSensor

class _NotOpenedCapture:
    def __init__(self, device):
        pass
    def isOpened(self):
        return False
    def read(self):
        return False, None
    def release(self):
        pass

def test_camera_not_opened_stays_not_alive(monkeypatch):
    monkeypatch.setattr(cv2, "VideoCapture", _NotOpenedCapture)
    s = CameraSensor(device=0)
    s.start(lambda sample: None)
    time.sleep(0.2)
    assert not s.alive
    t0 = time.monotonic()
    s.stop()
    assert time.monotonic() - t0 < 1.0

class _FrameCapture:
    def __init__(self, device):
        pass
    def isOpened(self):
        return True
    def read(self):
        return True, np.zeros((240, 320, 3), dtype=np.uint8)
    def release(self):
        pass

def test_camera_emits_frame_sample(monkeypatch):
    monkeypatch.setattr(cv2, "VideoCapture", _FrameCapture)
    got = []
    s = CameraSensor(device=0, width=80, height=60, fps=30)
    s.start(got.append)
    t0 = time.monotonic()
    while not got and time.monotonic() - t0 < 3:
        time.sleep(0.05)
    s.stop()
    assert got
    sample = got[0]
    assert sample.stream == "frame"
    assert sample.data.shape == (1, 80 * 60)
