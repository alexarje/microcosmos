from microcosmos_hub.features.fusion import BodyState, ArmPair

def test_stillness_hysteresis_and_time():
    b = BodyState(feature_rate=50)
    t = 0.0
    for _ in range(50 * 5):
        t += 0.02
        out = b.update(t, {"/arm/L/imu/qom/fast": 0.05, "/head/imu/qom/fast": 0.05})
    assert out["/body/still"] == 1.0
    assert 4.0 < b.still_seconds <= 5.0
    assert abs(out["/body/state"] - 0.0) < 1e-9
    for _ in range(50 * 5):
        t += 0.02
        out = b.update(t, {"/arm/L/imu/qom/fast": 0.9, "/head/imu/qom/fast": 0.9})
    assert out["/body/still"] == 0.0
    assert b.still_seconds == 0.0
    ev = b.events()
    assert ev and ev[-1].address == "/body/state/change"
    assert ev[0].args == ["swaying", "still"] or ev[-1].args[1] in ("adjusting", "swaying")

def test_tense_state():
    b = BodyState()
    for i in range(200):
        out = b.update(i * 0.02, {"/arm/L/imu/qom/fast": 0.5, "/arm/L/emg/total/mid": 0.9})
    assert abs(out["/body/state"] - 1.0) < 1e-9

def test_arm_pair_asym_and_coherence():
    a = ArmPair(feature_rate=50, window_s=2)
    import math
    for i in range(200):
        t = i * 0.02
        q = 0.5 + 0.4 * math.sin(2 * math.pi * 0.5 * t)
        out = a.update(t, {"/arm/L/imu/qom/mid": q, "/arm/R/imu/qom/mid": q,
                           "/arm/L/emg/total/mid": 0.8, "/arm/R/emg/total/mid": 0.2})
    assert out["/arms/coherence"] > 0.95
    assert abs(out["/arms/asym"] - 0.8) < 1e-6

def _settle(h, frame, alive=None, seconds=3.0, t0=0.0):
    out, t = None, t0
    for _ in range(int(50 * seconds)):
        t += 0.02
        out = h.update(t, frame, alive)
    return out, t

def test_arm_height_maps_mean_elevation_between_endpoints():
    from microcosmos_hub.features.fusion import ArmHeight
    h = ArmHeight(feature_rate=50)
    down, up = ArmHeight.DOWN, ArmHeight.UP
    out, t = _settle(h, {"/arm/L/imu/elevation": down, "/arm/R/imu/elevation": down})
    assert out["/body/arms/height"] < 0.01
    out, t = _settle(h, {"/arm/L/imu/elevation": up, "/arm/R/imu/elevation": up}, t0=t)
    assert out["/body/arms/height"] > 0.99
    # the mean of the two arms: one up, one down is half way
    out, t = _settle(h, {"/arm/L/imu/elevation": up, "/arm/R/imu/elevation": down}, t0=t)
    assert abs(out["/body/arms/height"] - 0.5) < 0.01
    # overhead clamps at 1
    out, t = _settle(h, {"/arm/L/imu/elevation": 1.0, "/arm/R/imu/elevation": 1.0}, t0=t)
    assert out["/body/arms/height"] > 0.99

def test_arm_height_is_smoothed_over_about_half_a_second():
    from microcosmos_hub.features.fusion import ArmHeight
    h = ArmHeight(feature_rate=50)
    _, t = _settle(h, {"/arm/L/imu/elevation": 0.1, "/arm/R/imu/elevation": 0.1})
    up = {"/arm/L/imu/elevation": 0.45, "/arm/R/imu/elevation": 0.45}
    out, t = _settle(h, up, seconds=0.1, t0=t)
    assert out["/body/arms/height"] < 0.3
    out, t = _settle(h, up, seconds=0.4, t0=t)
    assert 0.5 < out["/body/arms/height"] < 0.8
    out, t = _settle(h, up, seconds=2.0, t0=t)
    assert out["/body/arms/height"] > 0.95

def test_arm_height_endpoints_from_calibration_and_dead_band():
    from microcosmos_hub.calibration import Calibration
    from microcosmos_hub.features.fusion import ArmHeight
    cal = Calibration(rest={"/body/arms/height": 0.2}, max={"/body/arms/height": 0.6})
    h = ArmHeight(feature_rate=50, calibration=cal)
    out, t = _settle(h, {"/arm/L/imu/elevation": 0.4, "/arm/R/imu/elevation": 0.4})
    assert abs(out["/body/arms/height"] - 0.5) < 0.01
    # a dead left band is left out of the mean instead of pulling it down
    out, t = _settle(h, {"/arm/L/imu/elevation": 0.0, "/arm/R/imu/elevation": 0.6}, {"arm_L": False, "arm_R": True}, t0=t)
    assert out["/body/arms/height"] > 0.99
    # no band at all: the last height is held, and no height before any band
    held = h.update(t + 0.02, {}, {})["/body/arms/height"]
    assert held == out["/body/arms/height"]
    assert ArmHeight().update(0.0, {}) == {}

def test_calibration_routine_does_not_learn_arm_height():
    from microcosmos_hub.calibration import CalibrationRoutine
    r = CalibrationRoutine([("rest", 1.0), ("sway", 1.0)])
    r.start(0.0)
    for i in range(100):
        r.observe(i * 0.02, {"/body/arms/height": 0.1 + i * 0.001, "/body/qom/fast": i * 0.01})
    cal = r.result()
    assert "/body/arms/height" not in cal.rest and "/body/arms/height" not in cal.max
    assert "/body/qom/fast" in cal.rest


def test_arm_height_flip_and_degenerate_endpoints():
    from microcosmos_hub.features.fusion import ArmHeight
    class Cal:
        rest = {"/body/arms/height": 0.41}; max = {"/body/arms/height": 0.412}
    a = ArmHeight(feature_rate=50, calibration=Cal(), tau=0.001)
    frame = {"/arm/L/imu/elevation": 0.45, "/arm/R/imu/elevation": 0.45}
    for _ in range(50): v = a.update(0, frame)["/body/arms/height"]
    assert v > 0.95          # nearly equal endpoints fall back to the defaults 0.1 and 0.45
    a.flip = True
    for _ in range(200): v = a.update(0, frame)["/body/arms/height"]
    assert v < 0.05
