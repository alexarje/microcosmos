import numpy as np
from microcosmos_hub.features.optics import OpticsFeatures

def test_heart_rate_from_ir_pulse():
    fs = 64
    o = OpticsFeatures(fs=fs)
    rng = np.random.default_rng(0)
    t = 0.0
    events = []
    for i in range(50 * 30):
        n = 1 if i % 50 else 2
        tt = t + np.arange(n) / fs
        x = 1000 + rng.normal(0, 0.5, (n, 16))
        for c in (2, 3, 6, 7):
            x[:, c] += 20 * np.sin(2 * np.pi * 1.2 * tt)
        t += n / fs
        o.push(x, t)
        f = o.frame(t)
        events += o.events()
    beats = [e for e in events if e.address == "/head/ppg/beat"]
    assert len(beats) > 20
    assert abs(f["/head/ppg/hr"] - (72 - 40) / 100) < 0.05
    assert 0 <= f["/head/fnirs/hbo"] <= 1 and 0 <= f["/head/ppg/phase"] <= 1
