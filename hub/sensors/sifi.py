from __future__ import annotations
import json, socket, threading, time
import numpy as np
from ..types import Sample
from .base import Sensor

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
        buf = b""
        while self.running:
            try:
                chunk, _ = self.sock.recvfrom(65536)
            except socket.timeout:
                continue
            except OSError:
                break
            buf += chunk
            while True:
                buf = buf.lstrip()
                if not buf:
                    break
                try:
                    obj, idx = json.JSONDecoder().raw_decode(buf.decode("utf-8", errors="ignore"))
                except ValueError:
                    break
                buf = buf[len(buf.decode("utf-8", errors="ignore")[:idx].encode("utf-8")):]
                s = packet_to_sample(self.name, obj, time.monotonic())
                if s is not None:
                    self._emit(s)

class SifiLslSensor(Sensor):
    def __init__(self, name: str, match: str):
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
                if self.match in info.name() or self.match in info.source_id():
                    n = info.channel_count()
                    stream = "emg" if n == 8 else "imu" if n == 7 else None
                    if stream:
                        inlets.append((stream, pylsl.StreamInlet(info, max_chunklen=64), float(info.nominal_srate())))
        while self.running:
            got_any = False
            for stream, inlet, rate in inlets:
                chunk, ts = inlet.pull_chunk(timeout=0.0)
                if ts:
                    got_any = True
                    self._emit(Sample(self.name, stream, time.monotonic(), np.asarray(chunk, dtype=np.float32), rate))
            if not got_any:
                time.sleep(0.005)
