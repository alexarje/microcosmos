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

def _band(acc_dir, n=200):
    """IMU rows in the SiFi layout with gravity along acc_dir (9.81 m/s2)."""
    x = np.zeros((n, 7), np.float32)
    x[:, 0] = 1.0
    d = np.asarray(acc_dir, float); d = d / np.linalg.norm(d)
    x[:, 4:7] = 9.81 * d
    return x

def test_forearm_elevation_down_horizontal_up():
    from microcosmos_hub.features.imu import ImuFeatures
    for sign in (-1.0, 1.0):
        f = ImuFeatures("/arm/L/imu", fs=100, down_sign=sign)
        cases = [((0, sign, 0), 0.0), ((1, 0, 0), 0.5), ((0, 0, 1), 0.5), ((0, -sign, 0), 1.0)]
        for i, (d, want) in enumerate(cases):
            f.push(_band(d), float(i))
            assert abs(f.frame(float(i))["/arm/L/imu/elevation"] - want) < 0.02, (sign, d)
    assert "/head/imu/elevation" not in ImuFeatures("/head/imu", fs=100).frame(0.0)
