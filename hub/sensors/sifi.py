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
    if not isinstance(pkt, dict):
        return None
    ptype = pkt.get("packet_type")
    data = pkt.get("data") or {}
    if ptype == "emg_armband" and all(k in data for k in EMG_KEYS):
        arr = _rows(data, EMG_KEYS)
        return Sample(name, "emg", t, arr, float(pkt.get("sample_rate") or 2000.0)) if len(arr) else None
    if ptype == "imu" and all(k in data for k in IMU_KEYS):
        arr = _rows(data, IMU_KEYS)
        return Sample(name, "imu", t, arr, float(pkt.get("sample_rate") or 50.0)) if len(arr) else None
    return None


def _rows(data: dict, keys: list) -> np.ndarray:
    """The samples of a packet as rows, without the rows the bridge filled with null for lost
    samples: one NaN would stay in the state of every filter downstream and silence the arm."""
    arr = np.column_stack([np.asarray(data[k], dtype=np.float32) for k in keys])
    return arr[np.isfinite(arr).all(axis=1)]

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
        # sifibridge sends one JSON object per datagram, so datagrams never need to be reassembled
        # across recvfrom() calls. With its -p option the object is pretty-printed over many lines,
        # so the whole datagram is parsed first; only if that fails is it read line by line, for a
        # datagram holding several compact objects. Anything that is not an object is discarded.
        seen = set()
        while self.running:
            try:
                chunk, _ = self.sock.recvfrom(65536)
            except socket.timeout:
                continue
            except OSError:
                break
            text = chunk.decode("utf-8", errors="replace")
            try:
                objs = [json.loads(text)]
            except ValueError:
                objs = []
                for line in text.split("\n"):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        objs.append(json.loads(line))
                    except ValueError:
                        log.debug("sifi udp: discarding malformed packet: %r", line[:200])
            for obj in objs:
                s = packet_to_sample(self.name, obj, time.monotonic())
                ptype = obj.get("packet_type") if isinstance(obj, dict) else type(obj).__name__
                if ptype not in seen:      # say once per packet type what arrives and whether it is used
                    seen.add(ptype)
                    keys = sorted((obj.get("data") or {}).keys()) if isinstance(obj, dict) else []
                    log.info("%s: packet type %r %s (data keys: %s)", self.name, ptype,
                             "used" if s is not None else "ignored", ", ".join(keys) or "none")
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
