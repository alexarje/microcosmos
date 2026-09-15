from __future__ import annotations
import json, logging, socket, threading, time
import numpy as np
from ..types import Sample
from .base import Sensor
from .lsl import LslSensor

log = logging.getLogger(__name__)

EMG_KEYS = [f"emg{i}" for i in range(8)]
IMU_KEYS = ["qw", "qx", "qy", "qz", "ax", "ay", "az"]

def packet_to_sample(name: str, pkt: dict, t: float) -> Sample | None:
    ptype = pkt.get("packet_type")
    data = pkt.get("data") or {}
    if ptype == "emg_armband" and all(k in data for k in EMG_KEYS):
        arr = np.column_stack([np.asarray(data[k], dtype=np.float32) for k in EMG_KEYS])
        return Sample(name, "emg", t, arr, float(pkt.get("sample_rate") or 2000.0))
    if ptype == "imu" and all(k in data for k in IMU_KEYS):
        arr = np.column_stack([np.asarray(data[k], dtype=np.float32) for k in IMU_KEYS])
        return Sample(name, "imu", t, arr, float(pkt.get("sample_rate") or 50.0))
    return None

class SifiUdpSensor(Sensor):
    def __init__(self, name: str, port: int, host: str = "127.0.0.1"):
        super().__init__(name)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((host, port))
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self._thread = None

    def start(self, on_sample):
        super().start(on_sample)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        super().stop()
        if self._thread:
            self._thread.join(timeout=1.0)
        self.sock.close()

    def _run(self):
        # sifibridge sends one JSON object per datagram (optionally
        # newline-terminated), so datagrams never need to be reassembled
        # across recvfrom() calls; a malformed line is discarded on its own.
        while self.running:
            try:
                chunk, _ = self.sock.recvfrom(65536)
            except socket.timeout:
                continue
            except OSError:
                break
            text = chunk.decode("utf-8", errors="replace")
            for line in text.split("\n"):
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    log.debug("sifi udp: discarding malformed packet: %r", line[:200])
                    continue
                s = packet_to_sample(self.name, obj, time.monotonic())
                if s is not None:
                    self._emit(s)

def _sifi_classify(match: str):
    def classify(info):
        if match in info.name() or match in info.source_id():
            n = info.channel_count()
            if n == 8:
                return ("emg", EMG_KEYS)
            if n == 7:
                return ("imu", IMU_KEYS)
        return None
    return classify

class SifiLslSensor(LslSensor):
    def __init__(self, name: str, match: str):
        super().__init__(name, _sifi_classify(match))
        self.match = match
