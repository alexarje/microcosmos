import time
from microcosmos_hub.synth import make_session
from microcosmos_hub.sensors.replay import ReplaySensor

def test_replay_emits_in_order_at_speed(tmp_path):
    d = make_session(tmp_path / "syn", duration=2.0)
    got = []
    s = ReplaySensor(d, speed=4.0, streams=[("arm_L", "imu"), ("arm_L", "emg")])
    s.start(got.append)
    t0 = time.monotonic()
    while s.running and time.monotonic() - t0 < 5:
        time.sleep(0.05)
    s.stop()
    assert len(got) > 20
    assert all(b.t >= a.t for a, b in zip(got, got[1:]))
    assert {g.stream for g in got} == {"imu", "emg"}
    assert time.monotonic() - t0 < 2.0
