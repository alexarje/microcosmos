import numpy as np
from microcosmos_hub.config import Config
from microcosmos_hub.calibration import Calibration
from microcosmos_hub.pipeline import Pipeline
from microcosmos_hub.types import Sample

def test_pipeline_builds_extractors_and_frames():
    p = Pipeline(Config(), Calibration.empty())
    p.push(Sample("arm_L", "emg", 0.02, np.zeros((40, 8)), 2000.0))
    p.push(Sample("arm_L", "imu", 0.02, np.array([[1, 0, 0, 0, 0, 0, 1.0]]), 50.0))
    p.push(Sample("head", "accgyro", 0.02, np.zeros((1, 6)), 52.0))
    p.push(Sample("mic", "audio", 0.02, np.zeros((960, 1)), 48000.0))
    names, values, events, changed = p.tick(0.02, {"arm_L": True, "head": True, "mic": True}, {"/hub/scene/progress": 0.1})
    assert changed and names == sorted(names)
    d = dict(zip(names, values))
    for k in ("/arm/L/emg/env/0", "/arm/L/imu/qom/fast", "/head/imu/tilt/pitch", "/mic/level/fast",
              "/body/qom/fast", "/body/still", "/arms/asym", "/hub/scene/progress"):
        assert k in d
    assert all(0.0 <= v <= 1.0 for v in values)
    names2, _, _, changed2 = p.tick(0.04, {"arm_L": True, "head": True, "mic": True}, {"/hub/scene/progress": 0.1})
    assert not changed2 and names2 == names

def test_dead_sensor_features_decay():
    p = Pipeline(Config(), Calibration.empty())
    p.push(Sample("arm_L", "imu", 0.02, np.array([[1, 0, 0, 0, 0, 0, 1.0]]), 50.0))
    names, v1, _, _ = p.tick(0.02, {"arm_L": True}, {})
    tilt = dict(zip(names, v1))["/arm/L/imu/tilt/pitch"]
    assert tilt > 0.4
    for i in range(1, 200):
        names, v, _, _ = p.tick(0.02 + i * 0.02, {"arm_L": False}, {})
    assert dict(zip(names, v))["/arm/L/imu/tilt/pitch"] < 0.01
