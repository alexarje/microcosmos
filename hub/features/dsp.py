from __future__ import annotations
import numpy as np
from scipy import signal

def clamp01(x):
    return float(min(1.0, max(0.0, x)))

class OnePole:
    """Exponential smoother with time constant tau seconds. Streaming, keeps state.

    State is tracked separately for the 1-D (`self.value`) and multi-channel
    (`self._state`) input shapes, so a single instance must always be fed the
    same input shape (either always (n,) or always (n, c)); mixing shapes
    across calls does not share state between the two code paths.
    """
    def __init__(self, fs: float, tau: float, initial=0.0):
        self.a = float(np.exp(-1.0 / (fs * max(tau, 1e-6))))
        self.value = initial
        self._state = None
    def process(self, x):
        x = np.asarray(x, dtype=float)
        if x.ndim == 1:
            y = np.empty_like(x)
            s = self.value if np.isscalar(self.value) else float(self.value)
            a, b = self.a, 1 - self.a
            for i in range(len(x)):
                s = a * s + b * x[i]
                y[i] = s
            self.value = s
            return y
        n, c = x.shape
        if self._state is None or len(self._state) != c:
            self._state = np.zeros(c)
        y = np.empty_like(x)
        a, b = self.a, 1 - self.a
        s = self._state
        for i in range(n):
            s = a * s + b * x[i]
            y[i] = s
        self._state = s
        self.value = s
        return y

class SosFilter:
    def __init__(self, sos, n_channels: int = 1):
        self.sos = sos
        self.n = n_channels
        zi = signal.sosfilt_zi(sos)  # (n_sections, 2)
        self.zi = np.repeat(zi[:, :, None], n_channels, axis=2) * 0.0
    def prime(self, x0):
        """Set filter state so a constant input of x0 yields its steady-state
        output from the first sample, instead of ringing through a step
        response from a zero initial state."""
        x0 = np.asarray(x0, dtype=float).reshape(1, 1, -1)
        self.zi = signal.sosfilt_zi(self.sos)[:, :, None] * x0
    def process(self, x):
        x = np.asarray(x, dtype=float)
        squeeze = x.ndim == 1
        if squeeze:
            x = x[:, None]
        y, self.zi = signal.sosfilt(self.sos, x, axis=0, zi=self.zi)
        return y[:, 0] if squeeze else y

def lowpass_sos(fs, fc, order=2):
    return signal.butter(order, fc, btype="low", fs=fs, output="sos")

def highpass_sos(fs, fc, order=2):
    return signal.butter(order, fc, btype="high", fs=fs, output="sos")

def bandpass_sos(fs, lo, hi, order=2):
    return signal.butter(order, [lo, hi], btype="band", fs=fs, output="sos")

class Hysteresis:
    def __init__(self, on: float, off: float, initial: bool = False):
        self.on, self.off, self.state = on, off, initial
    def update(self, x: float) -> bool:
        if self.state and x < self.off:
            self.state = False
        elif not self.state and x > self.on:
            self.state = True
        return self.state

class Ladder:
    """fast/mid/slow smoothing of one scalar at the feature rate."""
    def __init__(self, fs: float, fast=0.1, mid=2.0, slow=30.0):
        self.f, self.m, self.s = OnePole(fs, fast), OnePole(fs, mid), OnePole(fs, slow)
    def process(self, x: float):
        v = np.array([x])
        return float(self.f.process(v)[0]), float(self.m.process(v)[0]), float(self.s.process(v)[0])

class RunningBaseline:
    """Normalises x against a running mean and std: 0.5 is baseline, +-2 std spans 0 to 1."""
    def __init__(self, fs: float, tau: float):
        self.mean = OnePole(fs, tau)
        self.var = OnePole(fs, tau, initial=1e-6)
        self.n = 0
    def update(self, x: float) -> float:
        self.n += 1
        m = float(self.mean.process(np.array([x]))[0])
        v = float(self.var.process(np.array([(x - m) ** 2]))[0])
        std = max(np.sqrt(v), 1e-6)
        return clamp01((x - m) / (4 * std) + 0.5)
