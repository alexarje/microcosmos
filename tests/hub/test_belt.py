import struct
import numpy as np
from microcosmos_hub.features.belt import BeltFeatures
from microcosmos_hub.sensors.flow import parse

def test_parse_takes_seven_little_endian_values():
    data = struct.pack("<9h", 1, -2, 300, 4, 5, 6, 7, 8, 9)
    assert parse(data)[:, 0].tolist() == [1, -2, 300, 4, 5, 6, 7]
    assert parse(data).shape == (7, 1)

def test_breath_period_and_phase():
    fs, n = 10.0, 7
    b = BeltFeatures(fs=fs)
    rng = np.random.default_rng(0)
    t, events, frames = 0.0, [], []
    for i in range(int(60 * fs / n)):   # 60 s of belt in packets of seven
        ts = t + np.arange(1, n + 1) / fs
        x = 2000 + 300 * np.sin(2 * np.pi * 0.2 * ts) + rng.normal(0, 10, n)   # 5 s breaths
        t = ts[-1]
        b.push(x, t)
        frames.append(b.frame(t))
        events += b.events()
    inh = [e for e in events if e.address == "/belt/breath/in"]
    assert 9 <= len(inh) <= 13
    assert abs(inh[-1].args[0] - 5.0) < 0.5
    assert abs(np.diff([e.t for e in inh[-5:]]).mean() - 5.0) < 0.3
    assert all(0.0 <= f["/belt/breath"] <= 1.0 and 0.0 <= f["/belt/breath/phase"] <= 1.0 for f in frames)

def test_invert_moves_the_inhale_by_half_a_breath():
    fs = 10.0
    ts = np.arange(1, 301) / fs
    x = np.sin(2 * np.pi * 0.2 * ts)
    up, down = BeltFeatures(fs=fs), BeltFeatures(fs=fs, invert=True)
    up.push(x, ts[-1]); down.push(x, ts[-1])
    a, c = up.events()[-1].t, down.events()[-1].t
    assert abs(abs(a - c) - 2.5) < 0.4
