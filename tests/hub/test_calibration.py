import numpy as np
from microcosmos_hub.calibration import Calibration, CalibrationRoutine
from microcosmos_hub.features.cam import CamFeatures
from microcosmos_hub.features.emg import EmgFeatures

def test_normalize_identity_without_entry():
    c = Calibration.empty()
    assert c.normalize("/x", 0.3) == 0.3
    assert c.normalize("/x", 2.0) == 1.0

def test_normalize_with_rest_and_max():
    c = Calibration(rest={"/x": 1.0}, max={"/x": 3.0})
    assert abs(c.normalize("/x", 2.0) - 0.5) < 1e-9
    assert c.normalize("/x", 0.0) == 0.0

def test_roundtrip(tmp_path):
    c = Calibration(rest={"/x": 1.0}, max={"/x": 3.0}, trigger_threshold=0.7)
    p = tmp_path / "cal.yaml"
    c.save(p)
    d = Calibration.load(p)
    assert d.rest == c.rest and d.max == c.max and d.trigger_threshold == 0.7

def test_routine_phases_and_result():
    r = CalibrationRoutine([("rest", 1.0), ("clench_L", 1.0), ("trigger", 1.0)])
    r.start(0.0)
    assert r.phase(0.5) == "rest"
    for i in range(50):
        r.observe(0.01 * i, {"/arm/L/emg/total/fast": 0.1, "/arm/R/emg/total/fast": 0.1})
    assert r.phase(1.5) == "clench_L"
    for i in range(50):
        r.observe(1.0 + 0.01 * i, {"/arm/L/emg/total/fast": 0.9, "/arm/R/emg/total/fast": 0.1})
    assert r.phase(2.5) == "trigger"
    for i in range(50):
        r.observe(2.0 + 0.01 * i, {"/arm/L/emg/total/fast": 0.8, "/arm/R/emg/total/fast": 0.8})
    assert r.phase(3.5) is None
    c = r.result()
    assert abs(c.rest["/arm/L/emg/total/fast"] - 0.1) < 1e-6
    assert abs(c.max["/arm/L/emg/total/fast"] - 0.9) < 1e-6
    assert 0.5 < c.trigger_threshold < 0.7

# --- re-calibrating with a calibration already in force ----------------------
# The extractors share one Calibration with the hub. If a routine runs while
# that object still holds yesterday's scale, it observes already-normalised
# frames and writes rest/max in normalised units, so the next session maps a
# real clench to a fraction of full scale. `Calibration.raw` suspends the
# normalisation for the duration of the routine.

RAW_REST, RAW_CLENCH = 0.01, 0.3
ROUTINE_PHASES = [("rest", 1.0), ("sway", 0.5), ("clench_L", 0.5), ("clench_R", 0.5), ("trigger", 1.0)]

def _levels(phase):
    if phase == "clench_L":
        return RAW_CLENCH, RAW_REST
    if phase == "clench_R":
        return RAW_REST, RAW_CLENCH
    if phase == "trigger":
        return RAW_CLENCH, RAW_CLENCH
    return RAW_REST, RAW_REST

def _run_routine(extractors, rng):
    """Drive a routine from raw EMG envelopes through the shared Calibration."""
    r = CalibrationRoutine(ROUTINE_PHASES)
    r.start(0.0)
    t, total = 0.0, sum(d for _, d in ROUTINE_PHASES)
    while t < total - 1e-9:
        ph = r.phase(t)
        if ph is None:
            break
        levels = dict(zip("LR", _levels(ph)))
        frame = {}
        for side, ex in extractors.items():
            ex.env = np.full(8, levels[side]) + rng.normal(0, 1e-4, 8)
            frame.update(ex.frame(t))
        r.observe(t, frame)
        t += 0.02
    return r.result()

def _apply(cal, result):
    """What App._finish_calibration does to the in-force calibration."""
    cal.raw = False
    cal.rest, cal.max = result.rest, result.max

def test_recalibration_does_not_corrupt_the_scale():
    cal = Calibration.empty()
    ex = {s: EmgFeatures(s, fs=2000, feature_rate=50, calibration=cal) for s in ("L", "R")}
    rng = np.random.default_rng(0)
    addr = "/arm/L/emg/env/0"

    cal.raw = True                       # App.start_calibration
    _apply(cal, _run_routine(ex, rng))   # App._finish_calibration
    assert cal.normalize(addr, RAW_CLENCH) > 0.95
    assert cal.normalize(addr, RAW_REST) < 0.05

    cal.raw = True                       # day two, with day one's file in force
    second = _run_routine(ex, rng)
    assert abs(second.max[addr] - RAW_CLENCH) < 0.02   # learned in raw units, not 1.0
    _apply(cal, second)
    assert cal.normalize(addr, RAW_CLENCH) > 0.95
    assert cal.normalize(addr, RAW_REST) < 0.05

def test_raw_mode_passes_values_through_unclamped():
    cal = Calibration(rest={"/x": 1.0}, max={"/x": 3.0}, raw=True)
    assert cal.normalize("/x", 7.5) == 7.5
    assert cal.normalize("/x", -0.5) == -0.5

def test_cam_features_survive_raw_mode():
    cal = Calibration(rest={"/cam/qom/fast": 0.0}, max={"/cam/qom/fast": 0.2})
    cam = CamFeatures(width=4, height=4, feature_rate=50, calibration=cal)
    cam.motion = 0.2
    for i in range(80):
        f = cam.frame(0.02 * i)
    assert f["/cam/qom/fast"] > 0.9          # normalised against the loaded max
    cal.raw = True
    cam2 = CamFeatures(width=4, height=4, feature_rate=50, calibration=cal)
    cam2.motion = 0.2
    for i in range(80):
        g = cam2.frame(0.02 * i)
    assert 0.15 < g["/cam/qom/fast"] < 0.25  # raw units reach the routine

def test_sway_phase_is_a_max_source():
    """The QoM features need a phase where the body actually moves."""
    from microcosmos_hub.app import PHASES
    assert [n for n, _ in PHASES] == ["rest", "sway", "clench_L", "clench_R", "trigger"]
    r = CalibrationRoutine([("rest", 1.0), ("sway", 1.0)])
    r.start(0.0)
    for i in range(50):
        r.observe(0.01 * i, {"/body/qom/mid": 0.02})
    for i in range(50):
        r.observe(1.0 + 0.01 * i, {"/body/qom/mid": 0.4})
    c = r.result()
    assert abs(c.rest["/body/qom/mid"] - 0.02) < 1e-9
    assert abs(c.max["/body/qom/mid"] - 0.4) < 1e-9


def test_progress_counts_down_and_names_the_next_phase():
    from microcosmos_hub.calibration import CalibrationRoutine
    r = CalibrationRoutine([("rest", 30.0), ("sway", 10.0)])
    assert r.progress(0.0) is None
    r.start(100.0)
    name, left, nxt = r.progress(105.0)
    assert (name, nxt) == ("rest", "sway") and abs(left - 25.0) < 1e-9
    name, left, nxt = r.progress(138.0)
    assert (name, nxt) == ("sway", None) and abs(left - 2.0) < 1e-9
    assert r.progress(141.0) is None


def test_a_motion_maximum_without_range_is_dropped(tmp_path):
    import yaml
    from microcosmos_hub.calibration import Calibration
    f = tmp_path / "c.yaml"
    f.write_text(yaml.safe_dump({"rest": {"/cam/qom/fast": 0.00054, "/arm/L/emg/total/fast": 2e-6},
                                 "max": {"/cam/qom/fast": 0.000557, "/arm/L/emg/total/fast": 2.3e-5}}))
    c = Calibration.load(f)
    assert "/cam/qom/fast" not in c.max            # no range: default scale
    assert "/arm/L/emg/total/fast" in c.max        # a real clench is kept
