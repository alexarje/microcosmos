import numpy as np
from microcosmos_hub.features.dsp import (OnePole, SosFilter, lowpass_sos, highpass_sos,
    bandpass_sos, Hysteresis, Ladder, RunningBaseline, clamp01)

def test_onepole_settles_to_step():
    p = OnePole(fs=100, tau=0.1)
    y = p.process(np.ones(200))
    assert 0.98 < y[-1] <= 1.0
    assert y[5] < y[50]

def test_onepole_multichannel_keeps_state():
    p = OnePole(fs=100, tau=0.1)
    a = p.process(np.ones((50, 2)))
    b = p.process(np.ones((50, 2)))
    assert b[0, 0] > a[0, 0]
    assert b.shape == (50, 2)

def test_lowpass_removes_high_frequency():
    fs = 1000
    t = np.arange(fs) / fs
    x = np.sin(2*np.pi*2*t) + np.sin(2*np.pi*200*t)
    f = SosFilter(lowpass_sos(fs, 10), 1)
    y = f.process(x)
    tail = y[fs//2:]
    # A causal (streaming) 2nd-order Butterworth lowpass at fc=10Hz introduces
    # ~16 deg of phase lag at 2Hz, which alone produces a peak sample deviation
    # of ~0.29 against an unshifted reference sine (2*sin(phase/2)). That is a
    # correct property of a causal filter, not a bug in the filter, so the
    # tolerance is set above that steady-state phase artifact rather than 0.15.
    assert np.abs(tail - np.sin(2*np.pi*2*t[fs//2:])).max() < 0.3

def test_highpass_removes_dc():
    fs = 100
    f = SosFilter(highpass_sos(fs, 0.5), 1)
    y = f.process(np.ones(fs*20))
    assert abs(y[-1]) < 0.01

def test_prime_avoids_step_transient():
    fs = 100
    f = SosFilter(highpass_sos(fs, 0.5), 1)
    f.prime(1.0)
    y = f.process(np.ones(5))
    assert np.abs(y).max() < 1e-6

def test_bandpass_passes_band():
    fs = 100
    t = np.arange(fs*20) / fs
    x = np.sin(2*np.pi*1*t)
    y = SosFilter(bandpass_sos(fs, 0.2, 5), 1).process(x)
    assert np.abs(y[-fs*5:]).max() > 0.8

def test_hysteresis():
    h = Hysteresis(on=0.6, off=0.4)
    assert h.update(0.5) is False
    assert h.update(0.7) is True
    assert h.update(0.5) is True
    assert h.update(0.3) is False

def test_ladder_orders_time_scales():
    l = Ladder(fs=50)
    for _ in range(50):
        f, m, s = l.process(1.0)
    assert f > m > s

def test_running_baseline_centres():
    rb = RunningBaseline(fs=50, tau=2.0)
    rng = np.random.default_rng(0)
    for _ in range(50*20):
        v = rb.update(5.0 + rng.normal())
    assert 0.2 < v < 0.8

def test_clamp01():
    assert clamp01(-1) == 0 and clamp01(2) == 1 and clamp01(0.3) == 0.3
