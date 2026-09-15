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
