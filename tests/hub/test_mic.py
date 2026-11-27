import numpy as np
from microcosmos_hub.features.mic import MicFeatures

def test_level_onset_and_breath_period():
    fs, block = 48000, 960
    m = MicFeatures(fs=fs)
    rng = np.random.default_rng(0)
    t = 0.0
    frames, events = [], []
    for i in range(50 * 20):   # 20 s
        t += block / fs
        env = 0.5 + 0.5 * np.sin(2 * np.pi * 0.25 * t)      # 4 s breath cycle
        x = rng.normal(0, 0.05, block) * (0.1 + env)
        if 10.0 < t < 10.1:
            x += rng.normal(0, 0.5, block)                     # a sharp sound
        m.push(x, t)
        frames.append(m.frame(t))
        events += m.events()
    assert any(e.address == "/mic/onset" and 10.0 < e.t < 10.3 for e in events)
    inh = [e for e in events if e.address == "/mic/breath/in"]
    assert len(inh) >= 3
    assert abs(inh[-1].args[0] - 4.0) < 0.6
    assert 0.0 <= frames[-1]["/mic/breath/phase"] <= 1.0
    assert frames[-1]["/mic/level/fast"] > 0.0


def test_breath_period_follows_a_slow_breath():
    """At 6 s per breath the period must move away from its initial 4 s."""
    fs, block = 48000, 960
    m = MicFeatures(fs=fs)
    rng = np.random.default_rng(1)
    t, events = 0.0, []
    for i in range(50 * 60):   # 60 s
        t += block / fs
        env = 0.5 + 0.5 * np.sin(2 * np.pi * t / 6.0)
        m.push(rng.normal(0, 0.05, block) * (0.1 + env), t)
        m.frame(t)
        events += m.events()
    inh = [e for e in events if e.address == "/mic/breath/in"]
    assert abs(inh[-1].args[0] - 6.0) < 0.6
