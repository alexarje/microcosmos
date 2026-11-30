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

def test_replay_stop_is_responsive_during_long_gap(tmp_path):
    d = make_session(tmp_path / "syn2", duration=2.0)
    got = []
    # arm_L/imu samples are ~0.02 s apart in synthetic time (iter_samples's
    # default chunk_s=0.02 at 50 Hz gives 1-sample chunks); at speed=0.01
    # that stretches to ~2 s real-time gaps, so a naive single sleep(delay)
    # would sleep for roughly a second or two past stop() being called.
    s = ReplaySensor(d, speed=0.01, streams=[("arm_L", "imu")])
    s.start(got.append)
    time.sleep(0.2)
    t0 = time.monotonic()
    s.stop()
    elapsed = time.monotonic() - t0
    assert elapsed < 0.5
    assert s.running is False

def test_replay_plays_a_session_recorded_on_the_monotonic_clock(tmp_path):
    import numpy as np, json
    d = make_session(tmp_path / "syn3", duration=2.0)
    for j in (d / "streams").glob("*.json"):           # a live session's times start far from zero
        c = json.loads(j.read_text())["channels"] + 1
        f = j.with_suffix(".f32"); x = np.fromfile(f, np.float32).reshape(-1, c)
        x[:, 0] += 300000.0; x.tofile(f)
    got = []
    s = ReplaySensor(d, speed=4.0, streams=[("arm_L", "imu")])
    s.start(got.append)
    t0 = time.monotonic()
    while s.running and time.monotonic() - t0 < 3:
        time.sleep(0.05)
    s.stop()
    assert len(got) > 20
