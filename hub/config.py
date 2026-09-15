from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
import yaml

@dataclass
class OscConfig:
    sc_host: str = "127.0.0.1"
    sc_port: int = 57120
    hub_port: int = 57130

@dataclass
class ControlConfig:
    http_port: int = 8765
    ws_port: int = 8766

@dataclass
class Config:
    feature_rate: int = 50
    osc: OscConfig = field(default_factory=OscConfig)
    control: ControlConfig = field(default_factory=ControlConfig)
    recordings_dir: str = "recordings"
    calibration_dir: str = "calibration"
    setlist: str = "setlists/default.yaml"
    sensors: dict = field(default_factory=dict)
    root: Path = field(default_factory=Path.cwd)

def load(path: str | Path) -> Config:
    path = Path(path)
    raw = yaml.safe_load(path.read_text()) or {}
    return Config(
        feature_rate=int(raw.get("feature_rate", 50)),
        osc=OscConfig(**raw.get("osc", {})),
        control=ControlConfig(**raw.get("control", {})),
        recordings_dir=raw.get("recordings_dir", "recordings"),
        calibration_dir=raw.get("calibration_dir", "calibration"),
        setlist=raw.get("setlist", "setlists/default.yaml"),
        sensors=dict(raw.get("sensors", {})),
        root=path.resolve().parent.parent,
    )
