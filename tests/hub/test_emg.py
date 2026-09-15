import numpy as np
from microcosmos_hub.features.emg import EmgFeatures
from microcosmos_hub.calibration import Calibration

def _run(emg, chunks, dt):
    frames, events = [], []
    t = 0.0
    for c in chunks:
        t += dt
        emg.push(c, t)
        frames.append(emg.frame(t))
        events += emg.events()
    return frames, events

def test_envelope_follows_burst_on_channel_3():
    rng = np.random.default_rng(1)
    fs, n = 2000, 40
    cal = Calibration(rest={f"/arm/L/emg/env/{i}": 0.0 for i in range(8)},
                      max={f"/arm/L/emg/env/{i}": 0.5 for i in range(8)})
    emg = EmgFeatures("L", fs=fs, calibration=cal)
    chunks = [rng.normal(0, 0.01, (n, 8)) for _ in range(100)]
    for c in chunks[50:]:
        c[:, 3] += rng.normal(0, 1.0, n)
    frames, events = _run(emg, chunks, n / fs)
    quiet = frames[40]
    loud = frames[-1]
    assert quiet["/arm/L/emg/env/3"] < 0.1
    assert loud["/arm/L/emg/env/3"] > 0.5
    assert loud["/arm/L/emg/env/0"] < 0.1
    assert loud["/arm/L/emg/total/fast"] > loud["/arm/L/emg/total/slow"]
    onsets = [e for e in events if e.address == "/arm/L/emg/onset"]
    assert len(onsets) >= 1 and onsets[0].args[0] == 3
    assert abs(loud["/arm/L/emg/centroid"] - 3 / 8) < 0.05

def test_frame_has_all_addresses():
    emg = EmgFeatures("R")
    emg.push(np.zeros((40, 8)), 0.02)
    f = emg.frame(0.02)
    for i in range(8):
        assert f"/arm/R/emg/env/{i}" in f
    for r in ("fast", "mid", "slow"):
        assert f"/arm/R/emg/total/{r}" in f
    assert "/arm/R/emg/centroid" in f
    assert all(0.0 <= v <= 1.0 for v in f.values())
