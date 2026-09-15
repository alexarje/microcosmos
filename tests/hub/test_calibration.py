from microcosmos_hub.calibration import Calibration, CalibrationRoutine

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
