import numpy as np
from microcosmos_hub.features.eeg import EegFeatures

def test_alpha_dominates_for_10hz_signal():
    fs = 256
    e = EegFeatures(fs=fs)
    rng = np.random.default_rng(0)
    t = 0.0
    for i in range(50 * 6):
        n = fs // 50
        tt = t + np.arange(n) / fs
        x = 30 * np.sin(2 * np.pi * 10 * tt)[:, None] + rng.normal(0, 3, (n, 4))
        t += n / fs
        e.push(x, t)
        f = e.frame(t)
    rel = {b: f[f"/head/eeg/rel/{b}/L"] for b in ("delta", "theta", "alpha", "beta", "gamma")}
    assert max(rel, key=rel.get) == "alpha"
    assert f["/head/eeg/quality"] > 0.9
    assert 0 <= f["/head/eeg/band/alpha/R"] <= 1 and 0 <= f["/head/eeg/alpha_asym"] <= 1
