from __future__ import annotations
from collections import deque
import numpy as np
from .log import SessionReader
from .features.dsp import clamp01

PREFIXES = ("/arm", "/body", "/head", "/cam", "/mic")

class GhostSource:
    def __init__(self, session_dir, feature_rate: float = 50, window_s: float = 10.0):
        names, arr = SessionReader(session_dir).frames()
        keep = [i for i, n in enumerate(names) if n.startswith(PREFIXES)]
        self.names = ["/ghost" + names[i] for i in keep]
        self.cols = [i + 1 for i in keep]
        self.t = arr[:, 0] - (arr[0, 0] if len(arr) else 0.0)
        self.arr = arr
        n = int(feature_rate * window_s)
        self.live, self.ghost = deque(maxlen=n), deque(maxlen=n)

    def update(self, t_elapsed: float, frame: dict) -> dict:
        if len(self.arr) == 0 or not self.names:
            return {}
        span = float(self.t[-1]) if self.t[-1] > 0 else 1.0
        tt = t_elapsed % span
        i = int(np.searchsorted(self.t, tt))
        i = min(max(i, 0), len(self.arr) - 1)
        row = self.arr[i]
        out = {n: float(row[c]) for n, c in zip(self.names, self.cols)}
        coh = 0.5
        if "/body/qom/mid" in frame and "/ghost/body/qom/mid" in out:
            self.live.append(frame["/body/qom/mid"]); self.ghost.append(out["/ghost/body/qom/mid"])
            if len(self.live) > 10 and np.std(self.live) > 1e-6 and np.std(self.ghost) > 1e-6:
                coh = float((np.corrcoef(self.live, self.ghost)[0, 1] + 1) / 2)
        out["/ghost/coherence"] = clamp01(coh)
        return out
