from __future__ import annotations
import json, threading
from pathlib import Path
import numpy as np
from .types import Sample, Event

class SessionWriter:
    def __init__(self, directory):
        self.dir = Path(directory)
        (self.dir / "streams").mkdir(parents=True, exist_ok=True)
        self._files: dict[tuple, object] = {}
        self._frames = open(self.dir / "frames.f32", "ab")
        self._names = None
        self._events = open(self.dir / "events.jsonl", "a")
        self._lock = threading.Lock()
        self.closed = False

    def write_meta(self, meta: dict) -> None:
        (self.dir / "meta.json").write_text(json.dumps(meta, indent=1, default=str))

    def write_sample(self, s: Sample) -> None:
        with self._lock:
            if self.closed:
                return
            key = (s.sensor, s.stream)
            if key not in self._files:
                base = self.dir / "streams" / f"{s.sensor}_{s.stream}"
                base.with_suffix(".json").write_text(json.dumps({"rate": s.rate, "channels": int(s.data.shape[1])}))
                self._files[key] = open(base.with_suffix(".f32"), "ab")
            n = len(s.data)
            t = s.t - (n - 1 - np.arange(n)) / s.rate
            rows = np.column_stack([t, np.asarray(s.data, dtype=np.float32)]).astype(np.float32)
            self._files[key].write(rows.tobytes())

    def write_frame(self, t: float, names, values) -> None:
        with self._lock:
            if self.closed:
                return
            if self._names != list(names):
                self._names = list(names)
                (self.dir / "frames.json").write_text(json.dumps({"names": self._names}))
            self._frames.write(np.array([t, *values], dtype=np.float32).tobytes())

    def write_event(self, e: Event) -> None:
        with self._lock:
            if self.closed:
                return
            self._events.write(json.dumps({"address": e.address, "t": e.t, "args": e.args}) + "\n")

    def flush(self) -> None:
        with self._lock:
            if self.closed:
                return
            for f in list(self._files.values()) + [self._frames, self._events]:
                f.flush()

    def close(self) -> None:
        with self._lock:
            if self.closed:
                return
            self.closed = True
            for f in list(self._files.values()) + [self._frames, self._events]:
                f.flush()
                f.close()

class SessionReader:
    def __init__(self, directory):
        self.dir = Path(directory)

    def streams(self) -> dict:
        out = {}
        for j in sorted((self.dir / "streams").glob("*.json")):
            meta = json.loads(j.read_text())
            raw = np.fromfile(j.with_suffix(".f32"), dtype=np.float32)
            cols = meta["channels"] + 1
            arr = raw[: len(raw) // cols * cols].reshape(-1, cols)
            # rsplit, not split: sensor names like "arm_L" contain an underscore
            # themselves, so splitting from the left would misparse "arm_L_emg".
            sensor, stream = j.stem.rsplit("_", 1)
            out[(sensor, stream)] = (float(meta["rate"]), arr)
        return out

    def frames(self):
        meta = json.loads((self.dir / "frames.json").read_text()) if (self.dir / "frames.json").exists() else {"names": []}
        names = meta["names"]
        raw = np.fromfile(self.dir / "frames.f32", dtype=np.float32) if (self.dir / "frames.f32").exists() else np.zeros(0, np.float32)
        cols = len(names) + 1
        arr = raw[: len(raw) // cols * cols].reshape(-1, cols) if cols > 1 and len(raw) else np.zeros((0, cols), np.float32)
        return names, arr

    def events(self) -> list[Event]:
        p = self.dir / "events.jsonl"
        if not p.exists():
            return []
        return [Event(d["address"], d["t"], d["args"]) for d in (json.loads(l) for l in p.read_text().splitlines() if l.strip())]

    def iter_samples(self, chunk_s: float = 0.02):
        """Yield Samples from all streams merged in time order, each chunk covering chunk_s seconds."""
        chunks = []
        for (sensor, stream), (rate, arr) in self.streams().items():
            n = max(1, int(round(rate * chunk_s)))
            for i in range(0, len(arr), n):
                block = arr[i:i + n]
                chunks.append((float(block[-1, 0]), sensor, stream, rate, block[:, 1:]))
        chunks.sort(key=lambda c: c[0])
        for t, sensor, stream, rate, data in chunks:
            yield Sample(sensor, stream, t, data, rate)
