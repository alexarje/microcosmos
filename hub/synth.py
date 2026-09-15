from __future__ import annotations
from pathlib import Path
import numpy as np
from .log import SessionWriter
from .types import Sample

def _emit(w, sensor, stream, rate, data, chunk):
    for i in range(0, len(data), chunk):
        block = data[i:i + chunk]
        t = (i + len(block) - 1) / rate
        w.write_sample(Sample(sensor, stream, t, block, rate))

def make_session(directory, duration: float = 30.0, seed: int = 0) -> Path:
    rng = np.random.default_rng(seed)
    d = Path(directory)
    w = SessionWriter(d)
    w.write_meta({"synthetic": True, "duration": duration, "seed": seed})
    # EMG 2000 Hz, 8 channels, microvolt-scale noise with bursts on the left arm, channel 3, every 5 s
    fs = 2000; n = int(fs * duration); t = np.arange(n) / fs
    for side in ("L", "R"):
        emg = rng.normal(0, 5e-6, (n, 8))
        if side == "L":
            burst = ((t % 5.0) > 2.0) & ((t % 5.0) < 2.6)
            emg[burst, 3] += rng.normal(0, 3e-4, burst.sum())
        _emit(w, f"arm_{side}", "emg", fs, emg.astype(np.float32), 40)
        # IMU 50 Hz: quaternion near identity with slow yaw wobble, accel gravity plus sway, spike at 12 s
        fi = 50; ni = int(fi * duration); ti = np.arange(ni) / fi
        yaw = 0.2 * np.sin(2 * np.pi * 0.05 * ti)
        imu = np.zeros((ni, 7), np.float32)
        imu[:, 0] = np.cos(yaw / 2); imu[:, 3] = np.sin(yaw / 2)
        imu[:, 4] = 0.02 * np.sin(2 * np.pi * 0.3 * ti) + rng.normal(0, 0.002, ni)
        imu[:, 5] = 0.015 * np.sin(2 * np.pi * 0.25 * ti + 1) + rng.normal(0, 0.002, ni)
        imu[:, 6] = 1.0 + rng.normal(0, 0.002, ni)
        spike = (ti > 12.0) & (ti < 12.2)
        imu[spike, 4] += 0.8
        _emit(w, f"arm_{side}", "imu", fi, imu, 1)
    # Head accgyro 52 Hz (ax ay az gx gy gz)
    fh = 52; nh = int(fh * duration); th = np.arange(nh) / fh
    acc = np.zeros((nh, 6), np.float32)
    acc[:, 0] = 0.01 * np.sin(2 * np.pi * 0.2 * th) + rng.normal(0, 0.001, nh)
    acc[:, 2] = 1.0 + rng.normal(0, 0.001, nh)
    acc[:, 3:6] = rng.normal(0, 0.5, (nh, 3))
    _emit(w, "head", "accgyro", fh, acc, 1)
    # EEG 256 Hz: 4 channels of 10 Hz alpha plus pink-ish noise, in microvolts
    fe = 256; ne = int(fe * duration); te = np.arange(ne) / fe
    eeg = 20 * np.sin(2 * np.pi * 10 * te)[:, None] * np.array([1.0, 0.8, 0.8, 1.0]) + rng.normal(0, 10, (ne, 4))
    _emit(w, "head", "eeg", fe, eeg.astype(np.float32), 5)
    # Optics 64 Hz: 16 channels; IR channels (index 2,3,6,7) carry a 1.2 Hz pulse
    fo = 64; no = int(fo * duration); to = np.arange(no) / fo
    opt = 1000 + rng.normal(0, 1, (no, 16))
    pulse = 20 * np.sin(2 * np.pi * 1.2 * to)
    for i in (2, 3, 6, 7):
        opt[:, i] += pulse
    _emit(w, "head", "optics", fo, opt.astype(np.float32), 1)
    # Audio 48 kHz: noise breathing at 0.25 Hz
    fa = 48000; na = int(fa * duration); ta = np.arange(na) / fa
    audio = rng.normal(0, 0.05, na) * (0.2 + 0.8 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.25 * ta)))
    _emit(w, "mic", "audio", fa, audio.astype(np.float32)[:, None], 960)
    # Camera 10 Hz: 60x80 grayscale with a slowly moving blob
    fc = 10; nc = int(fc * duration)
    yy, xx = np.mgrid[0:60, 0:80]
    frames = np.zeros((nc, 60 * 80), np.float32)
    for i in range(nc):
        cx = 40 + 5 * np.sin(2 * np.pi * 0.1 * i / fc); cy = 30
        frames[i] = (np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / 50.0) * 200).ravel()
    _emit(w, "cam", "frame", fc, frames, 1)
    w.close()
    return d
