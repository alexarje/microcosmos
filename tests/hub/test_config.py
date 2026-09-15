from pathlib import Path
from microcosmos_hub.config import load, Config
from microcosmos_hub.types import Sample, Event
import numpy as np

ROOT = Path(__file__).resolve().parents[2]

def test_load_default_config():
    cfg = load(ROOT / "config" / "config.yaml")
    assert isinstance(cfg, Config)
    assert cfg.osc.sc_port == 57120
    assert cfg.osc.hub_port == 57130
    assert cfg.feature_rate == 50
    assert "arm_L" in cfg.sensors

def test_sample_and_event():
    s = Sample(sensor="arm_L", stream="emg", t=1.0, data=np.zeros((4, 8)), rate=2000.0)
    assert s.data.shape == (4, 8)
    e = Event(address="/arm/L/emg/onset", t=1.0, args=[3, 0.5])
    assert e.args[0] == 3
