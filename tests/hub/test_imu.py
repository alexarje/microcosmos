import numpy as np
from microcosmos_hub.features.imu import ImuFeatures
from microcosmos_hub.calibration import Calibration

def _sifi_rows(n, fs, t0, amp=0.0, f=1.0):
    t = t0 + np.arange(n) / fs
    a = np.zeros((n, 7))
    a[:, 0] = 1.0                      # qw
    a[:, 6] = 1.0 + amp * np.sin(2 * np.pi * f * t)  # az with sway
    return a

def test_qom_rises_with_sway_and_spike_fires():
    fs = 50
    cal = Calibration(rest={"/arm/L/imu/qom/fast": 0.0}, max={"/arm/L/imu/qom/fast": 0.02})
    imu = ImuFeatures("/arm/L/imu", fs=fs, calibration=cal)
    t = 0.0
    # The 0.2 Hz highpass feeding the velocity integrator sees a step at t=0
    # (az jumps from the filter's zero initial state to the constant 1.0
    # "gravity" reading), and the leaky integrator (0.999/sample) only bleeds
    # that transient off over ~20s. Settle it here before measuring "quiet",
    # the way a real rig would discard its first seconds after power-on.
    for i in range(500):
        t += 1 / fs
        imu.push(_sifi_rows(1, fs, t), t)
        imu.frame(t)
    quiet = None
    for i in range(300):
        t += 1 / fs
        imu.push(_sifi_rows(1, fs, t), t)
        quiet = imu.frame(t)
    assert quiet["/arm/L/imu/qom/fast"] < 0.05
    for i in range(300):
        t += 1 / fs
        imu.push(_sifi_rows(1, fs, t, amp=0.2, f=1.0), t)
        loud = imu.frame(t)
    assert loud["/arm/L/imu/qom/fast"] > 0.3
    imu.events()
    for i in range(3):
        t += 1 / fs
        r = _sifi_rows(1, fs, t); r[:, 6] += 5.0
        imu.push(r, t)
        imu.frame(t)
    assert any(e.address == "/arm/L/imu/spike" for e in imu.events())

def test_tilt_from_quaternion():
    imu = ImuFeatures("/head/imu", fs=50)
    q = np.zeros((1, 7)); q[0, 0] = 1.0; q[0, 6] = 1.0
    imu.push(q, 0.02)
    f = imu.frame(0.02)
    assert abs(f["/head/imu/tilt/pitch"] - 0.5) < 0.02
    assert abs(f["/head/imu/tilt/roll"] - 0.5) < 0.02
    assert abs(f["/head/imu/yaw"] - 0.5) < 0.02
    # 90 degree yaw: q = (cos45, 0, 0, sin45)
    q[0, 0], q[0, 3] = np.cos(np.pi/4), np.sin(np.pi/4)
    imu.push(q, 0.04)
    assert abs(imu.frame(0.04)["/head/imu/yaw"] - 0.75) < 0.02

def test_accgyro_layout_tilt():
    imu = ImuFeatures("/head/imu", fs=52, layout="accgyro")
    a = np.zeros((10, 6)); a[:, 2] = 1.0
    imu.push(a, 0.2)
    f = imu.frame(0.2)
    assert abs(f["/head/imu/tilt/pitch"] - 0.5) < 0.05
    assert abs(f["/head/imu/tilt/roll"] - 0.5) < 0.05
