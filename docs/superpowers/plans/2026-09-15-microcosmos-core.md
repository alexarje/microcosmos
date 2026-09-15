# Microcosmos Core Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A working hub (Python) and sound engine (SuperCollider) that turn two SiFiBand armbands, a Muse S Athena, a webcam and a microphone into a feature bus, and play a set list of scenes on stereo or a six-driver hemisphere.

**Architecture:** A Python hub reads sensors (LSL, UDP JSON, OpenCV, sounddevice, or a replayed session), computes normalised features at 50 Hz, broadcasts them over OSC as one `/features/values` message plus discrete events, logs everything, runs the set list, and serves a control page. SuperCollider receives the bus into control buses, runs one Scene at a time built from Layers, and renders through a Radiator (Hemisphere or Stereo). The two halves share only the OSC contract defined in Task 3.

**Tech Stack:** Python 3.12 in `.venv` (numpy, scipy, pylsl, python-osc, websockets, pyyaml, sounddevice, opencv, mediapipe optional, pytest), SuperCollider 3.13 (sclang + scsynth, sc3-plugins optional), sifibridge 2.0.0 in `tools/`, OpenMuse in `.venv`.

**Spec:** `docs/superpowers/specs/2026-09-15-microcosmos-design.md`

## Global Constraints

- Python is always `.venv/bin/python`; tests run with `.venv/bin/python -m pytest -q`.
- The Python package is `microcosmos_hub`, located in `hub/`. Import as `from microcosmos_hub...`.
- Every continuous feature is a float in 0 to 1. Events carry a timestamp and a list of args.
- Feature rate is 50 Hz. Language-side simulations in SuperCollider run at 20 Hz.
- OSC ports: hub to SC 57120 (`/features/names`, `/features/values`, events, `/scene/*`); SC to hub 57130 (`/sc/heartbeat`, `/state/*`). Control HTTP 8765, WebSocket 8766. All in `config/config.yaml`.
- Never name a module `logging.py`; the session log module is `hub/log.py`.
- The feature address list is stable within a session. Names are sent on start, on change, and every 5 s.
- Commit after every task with a message in the form `feat(hub): ...` or `feat(sc): ...`, ending with the line `Co-Authored-By: Claude Fable 5.1 <noreply@anthropic.com>`.
- SuperCollider tasks: if `sclang` is not on PATH, write the code, run `sc/test/syntax_check.sh` if available, and record in the commit message that the code is untested.

---

## File structure

```
pyproject.toml                    package metadata, pytest config
config/config.yaml                hub configuration
config/sc.json                    SuperCollider configuration
config/speaker-hemisphere.json    driver geometry
hub/__init__.py
hub/__main__.py                   CLI: run, replay, calibrate, synth
hub/config.py                     Config dataclass, load()
hub/types.py                      Sample, Event
hub/bus.py                        OscBus
hub/calibration.py                Calibration, CalibrationRoutine
hub/log.py                        SessionWriter, SessionReader
hub/synth.py                      synthetic session generator
hub/pipeline.py                   Pipeline: samples in, frames and events out
hub/setlist.py                    SetList, SceneRunner, ClenchTrigger
hub/ghost.py                      GhostSource
hub/app.py                        App: wires everything, main loop
hub/features/dsp.py               OnePole, SosFilter, Hysteresis, Ladder, RunningBaseline
hub/features/emg.py               EmgFeatures
hub/features/imu.py               ImuFeatures
hub/features/mic.py               MicFeatures
hub/features/cam.py               CamFeatures
hub/features/eeg.py               EegFeatures
hub/features/optics.py            OpticsFeatures (fNIRS and PPG)
hub/features/fusion.py            BodyState, ArmPair
hub/sensors/base.py               Sensor
hub/sensors/replay.py             ReplaySensor
hub/sensors/sifi.py               SifiUdpSensor, SifiLslSensor
hub/sensors/muse.py               MuseLslSensor
hub/sensors/camera.py             CameraSensor
hub/sensors/mic.py                MicSensor
hub/control/server.py             ControlServer
hub/control/static/index.html     control page
tests/hub/...                     one test file per module
sc/run.sh                         starts sclang with the repo class path
sc/microcosmos.scd                boot file
sc/lib/FeatureBus.sc
sc/lib/Radiator.sc                Radiator, Hemisphere, Stereo
sc/lib/Layer.sc                   Layer and mapper SynthDefs
sc/lib/Layers.sc                  PartialBank, ModalBody, WaveguideString, PendulumChain, Automaton, Ecosystem
sc/lib/Scene.sc                   Scene, SceneLoader
sc/scenes/*.scd                   one file per scene
sc/test/*.scd, sc/test/run.sh     sclang tests
setlists/default.yaml
spikes/                           hardware spike scripts and instructions
README.md
```

---

### Task 1: Package skeleton, configuration, types

**Files:**
- Create: `pyproject.toml`, `hub/__init__.py`, `hub/config.py`, `hub/types.py`, `config/config.yaml`, `config/sc.json`, `config/speaker-hemisphere.json`
- Test: `tests/hub/test_config.py`

**Interfaces:**
- Produces: `microcosmos_hub.config.Config` (dataclass) and `load(path) -> Config`; `microcosmos_hub.types.Sample(sensor, stream, t, data, rate)`; `microcosmos_hub.types.Event(address, t, args)`.

- [ ] **Step 1: Write pyproject.toml**

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "microcosmos-hub"
version = "0.1.0"
description = "Sensor hub for the Microcosmos standstill performance environment"
requires-python = ">=3.12"
dependencies = ["numpy", "scipy", "pyyaml", "python-osc", "pylsl", "websockets", "sounddevice"]

[tool.setuptools]
packages = ["microcosmos_hub", "microcosmos_hub.features", "microcosmos_hub.sensors", "microcosmos_hub.control"]
package-dir = {"microcosmos_hub" = "hub", "microcosmos_hub.features" = "hub/features", "microcosmos_hub.sensors" = "hub/sensors", "microcosmos_hub.control" = "hub/control"}
include-package-data = true

[tool.setuptools.package-data]
"microcosmos_hub.control" = ["static/*"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

- [ ] **Step 2: Write the failing test**

`tests/hub/test_config.py`:
```python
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
```

- [ ] **Step 3: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/hub/test_config.py -q`
Expected: FAIL with `ModuleNotFoundError: microcosmos_hub`

- [ ] **Step 4: Write config files and modules**

`config/config.yaml`:
```yaml
feature_rate: 50
osc:
  sc_host: 127.0.0.1
  sc_port: 57120
  hub_port: 57130
control:
  http_port: 8765
  ws_port: 8766
recordings_dir: recordings
calibration_dir: calibration
setlist: setlists/default.yaml
sensors:
  arm_L: {type: sifi_udp, port: 8841}
  arm_R: {type: sifi_udp, port: 8842}
  head: {type: muse_lsl}
  cam: {type: camera, device: 0, width: 320, height: 240}
  mic: {type: mic, samplerate: 48000, blocksize: 960}
```

`config/sc.json`:
```json
{
  "device": null,
  "output": "stereo",
  "numOutputs": 2,
  "geometry": "config/speaker-hemisphere.json",
  "hubPort": 57130,
  "listenPort": 57120,
  "masterLevel": 0.7
}
```

`config/speaker-hemisphere.json` (six drivers: five around at 15 degrees elevation, one on top; azimuth in degrees clockwise from front, elevation in degrees; trim in dB):
```json
{
  "drivers": [
    {"az": 0,   "el": 15, "trim": 0},
    {"az": 72,  "el": 15, "trim": 0},
    {"az": 144, "el": 15, "trim": 0},
    {"az": 216, "el": 15, "trim": 0},
    {"az": 288, "el": 15, "trim": 0},
    {"az": 0,   "el": 90, "trim": 0}
  ]
}
```

`hub/__init__.py`: `__version__ = "0.1.0"`

`hub/types.py`:
```python
from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np

@dataclass
class Sample:
    """A chunk of samples from one stream of one sensor. data is (n_samples, n_channels)."""
    sensor: str
    stream: str
    t: float          # hub clock time of the last sample, seconds
    data: np.ndarray
    rate: float

@dataclass
class Event:
    address: str
    t: float
    args: list = field(default_factory=list)
```

`hub/config.py`:
```python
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
```

- [ ] **Step 5: Install package editable and run tests**

Run: `.venv/bin/pip install -q -e . && .venv/bin/python -m pytest tests/hub/test_config.py -q`
Expected: 2 passed

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml hub config tests
git commit -m "feat(hub): package skeleton, config and core types"
```

---

### Task 2: DSP primitives

**Files:**
- Create: `hub/features/__init__.py`, `hub/features/dsp.py`
- Test: `tests/hub/test_dsp.py`

**Interfaces:**
- Produces: `OnePole(fs, tau)` with `.process(x: np.ndarray) -> np.ndarray` (per-sample streaming, keeps state, x shape (n,) or (n,c)) and `.value` (last output); `SosFilter(sos, n_channels)` with `.process(x)`; helpers `lowpass_sos(fs, fc, order=2)`, `highpass_sos(fs, fc, order=2)`, `bandpass_sos(fs, lo, hi, order=2)`; `Hysteresis(on, off, initial=False)` with `.update(x) -> bool`; `Ladder(fs, fast=0.1, mid=2.0, slow=30.0)` with `.process(x_scalar) -> (fast, mid, slow)`; `RunningBaseline(fs, tau)` with `.update(x) -> float` returning x normalised to `(x - mean) / (2*std) + 0.5` clamped to 0 to 1; `clamp01(x)`.

- [ ] **Step 1: Write the failing tests**

`tests/hub/test_dsp.py`:
```python
import numpy as np
from microcosmos_hub.features.dsp import (OnePole, SosFilter, lowpass_sos, highpass_sos,
    bandpass_sos, Hysteresis, Ladder, RunningBaseline, clamp01)

def test_onepole_settles_to_step():
    p = OnePole(fs=100, tau=0.1)
    y = p.process(np.ones(200))
    assert 0.98 < y[-1] <= 1.0
    assert y[5] < y[50]

def test_onepole_multichannel_keeps_state():
    p = OnePole(fs=100, tau=0.1)
    a = p.process(np.ones((50, 2)))
    b = p.process(np.ones((50, 2)))
    assert b[0, 0] > a[0, 0]
    assert b.shape == (50, 2)

def test_lowpass_removes_high_frequency():
    fs = 1000
    t = np.arange(fs) / fs
    x = np.sin(2*np.pi*2*t) + np.sin(2*np.pi*200*t)
    f = SosFilter(lowpass_sos(fs, 10), 1)
    y = f.process(x)
    tail = y[fs//2:]
    assert np.abs(tail - np.sin(2*np.pi*2*t[fs//2:])).max() < 0.15

def test_highpass_removes_dc():
    fs = 100
    f = SosFilter(highpass_sos(fs, 0.5), 1)
    y = f.process(np.ones(fs*20))
    assert abs(y[-1]) < 0.01

def test_bandpass_passes_band():
    fs = 100
    t = np.arange(fs*20) / fs
    x = np.sin(2*np.pi*1*t)
    y = SosFilter(bandpass_sos(fs, 0.2, 5), 1).process(x)
    assert np.abs(y[-fs*5:]).max() > 0.8

def test_hysteresis():
    h = Hysteresis(on=0.6, off=0.4)
    assert h.update(0.5) is False
    assert h.update(0.7) is True
    assert h.update(0.5) is True
    assert h.update(0.3) is False

def test_ladder_orders_time_scales():
    l = Ladder(fs=50)
    for _ in range(50):
        f, m, s = l.process(1.0)
    assert f > m > s

def test_running_baseline_centres():
    rb = RunningBaseline(fs=50, tau=2.0)
    rng = np.random.default_rng(0)
    for _ in range(50*20):
        v = rb.update(5.0 + rng.normal())
    assert 0.2 < v < 0.8

def test_clamp01():
    assert clamp01(-1) == 0 and clamp01(2) == 1 and clamp01(0.3) == 0.3
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/hub/test_dsp.py -q`
Expected: FAIL with ImportError

- [ ] **Step 3: Implement dsp.py**

```python
from __future__ import annotations
import numpy as np
from scipy import signal

def clamp01(x):
    return float(min(1.0, max(0.0, x)))

class OnePole:
    """Exponential smoother with time constant tau seconds. Streaming, keeps state."""
    def __init__(self, fs: float, tau: float, initial=0.0):
        self.a = float(np.exp(-1.0 / (fs * max(tau, 1e-6))))
        self.value = initial
        self._state = None
    def process(self, x):
        x = np.asarray(x, dtype=float)
        if x.ndim == 1:
            y = np.empty_like(x)
            s = self.value if np.isscalar(self.value) else float(self.value)
            a, b = self.a, 1 - self.a
            for i in range(len(x)):
                s = a * s + b * x[i]
                y[i] = s
            self.value = s
            return y
        n, c = x.shape
        if self._state is None or len(self._state) != c:
            self._state = np.zeros(c)
        y = np.empty_like(x)
        a, b = self.a, 1 - self.a
        s = self._state
        for i in range(n):
            s = a * s + b * x[i]
            y[i] = s
        self._state = s
        self.value = s
        return y

class SosFilter:
    def __init__(self, sos, n_channels: int = 1):
        self.sos = sos
        self.n = n_channels
        zi = signal.sosfilt_zi(sos)  # (n_sections, 2)
        self.zi = np.repeat(zi[:, :, None], n_channels, axis=2) * 0.0
    def process(self, x):
        x = np.asarray(x, dtype=float)
        squeeze = x.ndim == 1
        if squeeze:
            x = x[:, None]
        y, self.zi = signal.sosfilt(self.sos, x, axis=0, zi=self.zi)
        return y[:, 0] if squeeze else y

def lowpass_sos(fs, fc, order=2):
    return signal.butter(order, fc, btype="low", fs=fs, output="sos")

def highpass_sos(fs, fc, order=2):
    return signal.butter(order, fc, btype="high", fs=fs, output="sos")

def bandpass_sos(fs, lo, hi, order=2):
    return signal.butter(order, [lo, hi], btype="band", fs=fs, output="sos")

class Hysteresis:
    def __init__(self, on: float, off: float, initial: bool = False):
        self.on, self.off, self.state = on, off, initial
    def update(self, x: float) -> bool:
        if self.state and x < self.off:
            self.state = False
        elif not self.state and x > self.on:
            self.state = True
        return self.state

class Ladder:
    """fast/mid/slow smoothing of one scalar at the feature rate."""
    def __init__(self, fs: float, fast=0.1, mid=2.0, slow=30.0):
        self.f, self.m, self.s = OnePole(fs, fast), OnePole(fs, mid), OnePole(fs, slow)
    def process(self, x: float):
        v = np.array([x])
        return float(self.f.process(v)[0]), float(self.m.process(v)[0]), float(self.s.process(v)[0])

class RunningBaseline:
    """Normalises x against a running mean and std: 0.5 is baseline, +-2 std spans 0 to 1."""
    def __init__(self, fs: float, tau: float):
        self.mean = OnePole(fs, tau)
        self.var = OnePole(fs, tau, initial=1e-6)
        self.n = 0
    def update(self, x: float) -> float:
        self.n += 1
        m = float(self.mean.process(np.array([x]))[0])
        v = float(self.var.process(np.array([(x - m) ** 2]))[0])
        std = max(np.sqrt(v), 1e-6)
        return clamp01((x - m) / (4 * std) + 0.5)
```

- [ ] **Step 4: Run tests**

Run: `.venv/bin/python -m pytest tests/hub/test_dsp.py -q`
Expected: 9 passed

- [ ] **Step 5: Commit**

```bash
git add hub/features tests/hub/test_dsp.py
git commit -m "feat(hub): streaming DSP primitives"
```

---

### Task 3: OSC bus (the hub-to-SC contract)

**Files:**
- Create: `hub/bus.py`
- Test: `tests/hub/test_bus.py`

**Interfaces:**
- Produces: `OscBus(host, port)` with `send_names(names: list[str])`, `send_values(t: float, values: list[float])`, `send_event(event: Event)`, `send_scene(cmd: str, *args)` (sends `/scene/<cmd>`), `close()`.
- Contract: `/features/names` args = N strings. `/features/values` args = float t followed by N floats in the same order. Events = their own address with args `[t, *args]`. Scene commands = `/scene/load name`, `/scene/exit fade`, `/scene/progress p`.

- [ ] **Step 1: Write the failing test**

`tests/hub/test_bus.py`:
```python
import threading, time
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import ThreadingOSCUDPServer
from microcosmos_hub.bus import OscBus
from microcosmos_hub.types import Event

def _server():
    got = []
    d = Dispatcher()
    d.set_default_handler(lambda addr, *args: got.append((addr, args)))
    srv = ThreadingOSCUDPServer(("127.0.0.1", 0), d)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, got

def test_bus_sends_names_values_events_and_scene():
    srv, got = _server()
    bus = OscBus("127.0.0.1", srv.server_address[1])
    bus.send_names(["/a", "/b"])
    bus.send_values(1.5, [0.1, 0.9])
    bus.send_event(Event("/arm/L/emg/onset", 1.5, [3, 0.5]))
    bus.send_scene("load", "sandbox")
    time.sleep(0.2)
    srv.shutdown()
    addrs = [g[0] for g in got]
    assert addrs == ["/features/names", "/features/values", "/arm/L/emg/onset", "/scene/load"]
    assert got[0][1] == ("/a", "/b")
    assert got[1][1][0] == 1.5 and abs(got[1][1][2] - 0.9) < 1e-6
    assert got[2][1] == (1.5, 3, 0.5)
    assert got[3][1] == ("sandbox",)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/hub/test_bus.py -q`
Expected: FAIL with ImportError

- [ ] **Step 3: Implement bus.py**

```python
from __future__ import annotations
from pythonosc.udp_client import SimpleUDPClient
from .types import Event

class OscBus:
    def __init__(self, host: str, port: int):
        self.client = SimpleUDPClient(host, port)
    def send_names(self, names: list[str]) -> None:
        self.client.send_message("/features/names", list(names))
    def send_values(self, t: float, values) -> None:
        self.client.send_message("/features/values", [float(t)] + [float(v) for v in values])
    def send_event(self, event: Event) -> None:
        self.client.send_message(event.address, [float(event.t)] + list(event.args))
    def send_scene(self, cmd: str, *args) -> None:
        self.client.send_message(f"/scene/{cmd}", list(args))
    def close(self) -> None:
        pass
```

- [ ] **Step 4: Run test**

Run: `.venv/bin/python -m pytest tests/hub/test_bus.py -q`
Expected: 1 passed

- [ ] **Step 5: Commit**

```bash
git add hub/bus.py tests/hub/test_bus.py
git commit -m "feat(hub): OSC feature bus"
```

---

### Task 4: Calibration

**Files:**
- Create: `hub/calibration.py`
- Test: `tests/hub/test_calibration.py`

**Interfaces:**
- Produces: `Calibration(rest: dict[str,float], max: dict[str,float], trigger_threshold: float = 0.6)` with `normalize(address, value) -> float` (identity clamp when no entry), `save(path)`, `Calibration.load(path)`, `Calibration.empty()`. `CalibrationRoutine(phases)` where phases is a list of `(name, seconds)`; methods `start(t)`, `observe(t, frame: dict)`, `phase(t) -> str | None` (None when finished), `result() -> Calibration`. Phases used by the app: `[("rest", 30), ("clench_L", 5), ("clench_R", 5), ("trigger", 10)]`. In `rest`, the 90th percentile of each address becomes `rest`; in the clench phases and `trigger`, the 95th percentile becomes `max`; `trigger_threshold` is 0.6 of the normalised max of `/arm/L/emg/total/fast` plus `/arm/R/emg/total/fast` observed in the `trigger` phase.

- [ ] **Step 1: Write the failing test**

`tests/hub/test_calibration.py`:
```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/hub/test_calibration.py -q`
Expected: FAIL with ImportError

- [ ] **Step 3: Implement calibration.py**

```python
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np
import yaml

@dataclass
class Calibration:
    rest: dict = field(default_factory=dict)
    max: dict = field(default_factory=dict)
    trigger_threshold: float = 0.6

    @classmethod
    def empty(cls) -> "Calibration":
        return cls()

    def normalize(self, address: str, value: float) -> float:
        lo = self.rest.get(address, 0.0)
        hi = self.max.get(address, 1.0)
        if hi - lo < 1e-9:
            return 0.0
        v = (value - lo) / (hi - lo)
        return float(min(1.0, max(0.0, v)))

    def save(self, path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(yaml.safe_dump({"rest": self.rest, "max": self.max,
                                              "trigger_threshold": self.trigger_threshold}))

    @classmethod
    def load(cls, path) -> "Calibration":
        raw = yaml.safe_load(Path(path).read_text()) or {}
        return cls(rest=dict(raw.get("rest", {})), max=dict(raw.get("max", {})),
                   trigger_threshold=float(raw.get("trigger_threshold", 0.6)))

class CalibrationRoutine:
    TRIGGER_ADDRS = ("/arm/L/emg/total/fast", "/arm/R/emg/total/fast")

    def __init__(self, phases: list[tuple[str, float]]):
        self.phases = phases
        self.t0 = None
        self.samples: dict[str, dict[str, list]] = {name: {} for name, _ in phases}

    def start(self, t: float) -> None:
        self.t0 = t

    def phase(self, t: float) -> str | None:
        if self.t0 is None:
            return None
        e = t - self.t0
        for name, dur in self.phases:
            if e < dur:
                return name
            e -= dur
        return None

    def observe(self, t: float, frame: dict) -> None:
        ph = self.phase(t)
        if ph is None:
            return
        store = self.samples[ph]
        for k, v in frame.items():
            store.setdefault(k, []).append(float(v))

    def result(self) -> Calibration:
        rest, mx = {}, {}
        for k, vals in self.samples.get("rest", {}).items():
            rest[k] = float(np.percentile(vals, 90))
        for name, _ in self.phases:
            if name == "rest":
                continue
            for k, vals in self.samples[name].items():
                mx[k] = max(mx.get(k, -np.inf), float(np.percentile(vals, 95)))
        cal = Calibration(rest=rest, max={k: v for k, v in mx.items() if v > rest.get(k, 0.0)})
        trig = self.samples.get("trigger", {})
        if all(a in trig for a in self.TRIGGER_ADDRS):
            sums = [cal.normalize(self.TRIGGER_ADDRS[0], a) + cal.normalize(self.TRIGGER_ADDRS[1], b)
                    for a, b in zip(trig[self.TRIGGER_ADDRS[0]], trig[self.TRIGGER_ADDRS[1]])]
            cal.trigger_threshold = 0.6 * float(np.percentile(sums, 95)) / 2.0
        return cal
```

- [ ] **Step 4: Run test**

Run: `.venv/bin/python -m pytest tests/hub/test_calibration.py -q`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add hub/calibration.py tests/hub/test_calibration.py
git commit -m "feat(hub): calibration model and guided routine"
```

---

### Task 5: EMG features

**Files:**
- Create: `hub/features/emg.py`
- Test: `tests/hub/test_emg.py`

**Interfaces:**
- Consumes: `dsp.SosFilter`, `dsp.highpass_sos`, `dsp.lowpass_sos`, `dsp.Ladder`, `Calibration.normalize`.
- Produces: `EmgFeatures(side: str, fs: float = 2000, feature_rate: float = 50, calibration=None)` with `push(data: np.ndarray, t: float)` (data (n, 8)), `frame(t) -> dict[str, float]`, `events() -> list[Event]` (drains). Addresses: `/arm/{side}/emg/env/{0..7}`, `/arm/{side}/emg/total/{fast,mid,slow}`, `/arm/{side}/emg/centroid`. Event `/arm/{side}/emg/onset` args `[channel, magnitude]`.
- Every extractor in this plan follows the same shape: `push(data, t)`, `frame(t)`, `events()`.

- [ ] **Step 1: Write the failing test**

`tests/hub/test_emg.py`:
```python
import numpy as np
from microcosmos_hub.features.emg import EmgFeatures
from microcosmos_hub.calibration import Calibration

def _run(emg, chunks, dt):
    frames, events = [], []
    t = 0.0
    for c in chunks:
        t += dt
        emg.push(c, t)
        frames.append(emg.frame(t))
        events += emg.events()
    return frames, events

def test_envelope_follows_burst_on_channel_3():
    rng = np.random.default_rng(1)
    fs, n = 2000, 40
    cal = Calibration(rest={f"/arm/L/emg/env/{i}": 0.0 for i in range(8)},
                      max={f"/arm/L/emg/env/{i}": 0.5 for i in range(8)})
    emg = EmgFeatures("L", fs=fs, calibration=cal)
    chunks = [rng.normal(0, 0.01, (n, 8)) for _ in range(100)]
    for c in chunks[50:]:
        c[:, 3] += rng.normal(0, 1.0, n)
    frames, events = _run(emg, chunks, n / fs)
    quiet = frames[40]
    loud = frames[-1]
    assert quiet["/arm/L/emg/env/3"] < 0.1
    assert loud["/arm/L/emg/env/3"] > 0.5
    assert loud["/arm/L/emg/env/0"] < 0.1
    assert loud["/arm/L/emg/total/fast"] > loud["/arm/L/emg/total/slow"]
    onsets = [e for e in events if e.address == "/arm/L/emg/onset"]
    assert len(onsets) >= 1 and onsets[0].args[0] == 3
    assert abs(loud["/arm/L/emg/centroid"] - 3 / 8) < 0.05

def test_frame_has_all_addresses():
    emg = EmgFeatures("R")
    emg.push(np.zeros((40, 8)), 0.02)
    f = emg.frame(0.02)
    for i in range(8):
        assert f"/arm/R/emg/env/{i}" in f
    for r in ("fast", "mid", "slow"):
        assert f"/arm/R/emg/total/{r}" in f
    assert "/arm/R/emg/centroid" in f
    assert all(0.0 <= v <= 1.0 for v in f.values())
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/hub/test_emg.py -q`
Expected: FAIL with ImportError

- [ ] **Step 3: Implement emg.py**

```python
from __future__ import annotations
import numpy as np
from ..types import Event
from ..calibration import Calibration
from .dsp import SosFilter, highpass_sos, lowpass_sos, Ladder, clamp01

class EmgFeatures:
    def __init__(self, side: str, fs: float = 2000, feature_rate: float = 50, calibration: Calibration | None = None):
        self.side, self.fs = side, fs
        self.cal = calibration or Calibration.empty()
        self.hp = SosFilter(highpass_sos(fs, 20, order=2), 8)
        self.lp = SosFilter(lowpass_sos(fs, 10, order=2), 8)
        self.env = np.zeros(8)
        self.ladder = Ladder(feature_rate)
        self.prev_total = 0.0
        self.onset_t = -1.0
        self._events: list[Event] = []
        self.p = f"/arm/{side}/emg"

    def push(self, data: np.ndarray, t: float) -> None:
        x = np.asarray(data, dtype=float)
        if x.ndim != 2 or x.shape[1] != 8 or len(x) == 0:
            return
        y = self.lp.process(np.abs(self.hp.process(x)))
        self.env = y[-1]

    def frame(self, t: float) -> dict:
        f = {}
        env = np.array([self.cal.normalize(f"{self.p}/env/{i}", self.env[i]) for i in range(8)])
        for i in range(8):
            f[f"{self.p}/env/{i}"] = float(env[i])
        total = float(env.mean())
        fast, mid, slow = self.ladder.process(total)
        f[f"{self.p}/total/fast"] = clamp01(fast)
        f[f"{self.p}/total/mid"] = clamp01(mid)
        f[f"{self.p}/total/slow"] = clamp01(slow)
        ang = 2 * np.pi * np.arange(8) / 8
        if env.sum() > 1e-6:
            c = np.arctan2((env * np.sin(ang)).sum(), (env * np.cos(ang)).sum()) / (2 * np.pi)
            f[f"{self.p}/centroid"] = float(c % 1.0)
        else:
            f[f"{self.p}/centroid"] = 0.0
        rise = fast - mid
        if rise > 0.15 and t - self.onset_t > 0.3:
            self.onset_t = t
            self._events.append(Event(f"{self.p}/onset", t, [int(env.argmax()), clamp01(rise)]))
        return f

    def events(self) -> list[Event]:
        ev, self._events = self._events, []
        return ev
```

- [ ] **Step 4: Run test**

Run: `.venv/bin/python -m pytest tests/hub/test_emg.py -q`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add hub/features/emg.py tests/hub/test_emg.py
git commit -m "feat(hub): EMG envelope, ladder, centroid and onset features"
```

---

### Task 6: IMU features

**Files:**
- Create: `hub/features/imu.py`
- Test: `tests/hub/test_imu.py`

**Interfaces:**
- Consumes: dsp primitives, `Calibration`.
- Produces: `ImuFeatures(prefix: str, fs: float, feature_rate=50, calibration=None, layout="sifi")`. `layout="sifi"` expects columns `qw,qx,qy,qz,ax,ay,az`; `layout="accgyro"` expects `ax,ay,az,gx,gy,gz`. Addresses: `{prefix}/qom/{fast,mid,slow}`, `{prefix}/tilt/pitch`, `{prefix}/tilt/roll`, `{prefix}/yaw`. Event `{prefix}/spike` args `[magnitude]`. Prefix examples: `/arm/L/imu`, `/head/imu`.
- QoM per the micromotion definition: high-pass each axis at 0.2 Hz, integrate to velocity, band-limit 0.2 to 5 Hz, take the norm. Raw unit is whatever the sensor sends; calibration maps rest and max to 0 and 1.

- [ ] **Step 1: Write the failing test**

`tests/hub/test_imu.py`:
```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/hub/test_imu.py -q`
Expected: FAIL with ImportError

- [ ] **Step 3: Implement imu.py**

```python
from __future__ import annotations
import numpy as np
from ..types import Event
from ..calibration import Calibration
from .dsp import SosFilter, highpass_sos, lowpass_sos, bandpass_sos, OnePole, Ladder, clamp01

class ImuFeatures:
    def __init__(self, prefix: str, fs: float, feature_rate: float = 50,
                 calibration: Calibration | None = None, layout: str = "sifi"):
        self.p, self.fs, self.layout = prefix, fs, layout
        self.cal = calibration or Calibration.empty()
        self.hp1 = SosFilter(highpass_sos(fs, 0.2), 3)
        self.bp = SosFilter(bandpass_sos(fs, 0.2, 5.0), 3)
        self.vel = np.zeros(3)
        self.speed = 0.0
        self.ladder = Ladder(feature_rate)
        self.grav = OnePole(fs, 0.5)
        self.gyro_hp = SosFilter(highpass_sos(fs, 0.05), 1)
        self.yaw_acc = 0.0
        self.pitch = self.roll = self.yaw = 0.5
        self.prev_acc = None
        self.spike_t = -1.0
        self.jerk_max = 0.0
        self._events: list[Event] = []

    def push(self, data: np.ndarray, t: float) -> None:
        x = np.asarray(data, dtype=float)
        if x.ndim != 2 or len(x) == 0:
            return
        if self.layout == "sifi":
            q, acc = x[:, 0:4], x[:, 4:7]
            qw, qx, qy, qz = q[-1]
            self.pitch = float(np.arcsin(np.clip(2 * (qw * qy - qz * qx), -1, 1)))
            self.roll = float(np.arctan2(2 * (qw * qx + qy * qz), 1 - 2 * (qx * qx + qy * qy)))
            self.yaw = float(np.arctan2(2 * (qw * qz + qx * qy), 1 - 2 * (qy * qy + qz * qz)))
        else:
            acc, gyr = x[:, 0:3], x[:, 3:6]
            g = self.grav.process(acc)[-1]
            self.pitch = float(np.arctan2(g[0], np.hypot(g[1], g[2])))
            self.roll = float(np.arctan2(g[1], g[2] if abs(g[2]) > 1e-6 else 1e-6))
            gz = self.gyro_hp.process(gyr[:, 2])
            self.yaw_acc += float(gz.sum() / self.fs) * np.pi / 180.0
            self.yaw = float(((self.yaw_acc + np.pi) % (2 * np.pi)) - np.pi)
        # jerk for spikes
        jerk = np.abs(np.diff(acc, axis=0, prepend=acc[:1] if self.prev_acc is None else self.prev_acc[None, :])).max()
        self.prev_acc = acc[-1]
        self.jerk_max = max(self.jerk_max, float(jerk))
        # quantity of motion
        a = self.hp1.process(acc)
        v = np.cumsum(a, axis=0) / self.fs + self.vel
        self.vel = v[-1]
        self.vel *= 0.999  # leak against drift
        v = self.bp.process(v)
        self.speed = float(np.linalg.norm(v, axis=1).mean())

    def frame(self, t: float) -> dict:
        raw = self.speed
        fast, mid, slow = self.ladder.process(raw)
        f = {
            f"{self.p}/qom/fast": self.cal.normalize(f"{self.p}/qom/fast", fast),
            f"{self.p}/qom/mid": self.cal.normalize(f"{self.p}/qom/fast", mid),
            f"{self.p}/qom/slow": self.cal.normalize(f"{self.p}/qom/fast", slow),
            f"{self.p}/tilt/pitch": clamp01(self.pitch / (np.pi / 2) * 0.5 + 0.5),
            f"{self.p}/tilt/roll": clamp01(self.roll / np.pi * 0.5 + 0.5),
            f"{self.p}/yaw": clamp01(self.yaw / np.pi * 0.5 + 0.5),
        }
        jerk_n = self.cal.normalize(f"{self.p}/jerk", self.jerk_max) if f"{self.p}/jerk" in self.cal.max else min(1.0, self.jerk_max)
        if jerk_n > 0.5 and t - self.spike_t > 1.0:
            self.spike_t = t
            self._events.append(Event(f"{self.p}/spike", t, [float(jerk_n)]))
        self.jerk_max = 0.0
        return f

    def events(self) -> list[Event]:
        ev, self._events = self._events, []
        return ev
```

- [ ] **Step 4: Run test**

Run: `.venv/bin/python -m pytest tests/hub/test_imu.py -q`
Expected: 3 passed. If `test_qom_rises_with_sway_and_spike_fires` fails on the 0.3 threshold, print the loud value and adjust the calibration `max` in the test to roughly half of the raw speed a 0.2 amplitude 1 Hz sway produces (about 0.2 / (2 pi) = 0.03); the feature itself must not be tuned to the test.

- [ ] **Step 5: Commit**

```bash
git add hub/features/imu.py tests/hub/test_imu.py
git commit -m "feat(hub): IMU quantity of motion, tilt, yaw and spike features"
```

---

### Task 7: Body fusion and arm pair

**Files:**
- Create: `hub/features/fusion.py`
- Test: `tests/hub/test_fusion.py`

**Interfaces:**
- Produces: `BodyState(feature_rate=50)` with `update(t, frame: dict) -> dict` returning additions (`/body/qom/{fast,mid,slow}`, `/body/still` (0 or 1), `/body/still_time` (seconds / 300 clamped), `/body/state` (0 still, 0.33 swaying, 0.66 adjusting, 1 tense)) and `events() -> list[Event]` (`/body/state/change` args `[old_name, new_name]`). Also `still_seconds` attribute (raw seconds). `ArmPair(feature_rate=50, window_s=10)` with `update(t, frame) -> dict` returning `/arms/asym` and `/arms/coherence`.
- Rule: fused QoM is the mean of every key ending in `/qom/fast` that is not under `/body` or `/ghost`. Still = hysteresis on the mid rung: enters still below 0.25, leaves above 0.35. State: still if still flag; tense if either `/arm/{L,R}/emg/total/mid` > 0.5; adjusting if `/body/qom/fast` > 0.6; else swaying.

- [ ] **Step 1: Write the failing test**

`tests/hub/test_fusion.py`:
```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/hub/test_fusion.py -q`
Expected: FAIL with ImportError

- [ ] **Step 3: Implement fusion.py**

```python
from __future__ import annotations
from collections import deque
import numpy as np
from ..types import Event
from .dsp import Ladder, Hysteresis, clamp01

STATES = ["still", "swaying", "adjusting", "tense"]

class BodyState:
    def __init__(self, feature_rate: float = 50):
        self.dt = 1.0 / feature_rate
        self.ladder = Ladder(feature_rate)
        self.still_h = Hysteresis(on=0.35, off=0.25)   # tracks MOTION; still = not motion
        self.still_seconds = 0.0
        self.state = "swaying"
        self._events: list[Event] = []
        self._last_t = None

    def update(self, t: float, frame: dict) -> dict:
        keys = [k for k in frame if k.endswith("/qom/fast") and not k.startswith("/body") and not k.startswith("/ghost")]
        raw = float(np.mean([frame[k] for k in keys])) if keys else 0.0
        fast, mid, slow = self.ladder.process(raw)
        moving = self.still_h.update(mid)
        dt = self.dt if self._last_t is None else max(0.0, t - self._last_t)
        self._last_t = t
        self.still_seconds = 0.0 if moving else self.still_seconds + dt
        tense = max(frame.get("/arm/L/emg/total/mid", 0.0), frame.get("/arm/R/emg/total/mid", 0.0)) > 0.5
        if not moving:
            new = "still"
        elif tense:
            new = "tense"
        elif fast > 0.6:
            new = "adjusting"
        else:
            new = "swaying"
        if new != self.state:
            self._events.append(Event("/body/state/change", t, [self.state, new]))
            self.state = new
        return {
            "/body/qom/fast": clamp01(fast), "/body/qom/mid": clamp01(mid), "/body/qom/slow": clamp01(slow),
            "/body/still": 0.0 if moving else 1.0,
            "/body/still_time": clamp01(self.still_seconds / 300.0),
            "/body/state": STATES.index(new) / 3.0,
        }

    def events(self) -> list[Event]:
        ev, self._events = self._events, []
        return ev

class ArmPair:
    def __init__(self, feature_rate: float = 50, window_s: float = 10.0):
        n = int(feature_rate * window_s)
        self.L, self.R = deque(maxlen=n), deque(maxlen=n)

    def update(self, t: float, frame: dict) -> dict:
        l = frame.get("/arm/L/imu/qom/mid"); r = frame.get("/arm/R/imu/qom/mid")
        coh = 0.5
        if l is not None and r is not None:
            self.L.append(l); self.R.append(r)
            if len(self.L) > 10 and np.std(self.L) > 1e-6 and np.std(self.R) > 1e-6:
                coh = float((np.corrcoef(self.L, self.R)[0, 1] + 1) / 2)
        tl = frame.get("/arm/L/emg/total/mid", 0.0); tr = frame.get("/arm/R/emg/total/mid", 0.0)
        return {"/arms/asym": clamp01((tl - tr + 1) / 2), "/arms/coherence": clamp01(coh)}
```

- [ ] **Step 4: Run test**

Run: `.venv/bin/python -m pytest tests/hub/test_fusion.py -q`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add hub/features/fusion.py tests/hub/test_fusion.py
git commit -m "feat(hub): fused body state, stillness and arm pair features"
```

---

### Task 8: Microphone features

**Files:**
- Create: `hub/features/mic.py`
- Test: `tests/hub/test_mic.py`

**Interfaces:**
- Produces: `MicFeatures(fs=48000, feature_rate=50, calibration=None)` with `push(data (n,) or (n,1), t)`, `frame(t)`, `events()`. Addresses: `/mic/level/{fast,mid,slow}`, `/mic/breath`, `/mic/breath/phase`. Events: `/mic/onset` args `[magnitude]`, `/mic/breath/in` args `[period_s]` at each detected inhale start.
- Level: RMS of each block in dBFS, mapped -60 to 0 dB onto 0 to 1 before calibration. Breath: level smoothed with a 0.5 s one-pole; inhale start is a rising crossing of the breath envelope through its 10 s running mean, with a 1.5 s refractory; phase is time since last inhale divided by the running mean period, wrapped.

- [ ] **Step 1: Write the failing test**

`tests/hub/test_mic.py`:
```python
import numpy as np
from microcosmos_hub.features.mic import MicFeatures

def test_level_onset_and_breath_period():
    fs, block = 48000, 960
    m = MicFeatures(fs=fs)
    rng = np.random.default_rng(0)
    t = 0.0
    frames, events = [], []
    for i in range(50 * 20):   # 20 s
        t += block / fs
        env = 0.5 + 0.5 * np.sin(2 * np.pi * 0.25 * t)      # 4 s breath cycle
        x = rng.normal(0, 0.05, block) * (0.1 + env)
        if 10.0 < t < 10.1:
            x += rng.normal(0, 0.5, block)                     # a sharp sound
        m.push(x, t)
        frames.append(m.frame(t))
        events += m.events()
    assert any(e.address == "/mic/onset" and 10.0 < e.t < 10.3 for e in events)
    inh = [e for e in events if e.address == "/mic/breath/in"]
    assert len(inh) >= 3
    assert abs(inh[-1].args[0] - 4.0) < 0.6
    assert 0.0 <= frames[-1]["/mic/breath/phase"] <= 1.0
    assert frames[-1]["/mic/level/fast"] > 0.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/hub/test_mic.py -q`
Expected: FAIL with ImportError

- [ ] **Step 3: Implement mic.py**

```python
from __future__ import annotations
import numpy as np
from ..types import Event
from ..calibration import Calibration
from .dsp import OnePole, Ladder, clamp01

class MicFeatures:
    def __init__(self, fs: float = 48000, feature_rate: float = 50, calibration: Calibration | None = None):
        self.fs = fs
        self.cal = calibration or Calibration.empty()
        self.level = 0.0
        self.ladder = Ladder(feature_rate)
        self.breath_lp = OnePole(feature_rate, 0.5)
        self.breath_mean = OnePole(feature_rate, 10.0)
        self.period = OnePole(feature_rate, 20.0, initial=4.0)
        self.above = False
        self.last_in = None
        self.onset_t = -1.0
        self._events: list[Event] = []

    def push(self, data, t: float) -> None:
        x = np.asarray(data, dtype=float).reshape(-1)
        if len(x) == 0:
            return
        rms = float(np.sqrt(np.mean(x * x)) + 1e-9)
        db = 20 * np.log10(rms)
        self.level = clamp01((db + 60.0) / 60.0)

    def frame(self, t: float) -> dict:
        lvl = self.cal.normalize("/mic/level/fast", self.level)
        fast, mid, slow = self.ladder.process(lvl)
        if fast - mid > 0.2 and t - self.onset_t > 0.15:
            self.onset_t = t
            self._events.append(Event("/mic/onset", t, [clamp01(fast - mid)]))
        b = float(self.breath_lp.process(np.array([lvl]))[0])
        bm = float(self.breath_mean.process(np.array([b]))[0])
        above = b > bm
        if above and not self.above and (self.last_in is None or t - self.last_in > 1.5):
            if self.last_in is not None:
                self.period.process(np.array([t - self.last_in]))
            self.last_in = t
            self._events.append(Event("/mic/breath/in", t, [float(self.period.value)]))
        self.above = above
        per = max(0.5, float(self.period.value))
        phase = ((t - self.last_in) / per) % 1.0 if self.last_in is not None else 0.0
        return {"/mic/level/fast": clamp01(fast), "/mic/level/mid": clamp01(mid), "/mic/level/slow": clamp01(slow),
                "/mic/breath": clamp01(b), "/mic/breath/phase": clamp01(phase)}

    def events(self) -> list[Event]:
        ev, self._events = self._events, []
        return ev
```

- [ ] **Step 4: Run test**

Run: `.venv/bin/python -m pytest tests/hub/test_mic.py -q`
Expected: 1 passed

- [ ] **Step 5: Commit**

```bash
git add hub/features/mic.py tests/hub/test_mic.py
git commit -m "feat(hub): microphone level, onset and breath features"
```

---

### Task 9: Session log, synthetic session, replay sensor

**Files:**
- Create: `hub/log.py`, `hub/synth.py`, `hub/sensors/__init__.py`, `hub/sensors/base.py`, `hub/sensors/replay.py`
- Test: `tests/hub/test_log.py`, `tests/hub/test_replay.py`

**Interfaces:**
- Produces:
  - `SessionWriter(dir)` with `write_sample(s: Sample)`, `write_frame(t, names, values)`, `write_event(e: Event)`, `write_meta(dict)`, `close()`. Layout: `meta.json`, `streams/<sensor>_<stream>.f32` rows `[t, ch0..]` float32 with `streams/<sensor>_<stream>.json` (`{"rate":..., "channels": n}`), `frames.f32` rows `[t, v0..]` with `frames.json` (`{"names": [...]}`), `events.jsonl` lines `{"address","t","args"}`.
  - `SessionReader(dir)` with `streams() -> dict[(sensor, stream)] -> (rate, array)`, `frames() -> (names, array)`, `events() -> list[Event]`, `iter_samples(chunk_s=0.02)` yielding `Sample`s in time order.
  - `make_session(dir, duration=30.0, seed=0) -> Path` writing a synthetic session containing streams `arm_L/emg` (2000 Hz, 8 ch), `arm_L/imu` (50 Hz, 7 ch), `arm_R/emg`, `arm_R/imu`, `head/accgyro` (52 Hz, 6 ch), `head/eeg` (256 Hz, 4 ch), `head/optics` (64 Hz, 16 ch), `mic/audio` (48000 Hz, 1 ch), `cam/frame` (10 Hz, 60*80 ch of a grayscale frame flattened). Content: EMG noise with bursts on the left arm every 5 s on channel 3; IMU sway at 0.3 Hz plus a spike at 12 s; EEG 10 Hz alpha plus noise; optics IR channels with a 1.2 Hz pulse; audio noise breathing at 0.25 Hz; camera frames with a blob moving slowly.
  - `Sensor` base class: `name`, `start(on_sample: Callable[[Sample], None])`, `stop()`, `alive -> bool` (True if a sample arrived in the last 1.0 s), `_emit(sample)` helper that stamps `last_t` using `time.monotonic()`.
  - `ReplaySensor(session_dir, speed=1.0, loop=False, streams=None)` subclass of `Sensor`; emits samples on a thread with `Sample.t` set to the hub clock (`time.monotonic()`) at emission; `streams` filters to a list of `(sensor, stream)`.

- [ ] **Step 1: Write the failing tests**

`tests/hub/test_log.py`:
```python
import numpy as np
from microcosmos_hub.log import SessionWriter, SessionReader
from microcosmos_hub.types import Sample, Event
from microcosmos_hub.synth import make_session

def test_writer_reader_roundtrip(tmp_path):
    w = SessionWriter(tmp_path / "s")
    w.write_meta({"note": "test"})
    w.write_sample(Sample("arm_L", "emg", 0.01, np.ones((20, 8)), 2000.0))
    w.write_sample(Sample("arm_L", "emg", 0.02, np.zeros((20, 8)), 2000.0))
    w.write_frame(0.02, ["/a", "/b"], [0.1, 0.2])
    w.write_event(Event("/x", 0.02, [1, "y"]))
    w.close()
    r = SessionReader(tmp_path / "s")
    st = r.streams()
    rate, arr = st[("arm_L", "emg")]
    assert rate == 2000.0 and arr.shape == (40, 9)
    assert arr[0, 0] < arr[-1, 0]
    names, frames = r.frames()
    assert names == ["/a", "/b"] and frames.shape == (1, 3)
    ev = r.events()
    assert ev[0].address == "/x" and ev[0].args == [1, "y"]
    samples = list(r.iter_samples(chunk_s=0.01))
    assert samples and all(s.sensor == "arm_L" for s in samples)

def test_synthetic_session_streams(tmp_path):
    d = make_session(tmp_path / "syn", duration=3.0)
    r = SessionReader(d)
    st = r.streams()
    for key in [("arm_L", "emg"), ("arm_R", "imu"), ("head", "eeg"), ("head", "optics"), ("mic", "audio"), ("cam", "frame")]:
        assert key in st
    rate, emg = st[("arm_L", "emg")]
    assert rate == 2000.0 and abs(len(emg) - 6000) < 10
```

`tests/hub/test_replay.py`:
```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/hub/test_log.py tests/hub/test_replay.py -q`
Expected: FAIL with ImportError

- [ ] **Step 3: Implement log.py**

```python
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from .types import Sample, Event

class SessionWriter:
    def __init__(self, directory):
        self.dir = Path(directory)
        (self.dir / "streams").mkdir(parents=True, exist_ok=True)
        self._files: dict[tuple, object] = {}
        self._frames = open(self.dir / "frames.f32", "ab")
        self._names = None
        self._events = open(self.dir / "events.jsonl", "a")

    def write_meta(self, meta: dict) -> None:
        (self.dir / "meta.json").write_text(json.dumps(meta, indent=1, default=str))

    def write_sample(self, s: Sample) -> None:
        key = (s.sensor, s.stream)
        if key not in self._files:
            base = self.dir / "streams" / f"{s.sensor}_{s.stream}"
            base.with_suffix(".json").write_text(json.dumps({"rate": s.rate, "channels": int(s.data.shape[1])}))
            self._files[key] = open(base.with_suffix(".f32"), "ab")
        n = len(s.data)
        t = s.t - (n - 1 - np.arange(n)) / s.rate
        rows = np.column_stack([t, np.asarray(s.data, dtype=np.float32)]).astype(np.float32)
        self._files[key].write(rows.tobytes())

    def write_frame(self, t: float, names, values) -> None:
        if self._names != list(names):
            self._names = list(names)
            (self.dir / "frames.json").write_text(json.dumps({"names": self._names}))
        self._frames.write(np.array([t, *values], dtype=np.float32).tobytes())

    def write_event(self, e: Event) -> None:
        self._events.write(json.dumps({"address": e.address, "t": e.t, "args": e.args}) + "\n")

    def flush(self) -> None:
        for f in list(self._files.values()) + [self._frames, self._events]:
            f.flush()

    def close(self) -> None:
        self.flush()
        for f in list(self._files.values()) + [self._frames, self._events]:
            f.close()

class SessionReader:
    def __init__(self, directory):
        self.dir = Path(directory)

    def streams(self) -> dict:
        out = {}
        for j in sorted((self.dir / "streams").glob("*.json")):
            meta = json.loads(j.read_text())
            raw = np.fromfile(j.with_suffix(".f32"), dtype=np.float32)
            cols = meta["channels"] + 1
            arr = raw[: len(raw) // cols * cols].reshape(-1, cols)
            sensor, stream = j.stem.split("_", 1)
            out[(sensor, stream)] = (float(meta["rate"]), arr)
        return out

    def frames(self):
        meta = json.loads((self.dir / "frames.json").read_text()) if (self.dir / "frames.json").exists() else {"names": []}
        names = meta["names"]
        raw = np.fromfile(self.dir / "frames.f32", dtype=np.float32) if (self.dir / "frames.f32").exists() else np.zeros(0, np.float32)
        cols = len(names) + 1
        arr = raw[: len(raw) // cols * cols].reshape(-1, cols) if cols > 1 and len(raw) else np.zeros((0, cols), np.float32)
        return names, arr

    def events(self) -> list[Event]:
        p = self.dir / "events.jsonl"
        if not p.exists():
            return []
        return [Event(d["address"], d["t"], d["args"]) for d in (json.loads(l) for l in p.read_text().splitlines() if l.strip())]

    def iter_samples(self, chunk_s: float = 0.02):
        """Yield Samples from all streams merged in time order, each chunk covering chunk_s seconds."""
        chunks = []
        for (sensor, stream), (rate, arr) in self.streams().items():
            n = max(1, int(round(rate * chunk_s)))
            for i in range(0, len(arr), n):
                block = arr[i:i + n]
                chunks.append((float(block[-1, 0]), sensor, stream, rate, block[:, 1:]))
        chunks.sort(key=lambda c: c[0])
        for t, sensor, stream, rate, data in chunks:
            yield Sample(sensor, stream, t, data, rate)
```

- [ ] **Step 4: Implement synth.py**

```python
from __future__ import annotations
from pathlib import Path
import numpy as np
from .log import SessionWriter
from .types import Sample

def _emit(w, sensor, stream, rate, data, chunk):
    for i in range(0, len(data), chunk):
        block = data[i:i + chunk]
        t = (i + len(block)) / rate
        w.write_sample(Sample(sensor, stream, t, block, rate))

def make_session(directory, duration: float = 30.0, seed: int = 0) -> Path:
    rng = np.random.default_rng(seed)
    d = Path(directory)
    w = SessionWriter(d)
    w.write_meta({"synthetic": True, "duration": duration, "seed": seed})
    # EMG 2000 Hz, 8 channels, microvolt-scale noise with bursts on the left arm, channel 3, every 5 s
    fs = 2000; n = int(fs * duration); t = np.arange(n) / fs
    for side in ("L", "R"):
        emg = rng.normal(0, 5e-6, (n, 8))
        if side == "L":
            burst = ((t % 5.0) > 2.0) & ((t % 5.0) < 2.6)
            emg[burst, 3] += rng.normal(0, 3e-4, burst.sum())
        _emit(w, f"arm_{side}", "emg", fs, emg.astype(np.float32), 40)
        # IMU 50 Hz: quaternion near identity with slow yaw wobble, accel gravity plus sway, spike at 12 s
        fi = 50; ni = int(fi * duration); ti = np.arange(ni) / fi
        yaw = 0.2 * np.sin(2 * np.pi * 0.05 * ti)
        imu = np.zeros((ni, 7), np.float32)
        imu[:, 0] = np.cos(yaw / 2); imu[:, 3] = np.sin(yaw / 2)
        imu[:, 4] = 0.02 * np.sin(2 * np.pi * 0.3 * ti) + rng.normal(0, 0.002, ni)
        imu[:, 5] = 0.015 * np.sin(2 * np.pi * 0.25 * ti + 1) + rng.normal(0, 0.002, ni)
        imu[:, 6] = 1.0 + rng.normal(0, 0.002, ni)
        spike = (ti > 12.0) & (ti < 12.2)
        imu[spike, 4] += 0.8
        _emit(w, f"arm_{side}", "imu", fi, imu, 1)
    # Head accgyro 52 Hz (ax ay az gx gy gz)
    fh = 52; nh = int(fh * duration); th = np.arange(nh) / fh
    acc = np.zeros((nh, 6), np.float32)
    acc[:, 0] = 0.01 * np.sin(2 * np.pi * 0.2 * th) + rng.normal(0, 0.001, nh)
    acc[:, 2] = 1.0 + rng.normal(0, 0.001, nh)
    acc[:, 3:6] = rng.normal(0, 0.5, (nh, 3))
    _emit(w, "head", "accgyro", fh, acc, 1)
    # EEG 256 Hz: 4 channels of 10 Hz alpha plus pink-ish noise, in microvolts
    fe = 256; ne = int(fe * duration); te = np.arange(ne) / fe
    eeg = 20 * np.sin(2 * np.pi * 10 * te)[:, None] * np.array([1.0, 0.8, 0.8, 1.0]) + rng.normal(0, 10, (ne, 4))
    _emit(w, "head", "eeg", fe, eeg.astype(np.float32), 5)
    # Optics 64 Hz: 16 channels; IR channels (index 2,3,6,7) carry a 1.2 Hz pulse
    fo = 64; no = int(fo * duration); to = np.arange(no) / fo
    opt = 1000 + rng.normal(0, 1, (no, 16))
    pulse = 20 * np.sin(2 * np.pi * 1.2 * to)
    for i in (2, 3, 6, 7):
        opt[:, i] += pulse
    _emit(w, "head", "optics", fo, opt.astype(np.float32), 1)
    # Audio 48 kHz: noise breathing at 0.25 Hz
    fa = 48000; na = int(fa * duration); ta = np.arange(na) / fa
    audio = rng.normal(0, 0.05, na) * (0.2 + 0.8 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.25 * ta)))
    _emit(w, "mic", "audio", fa, audio.astype(np.float32)[:, None], 960)
    # Camera 10 Hz: 60x80 grayscale with a slowly moving blob
    fc = 10; nc = int(fc * duration)
    yy, xx = np.mgrid[0:60, 0:80]
    frames = np.zeros((nc, 60 * 80), np.float32)
    for i in range(nc):
        cx = 40 + 5 * np.sin(2 * np.pi * 0.1 * i / fc); cy = 30
        frames[i] = (np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / 50.0) * 200).ravel()
    _emit(w, "cam", "frame", fc, frames, 1)
    w.close()
    return d
```

- [ ] **Step 5: Implement sensors/base.py and sensors/replay.py**

`hub/sensors/__init__.py`: empty.

`hub/sensors/base.py`:
```python
from __future__ import annotations
import time
from typing import Callable
from ..types import Sample

class Sensor:
    name: str = "sensor"
    def __init__(self, name: str):
        self.name = name
        self.last_t = -1e9
        self._on_sample: Callable[[Sample], None] | None = None
        self.running = False
    def start(self, on_sample: Callable[[Sample], None]) -> None:
        self._on_sample = on_sample
        self.running = True
    def stop(self) -> None:
        self.running = False
    @property
    def alive(self) -> bool:
        return time.monotonic() - self.last_t < 1.0
    def _emit(self, sample: Sample) -> None:
        self.last_t = time.monotonic()
        if self._on_sample:
            self._on_sample(sample)
```

`hub/sensors/replay.py`:
```python
from __future__ import annotations
import threading, time
from pathlib import Path
from ..log import SessionReader
from ..types import Sample
from .base import Sensor

class ReplaySensor(Sensor):
    def __init__(self, session_dir, speed: float = 1.0, loop: bool = False, streams=None):
        super().__init__("replay")
        self.reader = SessionReader(Path(session_dir))
        self.speed, self.loop, self.streams = speed, loop, streams
        self._thread = None

    def start(self, on_sample):
        super().start(on_sample)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        super().stop()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _run(self):
        while self.running:
            wall0 = time.monotonic()
            for s in self.reader.iter_samples():
                if not self.running:
                    return
                if self.streams and (s.sensor, s.stream) not in self.streams:
                    continue
                due = wall0 + s.t / self.speed
                delay = due - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                self._emit(Sample(s.sensor, s.stream, time.monotonic(), s.data, s.rate))
            if not self.loop:
                break
        self.running = False
```

- [ ] **Step 6: Run tests**

Run: `.venv/bin/python -m pytest tests/hub/test_log.py tests/hub/test_replay.py -q`
Expected: 3 passed

- [ ] **Step 7: Commit**

```bash
git add hub/log.py hub/synth.py hub/sensors tests/hub/test_log.py tests/hub/test_replay.py
git commit -m "feat(hub): session log, synthetic session and replay sensor"
```

---

### Task 10: SiFiBand sensors (UDP JSON and LSL)

**Files:**
- Create: `hub/sensors/sifi.py`
- Test: `tests/hub/test_sifi.py`

**Interfaces:**
- Consumes: `Sensor` base.
- Produces: `SifiUdpSensor(name, port, host="127.0.0.1")` and `SifiLslSensor(name, match: str)`. Both emit `Sample(sensor=name, stream="emg", data (n,8), rate=2000)` for `emg_armband` packets and `Sample(stream="imu", data (n,7) columns qw,qx,qy,qz,ax,ay,az, rate=50)` for `imu` packets. Other packet types are ignored. `Sample.t` is `time.monotonic()` at receipt.
- UDP wire format (sifibridge 2.0.0 `--udp-out host:port`): one JSON object per datagram, possibly newline-terminated, with keys `packet_type`, `sample_rate`, `timestamps`, `data` where `data` maps channel names (`emg0`..`emg7`, `qw`..`az`) to equal-length lists. Channel key order varies, so always index by name.
- LSL: `SifiLslSensor` resolves all streams, keeps those whose `name()` or `source_id()` contains `match`, and classifies each inlet by `channel_count()`: 8 is `emg`, 7 is `imu`. Channel order is taken from the stream's channel labels when present (`info.desc().child("channels")`), falling back to the documented order.

- [ ] **Step 1: Write the failing test**

`tests/hub/test_sifi.py`:
```python
import json, socket, time
import numpy as np
import pylsl
from microcosmos_hub.sensors.sifi import SifiUdpSensor, SifiLslSensor

def test_udp_sensor_parses_emg_and_imu_packets():
    got = []
    s = SifiUdpSensor("arm_L", port=0)
    s.start(got.append)
    port = s.port
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    emg = {"packet_type": "emg_armband", "sample_rate": 2000.0, "timestamps": [0, 1, 2],
           "data": {f"emg{7-i}": [0.1 * i] * 3 for i in range(8)}}
    imu = {"packet_type": "imu", "sample_rate": 50.0, "timestamps": [0],
           "data": {"ax": [0.0], "ay": [0.0], "az": [1.0], "qw": [1.0], "qx": [0.0], "qy": [0.0], "qz": [0.0]}}
    sock.sendto((json.dumps(emg) + "\n").encode(), ("127.0.0.1", port))
    sock.sendto(json.dumps(imu).encode(), ("127.0.0.1", port))
    sock.sendto(json.dumps({"packet_type": "status", "data": {}}).encode(), ("127.0.0.1", port))
    time.sleep(0.3)
    s.stop()
    streams = {g.stream: g for g in got}
    assert set(streams) == {"emg", "imu"}
    assert streams["emg"].data.shape == (3, 8)
    assert abs(streams["emg"].data[0, 7] - 0.0) < 1e-9 and abs(streams["emg"].data[0, 0] - 0.7) < 1e-9
    assert streams["imu"].data.shape == (1, 7) and streams["imu"].data[0, 0] == 1.0 and streams["imu"].data[0, 6] == 1.0
    assert s.alive

def test_lsl_sensor_receives_matching_outlet():
    info = pylsl.StreamInfo("SiFiBand-EMG (TEST1)", "EMG", 8, 2000, pylsl.cf_float32, "test_sifi_emg")
    out = pylsl.StreamOutlet(info)
    got = []
    s = SifiLslSensor("arm_L", match="TEST1")
    s.start(got.append)
    t0 = time.monotonic()
    while not got and time.monotonic() - t0 < 5:
        out.push_chunk(np.random.rand(20, 8).astype(np.float32).tolist())
        time.sleep(0.05)
    s.stop()
    assert got and got[0].stream == "emg" and got[0].data.shape[1] == 8
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/hub/test_sifi.py -q`
Expected: FAIL with ImportError

- [ ] **Step 3: Implement sifi.py**

```python
from __future__ import annotations
import json, socket, threading, time
import numpy as np
from ..types import Sample
from .base import Sensor

EMG_KEYS = [f"emg{i}" for i in range(8)]
IMU_KEYS = ["qw", "qx", "qy", "qz", "ax", "ay", "az"]

def packet_to_sample(name: str, pkt: dict, t: float) -> Sample | None:
    ptype = pkt.get("packet_type")
    data = pkt.get("data") or {}
    if ptype == "emg_armband" and all(k in data for k in EMG_KEYS):
        arr = np.column_stack([np.asarray(data[k], dtype=np.float32) for k in EMG_KEYS])
        return Sample(name, "emg", t, arr, float(pkt.get("sample_rate") or 2000.0))
    if ptype == "imu" and all(k in data for k in IMU_KEYS):
        arr = np.column_stack([np.asarray(data[k], dtype=np.float32) for k in IMU_KEYS])
        return Sample(name, "imu", t, arr, float(pkt.get("sample_rate") or 50.0))
    return None

class SifiUdpSensor(Sensor):
    def __init__(self, name: str, port: int, host: str = "127.0.0.1"):
        super().__init__(name)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((host, port))
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self._thread = None

    def start(self, on_sample):
        super().start(on_sample)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        super().stop()
        if self._thread:
            self._thread.join(timeout=1.0)
        self.sock.close()

    def _run(self):
        buf = b""
        while self.running:
            try:
                chunk, _ = self.sock.recvfrom(65536)
            except socket.timeout:
                continue
            except OSError:
                break
            buf += chunk
            while True:
                buf = buf.lstrip()
                if not buf:
                    break
                try:
                    obj, idx = json.JSONDecoder().raw_decode(buf.decode("utf-8", errors="ignore"))
                except ValueError:
                    break
                buf = buf[len(buf.decode("utf-8", errors="ignore")[:idx].encode("utf-8")):]
                s = packet_to_sample(self.name, obj, time.monotonic())
                if s is not None:
                    self._emit(s)

class SifiLslSensor(Sensor):
    def __init__(self, name: str, match: str):
        super().__init__(name)
        self.match = match
        self._thread = None

    def start(self, on_sample):
        super().start(on_sample)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        super().stop()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _run(self):
        import pylsl
        inlets = []
        while self.running and not inlets:
            for info in pylsl.resolve_streams(wait_time=1.0):
                if self.match in info.name() or self.match in info.source_id():
                    n = info.channel_count()
                    stream = "emg" if n == 8 else "imu" if n == 7 else None
                    if stream:
                        inlets.append((stream, pylsl.StreamInlet(info, max_chunklen=64), float(info.nominal_srate())))
        while self.running:
            got_any = False
            for stream, inlet, rate in inlets:
                chunk, ts = inlet.pull_chunk(timeout=0.0)
                if ts:
                    got_any = True
                    self._emit(Sample(self.name, stream, time.monotonic(), np.asarray(chunk, dtype=np.float32), rate))
            if not got_any:
                time.sleep(0.005)
```

- [ ] **Step 4: Run test**

Run: `.venv/bin/python -m pytest tests/hub/test_sifi.py -q`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add hub/sensors/sifi.py tests/hub/test_sifi.py
git commit -m "feat(hub): SiFiBand UDP JSON and LSL sensors"
```

---

### Task 11: Muse sensor, EEG features, optics features (fNIRS and PPG)

**Files:**
- Create: `hub/sensors/muse.py`, `hub/features/eeg.py`, `hub/features/optics.py`
- Test: `tests/hub/test_muse.py`, `tests/hub/test_eeg.py`, `tests/hub/test_optics.py`

**Interfaces:**
- `MuseLslSensor(name="head", match="Muse")`: resolves LSL streams whose name starts with `Muse-EEG`, `Muse-ACCGYRO`, `Muse-OPTICS` (OpenMuse naming), emits `Sample(stream="eeg")` (4 or 8 ch, 256 Hz), `Sample(stream="accgyro")` (6 ch, 52 Hz), `Sample(stream="optics")` (4, 8 or 16 ch, 64 Hz).
- `EegFeatures(fs=256, feature_rate=50, calibration=None)`: `push((n,4+), t)`, `frame(t)`, `events()` (none). Addresses: `/head/eeg/rel/{delta,theta,alpha,beta,gamma}/{L,R}` (relative band power, 0 to 1), `/head/eeg/band/{...}/{L,R}` (the same after a 60 s running baseline), `/head/eeg/alpha_asym` (baseline of R minus L relative alpha), `/head/eeg/quality` (1 when the 2 s peak-to-peak is below 200 microvolts, falling to 0 at 1000). Bands: delta 1-4, theta 4-8, alpha 8-13, beta 13-30, gamma 30-45 Hz. Left = mean of channels 0 and 1, right = mean of 2 and 3. PSD via Welch over a 2 s buffer, recomputed every 0.1 s.
- `OpticsFeatures(fs=64, feature_rate=50, calibration=None)`: `push((n,16), t)`. Channel order per OpenMuse: index 2, 3, 6, 7 are IR; 0, 1, 4, 5 are NIR. With 4 or 8 channels use the first two as IR and NIR. Addresses: `/head/ppg/hr` (heart rate mapped 40 to 140 bpm onto 0 to 1), `/head/ppg/hrv` (RMSSD ms over the last 20 beats, mapped 0 to 200 ms), `/head/ppg/phase`, `/head/fnirs/hbo`, `/head/fnirs/hbr` (baseline-normalised over 120 s, from minus log of the IR and NIR means low-passed at 0.1 Hz). Event `/head/ppg/beat` args `[period_s]`.

- [ ] **Step 1: Write the failing tests**

`tests/hub/test_muse.py`:
```python
import time
import numpy as np
import pylsl
from microcosmos_hub.sensors.muse import MuseLslSensor

def test_muse_sensor_maps_streams():
    outs = [pylsl.StreamOutlet(pylsl.StreamInfo("Muse-EEG (T)", "EEG", 4, 256, pylsl.cf_float32, "t_eeg")),
            pylsl.StreamOutlet(pylsl.StreamInfo("Muse-ACCGYRO (T)", "ACCGYRO", 6, 52, pylsl.cf_float32, "t_acc")),
            pylsl.StreamOutlet(pylsl.StreamInfo("Muse-OPTICS (T)", "PPG", 16, 64, pylsl.cf_float32, "t_opt"))]
    got = []
    s = MuseLslSensor("head", match="(T)")
    s.start(got.append)
    t0 = time.monotonic()
    while len({g.stream for g in got}) < 3 and time.monotonic() - t0 < 6:
        for o, n in zip(outs, (4, 6, 16)):
            o.push_chunk(np.random.rand(8, n).astype(np.float32).tolist())
        time.sleep(0.05)
    s.stop()
    assert {g.stream for g in got} == {"eeg", "accgyro", "optics"}
```

`tests/hub/test_eeg.py`:
```python
import numpy as np
from microcosmos_hub.features.eeg import EegFeatures

def test_alpha_dominates_for_10hz_signal():
    fs = 256
    e = EegFeatures(fs=fs)
    rng = np.random.default_rng(0)
    t = 0.0
    for i in range(50 * 6):
        n = fs // 50
        tt = t + np.arange(n) / fs
        x = 30 * np.sin(2 * np.pi * 10 * tt)[:, None] + rng.normal(0, 3, (n, 4))
        t += n / fs
        e.push(x, t)
        f = e.frame(t)
    rel = {b: f[f"/head/eeg/rel/{b}/L"] for b in ("delta", "theta", "alpha", "beta", "gamma")}
    assert max(rel, key=rel.get) == "alpha"
    assert f["/head/eeg/quality"] > 0.9
    assert 0 <= f["/head/eeg/band/alpha/R"] <= 1 and 0 <= f["/head/eeg/alpha_asym"] <= 1
```

`tests/hub/test_optics.py`:
```python
import numpy as np
from microcosmos_hub.features.optics import OpticsFeatures

def test_heart_rate_from_ir_pulse():
    fs = 64
    o = OpticsFeatures(fs=fs)
    rng = np.random.default_rng(0)
    t = 0.0
    events = []
    for i in range(50 * 30):
        n = 1 if i % 50 else 2
        tt = t + np.arange(n) / fs
        x = 1000 + rng.normal(0, 0.5, (n, 16))
        for c in (2, 3, 6, 7):
            x[:, c] += 20 * np.sin(2 * np.pi * 1.2 * tt)
        t += n / fs
        o.push(x, t)
        f = o.frame(t)
        events += o.events()
    beats = [e for e in events if e.address == "/head/ppg/beat"]
    assert len(beats) > 20
    assert abs(f["/head/ppg/hr"] - (72 - 40) / 100) < 0.05
    assert 0 <= f["/head/fnirs/hbo"] <= 1 and 0 <= f["/head/ppg/phase"] <= 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/hub/test_muse.py tests/hub/test_eeg.py tests/hub/test_optics.py -q`
Expected: FAIL with ImportError

- [ ] **Step 3: Implement muse.py**

```python
from __future__ import annotations
import threading, time
import numpy as np
from ..types import Sample
from .base import Sensor

KINDS = {"Muse-EEG": "eeg", "Muse-ACCGYRO": "accgyro", "Muse-OPTICS": "optics"}

class MuseLslSensor(Sensor):
    def __init__(self, name: str = "head", match: str = "Muse"):
        super().__init__(name)
        self.match = match
        self._thread = None

    def start(self, on_sample):
        super().start(on_sample)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        super().stop()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _run(self):
        import pylsl
        inlets = []
        while self.running and not inlets:
            for info in pylsl.resolve_streams(wait_time=1.0):
                nm = info.name()
                if self.match not in nm:
                    continue
                for prefix, stream in KINDS.items():
                    if nm.startswith(prefix):
                        inlets.append((stream, pylsl.StreamInlet(info, max_chunklen=64), float(info.nominal_srate())))
        while self.running:
            got = False
            for stream, inlet, rate in inlets:
                chunk, ts = inlet.pull_chunk(timeout=0.0)
                if ts:
                    got = True
                    self._emit(Sample(self.name, stream, time.monotonic(), np.asarray(chunk, dtype=np.float32), rate))
            if not got:
                time.sleep(0.005)
```

- [ ] **Step 4: Implement eeg.py**

```python
from __future__ import annotations
import numpy as np
from scipy import signal
from ..calibration import Calibration
from .dsp import OnePole, RunningBaseline, clamp01

BANDS = {"delta": (1, 4), "theta": (4, 8), "alpha": (8, 13), "beta": (13, 30), "gamma": (30, 45)}

class EegFeatures:
    def __init__(self, fs: float = 256, feature_rate: float = 50, calibration: Calibration | None = None):
        self.fs = fs
        self.buf = np.zeros((int(2 * fs), 4))
        self.filled = 0
        self.last_psd_t = -1.0
        self.rel = {(b, h): 0.2 for b in BANDS for h in "LR"}
        self.smooth = {k: OnePole(feature_rate, 1.0, initial=0.2) for k in self.rel}
        self.base = {k: RunningBaseline(feature_rate, 60.0) for k in self.rel}
        self.asym_base = RunningBaseline(feature_rate, 60.0)
        self.quality = 1.0

    def push(self, data, t: float) -> None:
        x = np.asarray(data, dtype=float)
        if x.ndim != 2 or x.shape[1] < 4 or len(x) == 0:
            return
        x = x[:, :4]
        n = len(x)
        if n >= len(self.buf):
            self.buf[:] = x[-len(self.buf):]
        else:
            self.buf = np.roll(self.buf, -n, axis=0)
            self.buf[-n:] = x
        self.filled = min(len(self.buf), self.filled + n)

    def _update_psd(self):
        if self.filled < self.fs:
            return
        x = self.buf - self.buf.mean(axis=0)
        f, p = signal.welch(x, fs=self.fs, nperseg=min(256, len(x)), axis=0)
        total = p[(f >= 1) & (f <= 45)].sum(axis=0) + 1e-12
        for b, (lo, hi) in BANDS.items():
            bp = p[(f >= lo) & (f < hi)].sum(axis=0) / total
            self.rel[(b, "L")] = float(bp[:2].mean())
            self.rel[(b, "R")] = float(bp[2:4].mean())
        ptp = np.ptp(x, axis=0).max()
        self.quality = clamp01(1.0 - (ptp - 200.0) / 800.0)

    def frame(self, t: float) -> dict:
        if t - self.last_psd_t >= 0.1:
            self.last_psd_t = t
            self._update_psd()
        out = {}
        for (b, h), v in self.rel.items():
            s = float(self.smooth[(b, h)].process(np.array([v]))[0])
            out[f"/head/eeg/rel/{b}/{h}"] = clamp01(s)
            out[f"/head/eeg/band/{b}/{h}"] = self.base[(b, h)].update(s)
        out["/head/eeg/alpha_asym"] = self.asym_base.update(out["/head/eeg/rel/alpha/R"] - out["/head/eeg/rel/alpha/L"])
        out["/head/eeg/quality"] = self.quality
        return out

    def events(self):
        return []
```

- [ ] **Step 5: Implement optics.py**

```python
from __future__ import annotations
from collections import deque
import numpy as np
from ..types import Event
from ..calibration import Calibration
from .dsp import SosFilter, bandpass_sos, lowpass_sos, OnePole, RunningBaseline, clamp01

IR_16, NIR_16 = (2, 3, 6, 7), (0, 1, 4, 5)

class OpticsFeatures:
    def __init__(self, fs: float = 64, feature_rate: float = 50, calibration: Calibration | None = None):
        self.fs = fs
        self.bp = SosFilter(bandpass_sos(fs, 0.7, 3.0), 1)
        self.lp_hbo = SosFilter(lowpass_sos(fs, 0.1), 1)
        self.lp_hbr = SosFilter(lowpass_sos(fs, 0.1), 1)
        self.hbo_base = RunningBaseline(feature_rate, 120.0)
        self.hbr_base = RunningBaseline(feature_rate, 120.0)
        self.hbo = self.hbr = 0.0
        self.prev = 0.0; self.prev_d = 0.0
        self.peak_max = OnePole(fs, 3.0, initial=1.0)
        self.last_beat = None
        self.periods = deque(maxlen=20)
        self.hr = OnePole(feature_rate, 3.0, initial=70.0)
        self.t_sample = 0.0
        self._events: list[Event] = []

    def push(self, data, t: float) -> None:
        x = np.asarray(data, dtype=float)
        if x.ndim != 2 or len(x) == 0:
            return
        c = x.shape[1]
        ir = x[:, list(IR_16)].mean(axis=1) if c >= 16 else x[:, 0]
        nir = x[:, list(NIR_16)].mean(axis=1) if c >= 16 else x[:, min(1, c - 1)]
        self.hbo = float(self.lp_hbo.process(-np.log(np.maximum(ir, 1e-6)))[-1])
        self.hbr = float(self.lp_hbr.process(-np.log(np.maximum(nir, 1e-6)))[-1])
        p = self.bp.process(ir)
        n = len(p)
        for i in range(n):
            ts = t - (n - 1 - i) / self.fs
            v = p[i]
            self.peak_max.process(np.array([abs(v)]))
            d = v - self.prev
            # a beat is a local maximum above 30 percent of the running peak level, at least 0.33 s after the last
            if self.prev_d > 0 and d <= 0 and self.prev > 0.3 * float(self.peak_max.value) and (self.last_beat is None or ts - self.last_beat > 0.33):
                if self.last_beat is not None:
                    per = ts - self.last_beat
                    if 0.33 < per < 2.0:
                        self.periods.append(per)
                        self._events.append(Event("/head/ppg/beat", ts, [float(per)]))
                self.last_beat = ts
            self.prev, self.prev_d = v, d
        self.t_sample = t

    def frame(self, t: float) -> dict:
        if self.periods:
            bpm = 60.0 / float(np.mean(self.periods))
            hr = float(self.hr.process(np.array([bpm]))[0])
        else:
            hr = float(self.hr.value)
        rmssd = float(np.sqrt(np.mean(np.diff(self.periods) ** 2)) * 1000) if len(self.periods) > 2 else 0.0
        per = float(np.mean(self.periods)) if self.periods else 1.0
        phase = ((t - self.last_beat) / per) % 1.0 if self.last_beat is not None else 0.0
        return {"/head/ppg/hr": clamp01((hr - 40) / 100), "/head/ppg/hrv": clamp01(rmssd / 200),
                "/head/ppg/phase": clamp01(phase),
                "/head/fnirs/hbo": self.hbo_base.update(self.hbo), "/head/fnirs/hbr": self.hbr_base.update(self.hbr)}

    def events(self) -> list[Event]:
        ev, self._events = self._events, []
        return ev
```

- [ ] **Step 6: Run tests**

Run: `.venv/bin/python -m pytest tests/hub/test_muse.py tests/hub/test_eeg.py tests/hub/test_optics.py -q`
Expected: 3 passed

- [ ] **Step 7: Commit**

```bash
git add hub/sensors/muse.py hub/features/eeg.py hub/features/optics.py tests/hub/test_muse.py tests/hub/test_eeg.py tests/hub/test_optics.py
git commit -m "feat(hub): Muse LSL sensor with EEG band, fNIRS and PPG features"
```

---

### Task 12: Camera sensor and features

**Files:**
- Create: `hub/sensors/camera.py`, `hub/features/cam.py`
- Test: `tests/hub/test_cam.py`

**Interfaces:**
- `CameraSensor(name="cam", device=0, width=80, height=60, fps=15)`: OpenCV capture on a thread; each frame is converted to grayscale, resized to (width, height), and emitted as `Sample(stream="frame", data shape (1, height*width) float32 in 0..255, rate=fps)`. If the device cannot be opened, `start` logs a warning and the sensor stays not alive.
- `CamFeatures(width=80, height=60, feature_rate=50, calibration=None)`: `push`, `frame`, `events`. Addresses: `/cam/qom/{fast,mid,slow}` (mean absolute frame difference divided by 255, then calibration), `/cam/motion/x`, `/cam/motion/y` (centroid of the difference image, 0 to 1). No pose landmarks in this version; the spec's pose features are deferred and noted in the README.

- [ ] **Step 1: Write the failing test**

`tests/hub/test_cam.py`:
```python
import numpy as np
from microcosmos_hub.features.cam import CamFeatures

def test_frame_difference_qom_and_centroid():
    c = CamFeatures(width=80, height=60)
    cal_max = None
    yy, xx = np.mgrid[0:60, 0:80]
    t = 0.0
    for i in range(60):
        t += 0.1
        cx = 20 if i % 2 == 0 else 60
        img = (np.exp(-((xx - cx) ** 2 + (yy - 30) ** 2) / 30.0) * 255).astype(np.float32).ravel()[None, :]
        c.push(img, t)
        f = c.frame(t)
    assert f["/cam/qom/fast"] > 0.02
    assert 0.3 < f["/cam/motion/x"] < 0.7 and 0.4 < f["/cam/motion/y"] < 0.6
    for i in range(60):
        t += 0.1
        c.push(img, t)
        f = c.frame(t)
    assert f["/cam/qom/fast"] < 0.001
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/hub/test_cam.py -q`
Expected: FAIL with ImportError

- [ ] **Step 3: Implement cam.py and camera.py**

`hub/features/cam.py`:
```python
from __future__ import annotations
import numpy as np
from ..calibration import Calibration
from .dsp import Ladder, clamp01

class CamFeatures:
    def __init__(self, width: int = 80, height: int = 60, feature_rate: float = 50, calibration: Calibration | None = None):
        self.w, self.h = width, height
        self.cal = calibration or Calibration.empty()
        self.prev = None
        self.motion = 0.0
        self.cx = self.cy = 0.5
        self.ladder = Ladder(feature_rate)

    def push(self, data, t: float) -> None:
        x = np.asarray(data, dtype=float).reshape(-1)[-self.w * self.h:]
        if x.size != self.w * self.h:
            return
        img = x.reshape(self.h, self.w)
        if self.prev is not None:
            d = np.abs(img - self.prev)
            self.motion = float(d.mean() / 255.0)
            s = d.sum()
            if s > 1e-6:
                yy, xx = np.mgrid[0:self.h, 0:self.w]
                self.cx = float((d * xx).sum() / s / max(self.w - 1, 1))
                self.cy = float((d * yy).sum() / s / max(self.h - 1, 1))
        self.prev = img

    def frame(self, t: float) -> dict:
        raw = self.cal.normalize("/cam/qom/fast", self.motion) if "/cam/qom/fast" in self.cal.max else self.motion
        fast, mid, slow = self.ladder.process(raw)
        return {"/cam/qom/fast": clamp01(fast), "/cam/qom/mid": clamp01(mid), "/cam/qom/slow": clamp01(slow),
                "/cam/motion/x": clamp01(self.cx), "/cam/motion/y": clamp01(self.cy)}

    def events(self):
        return []
```

`hub/sensors/camera.py`:
```python
from __future__ import annotations
import logging, threading, time
import numpy as np
from ..types import Sample
from .base import Sensor

log = logging.getLogger(__name__)

class CameraSensor(Sensor):
    def __init__(self, name: str = "cam", device: int = 0, width: int = 80, height: int = 60, fps: float = 15):
        super().__init__(name)
        self.device, self.w, self.h, self.fps = device, width, height, fps
        self._thread = None

    def start(self, on_sample):
        super().start(on_sample)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        super().stop()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _run(self):
        try:
            import cv2
        except ImportError:
            log.warning("opencv not available; camera disabled")
            return
        cap = cv2.VideoCapture(self.device)
        if not cap.isOpened():
            log.warning("camera %s could not be opened", self.device)
            return
        period = 1.0 / self.fps
        while self.running:
            t0 = time.monotonic()
            ok, frame = cap.read()
            if ok:
                g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                g = cv2.resize(g, (self.w, self.h), interpolation=cv2.INTER_AREA)
                self._emit(Sample(self.name, "frame", time.monotonic(), g.astype(np.float32).ravel()[None, :], self.fps))
            dt = period - (time.monotonic() - t0)
            if dt > 0:
                time.sleep(dt)
        cap.release()
```

- [ ] **Step 4: Run test**

Run: `.venv/bin/python -m pytest tests/hub/test_cam.py -q`
Expected: 1 passed

- [ ] **Step 5: Commit**

```bash
git add hub/sensors/camera.py hub/features/cam.py tests/hub/test_cam.py
git commit -m "feat(hub): camera sensor and frame-difference features"
```

---

### Task 13: Set list, scene runner, clench trigger

**Files:**
- Create: `hub/setlist.py`, `setlists/default.yaml`
- Test: `tests/hub/test_setlist.py`

**Interfaces:**
- `SceneSpec(name, duration, crossfade=4.0, requires=(), trigger_allowed=True, visual="dark", ghost=None)`; `SetList(name, scenes: list[SceneSpec])` with `SetList.load(path)`.
- `SceneRunner(setlist, send: Callable[[str, *args], None], now: Callable[[], float])`: `start()`, `next()`, `prev()`, `toggle_pause()`, `goto(index)`, `tick()`, properties `index`, `current -> SceneSpec | None`, `elapsed`, `progress`, `paused`, `finished`; `state() -> dict` with keys `index, name, elapsed, duration, progress, paused, finished, scenes` (list of names). `send` is called with `("exit", crossfade)` for the outgoing scene, `("load", name)` for the incoming, and `("progress", p)` on each tick. When a scene's duration elapses, the runner advances; after the last scene it sets `finished` and stops sending progress.
- `ClenchTrigger(threshold, hold_s=2.0, lockout_s=20.0, refractory_s=5.0)`: `update(t, frame, scene_elapsed) -> bool`. Value is the mean of `/arm/L/emg/total/fast` and `/arm/R/emg/total/fast`. Fires once when the value has been at or above threshold for at least `hold_s` and then drops below half the threshold, provided `scene_elapsed >= lockout_s` and at least `refractory_s` since the last fire. Also exposes `held_s` (how long the current clench has lasted, 0 when not clenching) for the control page meter.

- [ ] **Step 1: Write the failing test**

`tests/hub/test_setlist.py`:
```python
from pathlib import Path
from microcosmos_hub.setlist import SetList, SceneRunner, ClenchTrigger, SceneSpec

ROOT = Path(__file__).resolve().parents[2]

def test_load_default_setlist():
    sl = SetList.load(ROOT / "setlists" / "default.yaml")
    assert sl.scenes and sl.scenes[0].name == "sandbox"
    assert all(s.duration > 0 for s in sl.scenes)

def test_runner_advances_on_timer_and_manual():
    sl = SetList("t", [SceneSpec("a", 2.0, crossfade=1.0), SceneSpec("b", 2.0), SceneSpec("c", 2.0)])
    sent = []
    clock = [0.0]
    r = SceneRunner(sl, lambda *a: sent.append(a), now=lambda: clock[0])
    r.start()
    assert sent[-1] == ("load", "a")
    clock[0] = 1.0; r.tick()
    assert sent[-1][0] == "progress" and abs(sent[-1][1] - 0.5) < 1e-9
    clock[0] = 2.1; r.tick()
    assert ("exit", 1.0) in sent and sent[-1] == ("load", "b") and r.index == 1
    r.next()
    assert r.current.name == "c"
    r.prev()
    assert r.current.name == "b"
    r.toggle_pause(); clock[0] = 10.0; r.tick()
    assert r.paused and r.index == 1
    r.toggle_pause(); clock[0] = 20.0; r.tick(); clock[0] = 30.0; r.tick()
    assert r.finished and r.index == 2
    st = r.state()
    assert st["scenes"] == ["a", "b", "c"] and st["name"] == "c"

def test_clench_trigger_fires_only_after_hold_and_release():
    tr = ClenchTrigger(threshold=0.5, hold_s=1.0, lockout_s=5.0, refractory_s=2.0)
    hi = {"/arm/L/emg/total/fast": 0.8, "/arm/R/emg/total/fast": 0.8}
    lo = {"/arm/L/emg/total/fast": 0.1, "/arm/R/emg/total/fast": 0.1}
    # short clench: no fire
    assert not any(tr.update(t, hi, 10) for t in (0.0, 0.2, 0.4))
    assert not tr.update(0.6, lo, 10)
    # long clench during lockout: no fire
    for t in (1.0, 1.5, 2.2):
        tr.update(t, hi, 3)
    assert not tr.update(2.4, lo, 3)
    # long clench after lockout: fires on release, once
    for t in (5.0, 5.5, 6.2):
        assert not tr.update(t, hi, 10)
    assert tr.held_s >= 1.0
    assert tr.update(6.4, lo, 10)
    assert not tr.update(6.5, lo, 10)
    # refractory
    for t in (7.0, 7.5, 8.2):
        tr.update(t, hi, 12)
    assert not tr.update(8.3, lo, 12)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/hub/test_setlist.py -q`
Expected: FAIL with ImportError

- [ ] **Step 3: Write setlists/default.yaml**

```yaml
name: default
scenes:
  - {name: sandbox,          duration: 120, crossfade: 4, requires: [],          trigger_allowed: true,  visual: trace}
  - {name: tension-spectrum, duration: 300, crossfade: 8, requires: [arm_L, arm_R], trigger_allowed: true, visual: spectrum}
  - {name: struck-body,      duration: 300, crossfade: 6, requires: [arm_L, arm_R, mic], trigger_allowed: true, visual: dark}
  - {name: pendulum,         duration: 300, crossfade: 8, requires: [arm_L, arm_R], trigger_allowed: true, visual: physical}
  - {name: automaton,        duration: 300, crossfade: 6, requires: [arm_L, arm_R, mic], trigger_allowed: true, visual: automaton}
  - {name: ecosystem,        duration: 420, crossfade: 12, requires: [arm_L, arm_R], trigger_allowed: true, visual: population}
  - {name: ghost,            duration: 300, crossfade: 8, requires: [arm_L, arm_R], trigger_allowed: true, visual: trace, ghost: recordings/ghost}
  - {name: slow-tide,        duration: 420, crossfade: 12, requires: [head], trigger_allowed: true, visual: dark}
```

- [ ] **Step 4: Implement setlist.py**

```python
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
import yaml

@dataclass
class SceneSpec:
    name: str
    duration: float
    crossfade: float = 4.0
    requires: tuple = ()
    trigger_allowed: bool = True
    visual: str = "dark"
    ghost: str | None = None

@dataclass
class SetList:
    name: str
    scenes: list = field(default_factory=list)

    @classmethod
    def load(cls, path) -> "SetList":
        raw = yaml.safe_load(Path(path).read_text()) or {}
        scenes = [SceneSpec(name=s["name"], duration=float(s["duration"]), crossfade=float(s.get("crossfade", 4.0)),
                            requires=tuple(s.get("requires", [])), trigger_allowed=bool(s.get("trigger_allowed", True)),
                            visual=s.get("visual", "dark"), ghost=s.get("ghost")) for s in raw.get("scenes", [])]
        return cls(name=raw.get("name", Path(path).stem), scenes=scenes)

class SceneRunner:
    def __init__(self, setlist: SetList, send: Callable, now: Callable[[], float]):
        self.setlist, self.send, self.now = setlist, send, now
        self.index = -1
        self.t_start = 0.0
        self.paused = False
        self.pause_t = 0.0
        self.finished = False

    @property
    def current(self) -> SceneSpec | None:
        return self.setlist.scenes[self.index] if 0 <= self.index < len(self.setlist.scenes) else None

    @property
    def elapsed(self) -> float:
        if self.current is None:
            return 0.0
        return (self.pause_t if self.paused else self.now()) - self.t_start

    @property
    def progress(self) -> float:
        c = self.current
        return min(1.0, self.elapsed / c.duration) if c and c.duration > 0 else 0.0

    def start(self) -> None:
        self.goto(0)

    def goto(self, index: int) -> None:
        if not (0 <= index < len(self.setlist.scenes)):
            return
        if self.current is not None:
            self.send("exit", self.current.crossfade)
        self.index = index
        self.t_start = self.now()
        self.paused = False
        self.finished = False
        self.send("load", self.current.name)

    def next(self) -> None:
        if self.index + 1 < len(self.setlist.scenes):
            self.goto(self.index + 1)
        else:
            self.finished = True

    def prev(self) -> None:
        self.goto(max(0, self.index - 1))

    def toggle_pause(self) -> None:
        if self.paused:
            self.t_start += self.now() - self.pause_t
            self.paused = False
        else:
            self.pause_t = self.now()
            self.paused = True

    def tick(self) -> None:
        c = self.current
        if c is None or self.paused or self.finished:
            return
        if self.elapsed >= c.duration:
            self.next()
            return
        self.send("progress", self.progress)

    def state(self) -> dict:
        c = self.current
        return {"index": self.index, "name": c.name if c else None, "elapsed": round(self.elapsed, 1),
                "duration": c.duration if c else 0, "progress": round(self.progress, 3), "paused": self.paused,
                "finished": self.finished, "scenes": [s.name for s in self.setlist.scenes],
                "visual": c.visual if c else "dark"}

class ClenchTrigger:
    L, R = "/arm/L/emg/total/fast", "/arm/R/emg/total/fast"

    def __init__(self, threshold: float, hold_s: float = 2.0, lockout_s: float = 20.0, refractory_s: float = 5.0):
        self.threshold, self.hold_s, self.lockout_s, self.refractory_s = threshold, hold_s, lockout_s, refractory_s
        self.above_since = None
        self.held_s = 0.0
        self.last_fire = -1e9

    def update(self, t: float, frame: dict, scene_elapsed: float) -> bool:
        v = (frame.get(self.L, 0.0) + frame.get(self.R, 0.0)) / 2.0
        fired = False
        if v >= self.threshold:
            if self.above_since is None:
                self.above_since = t
            self.held_s = t - self.above_since
        elif v < self.threshold * 0.5:
            if self.above_since is not None and self.held_s >= self.hold_s \
                    and scene_elapsed >= self.lockout_s and t - self.last_fire >= self.refractory_s:
                fired = True
                self.last_fire = t
            self.above_since = None
            self.held_s = 0.0
        return fired
```

- [ ] **Step 5: Run test**

Run: `.venv/bin/python -m pytest tests/hub/test_setlist.py -q`
Expected: 3 passed

- [ ] **Step 6: Commit**

```bash
git add hub/setlist.py setlists/default.yaml tests/hub/test_setlist.py
git commit -m "feat(hub): set list, scene runner and clench trigger"
```

---

### Task 14: Ghost source

**Files:**
- Create: `hub/ghost.py`
- Test: `tests/hub/test_ghost.py`

**Interfaces:**
- `GhostSource(session_dir, feature_rate=50, window_s=10)`: loads the session's frames via `SessionReader.frames()`. `update(t_elapsed: float, frame: dict) -> dict` returns the logged frame nearest to `t_elapsed` (wrapping around the log length) with every address prefixed by `/ghost`, restricted to addresses under `/arm`, `/body`, `/head`, `/cam`, `/mic`, plus `/ghost/coherence`: the windowed Pearson correlation between the live `/body/qom/mid` and the ghost's `/ghost/body/qom/mid` mapped to 0 to 1 (0.5 when undefined). If the log has no frames, returns `{}`.

- [ ] **Step 1: Write the failing test**

`tests/hub/test_ghost.py`:
```python
import numpy as np
from microcosmos_hub.log import SessionWriter
from microcosmos_hub.ghost import GhostSource

def test_ghost_remaps_and_correlates(tmp_path):
    w = SessionWriter(tmp_path / "g")
    names = ["/body/qom/mid", "/arm/L/emg/env/0", "/hub/scene/progress"]
    for i in range(500):
        t = i * 0.02
        w.write_frame(t, names, [0.5 + 0.4 * np.sin(2 * np.pi * 0.5 * t), 0.3, t / 10])
    w.close()
    g = GhostSource(tmp_path / "g", window_s=2)
    out = {}
    for i in range(500):
        t = i * 0.02
        live = {"/body/qom/mid": 0.5 + 0.4 * np.sin(2 * np.pi * 0.5 * t)}
        out = g.update(t, live)
    assert "/ghost/body/qom/mid" in out and "/ghost/arm/L/emg/env/0" in out
    assert "/ghost/hub/scene/progress" not in out
    assert out["/ghost/coherence"] > 0.95
    out2 = g.update(20.0, {"/body/qom/mid": 0.5})   # wraps around a 10 s log
    assert "/ghost/body/qom/mid" in out2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/hub/test_ghost.py -q`
Expected: FAIL with ImportError

- [ ] **Step 3: Implement ghost.py**

```python
from __future__ import annotations
from collections import deque
import numpy as np
from .log import SessionReader
from .features.dsp import clamp01

PREFIXES = ("/arm", "/body", "/head", "/cam", "/mic")

class GhostSource:
    def __init__(self, session_dir, feature_rate: float = 50, window_s: float = 10.0):
        names, arr = SessionReader(session_dir).frames()
        keep = [i for i, n in enumerate(names) if n.startswith(PREFIXES)]
        self.names = ["/ghost" + names[i] for i in keep]
        self.cols = [i + 1 for i in keep]
        self.t = arr[:, 0] - (arr[0, 0] if len(arr) else 0.0)
        self.arr = arr
        n = int(feature_rate * window_s)
        self.live, self.ghost = deque(maxlen=n), deque(maxlen=n)

    def update(self, t_elapsed: float, frame: dict) -> dict:
        if len(self.arr) == 0 or not self.names:
            return {}
        span = float(self.t[-1]) if self.t[-1] > 0 else 1.0
        tt = t_elapsed % span
        i = int(np.searchsorted(self.t, tt))
        i = min(max(i, 0), len(self.arr) - 1)
        row = self.arr[i]
        out = {n: float(row[c]) for n, c in zip(self.names, self.cols)}
        coh = 0.5
        if "/body/qom/mid" in frame and "/ghost/body/qom/mid" in out:
            self.live.append(frame["/body/qom/mid"]); self.ghost.append(out["/ghost/body/qom/mid"])
            if len(self.live) > 10 and np.std(self.live) > 1e-6 and np.std(self.ghost) > 1e-6:
                coh = float((np.corrcoef(self.live, self.ghost)[0, 1] + 1) / 2)
        out["/ghost/coherence"] = clamp01(coh)
        return out
```

- [ ] **Step 4: Run test**

Run: `.venv/bin/python -m pytest tests/hub/test_ghost.py -q`
Expected: 1 passed

- [ ] **Step 5: Commit**

```bash
git add hub/ghost.py tests/hub/test_ghost.py
git commit -m "feat(hub): ghost source replaying logged features as a second body"
```

---

### Task 15: Control server and page

**Files:**
- Create: `hub/control/__init__.py`, `hub/control/server.py`, `hub/control/static/index.html`
- Test: `tests/hub/test_control.py`

**Interfaces:**
- `ControlServer(http_port, ws_port, static_dir, on_command: Callable[[dict], None])` with `start()` (returns once both servers listen; `http_port` and `ws_port` attributes hold the bound ports, so 0 works in tests), `broadcast(state: dict)` (thread-safe, JSON-encodes and sends to every client), `stop()`. Any text message from a client is parsed as JSON and passed to `on_command`.
- The page connects to `ws://<host>:<http_port + 1>/` and expects state dicts shaped as in Task 16: `{"t", "frame": {addr: value}, "events": [[addr, t, args], ...], "runner": {...}, "alive": {sensor: bool}, "trigger": {"held": s, "hold": s, "threshold": v}, "sc": {"alive": bool, "state": {...}}, "calibration": {"phase": name|null, "file": path|null}, "recording": dir|null}`. It sends `{"cmd": "next"|"prev"|"pause"|"goto", "index": i}`, `{"cmd": "calibrate"}`, `{"cmd": "record", "on": bool}`.

- [ ] **Step 1: Write the failing test**

`tests/hub/test_control.py`:
```python
import asyncio, json, time
from pathlib import Path
from microcosmos_hub.control.server import ControlServer

STATIC = Path(__file__).resolve().parents[2] / "hub" / "control" / "static"

def test_control_server_broadcasts_and_receives_commands():
    got = []
    srv = ControlServer(http_port=0, ws_port=0, static_dir=STATIC, on_command=got.append)
    srv.start()
    assert srv.http_port > 0 and srv.ws_port > 0

    async def client():
        import websockets
        async with websockets.connect(f"ws://127.0.0.1:{srv.ws_port}") as ws:
            await ws.send(json.dumps({"cmd": "next"}))
            for _ in range(20):
                srv.broadcast({"t": 1.0, "frame": {"/a": 0.5}})
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=0.5)
                    return json.loads(msg)
                except asyncio.TimeoutError:
                    pass
        return None

    msg = asyncio.run(client())
    time.sleep(0.1)
    srv.stop()
    assert msg == {"t": 1.0, "frame": {"/a": 0.5}}
    assert got == [{"cmd": "next"}]

def test_static_page_served():
    import urllib.request
    srv = ControlServer(http_port=0, ws_port=0, static_dir=STATIC, on_command=lambda c: None)
    srv.start()
    body = urllib.request.urlopen(f"http://127.0.0.1:{srv.http_port}/").read().decode()
    srv.stop()
    assert "<title>Microcosmos" in body
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/hub/test_control.py -q`
Expected: FAIL with ImportError

- [ ] **Step 3: Implement server.py**

`hub/control/__init__.py`: empty.

`hub/control/server.py`:
```python
from __future__ import annotations
import asyncio, functools, json, logging, threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)

class ControlServer:
    def __init__(self, http_port: int, ws_port: int, static_dir, on_command: Callable[[dict], None]):
        self.http_port, self.ws_port = http_port, ws_port
        self.static_dir = Path(static_dir)
        self.on_command = on_command
        self.clients = set()
        self.loop = None
        self._ready = threading.Event()
        self._ws_server = None
        self._http = None
        self._threads = []

    def start(self) -> None:
        handler = functools.partial(SimpleHTTPRequestHandler, directory=str(self.static_dir))
        handler.log_message = lambda *a, **k: None
        self._http = ThreadingHTTPServer(("0.0.0.0", self.http_port), handler)
        self.http_port = self._http.server_address[1]
        th = threading.Thread(target=self._http.serve_forever, daemon=True); th.start()
        tw = threading.Thread(target=self._run_ws, daemon=True); tw.start()
        self._threads = [th, tw]
        self._ready.wait(timeout=5.0)

    def _run_ws(self) -> None:
        import websockets
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)

        async def handler(ws):
            self.clients.add(ws)
            try:
                async for msg in ws:
                    try:
                        self.on_command(json.loads(msg))
                    except Exception as e:  # noqa: BLE001
                        log.warning("bad command %r: %s", msg, e)
            finally:
                self.clients.discard(ws)

        async def main():
            self._ws_server = await websockets.serve(handler, "0.0.0.0", self.ws_port)
            self.ws_port = self._ws_server.sockets[0].getsockname()[1]
            self._ready.set()
            await self._ws_server.wait_closed()

        try:
            self.loop.run_until_complete(main())
        except Exception:  # noqa: BLE001
            self._ready.set()

    def broadcast(self, state: dict) -> None:
        if self.loop is None or not self.clients:
            return
        data = json.dumps(state, default=float)

        async def send_all():
            for ws in list(self.clients):
                try:
                    await ws.send(data)
                except Exception:  # noqa: BLE001
                    self.clients.discard(ws)
        asyncio.run_coroutine_threadsafe(send_all(), self.loop)

    def stop(self) -> None:
        if self._http:
            self._http.shutdown()
        if self.loop and self._ws_server:
            self.loop.call_soon_threadsafe(self._ws_server.close)
```

- [ ] **Step 4: Write the page**

`hub/control/static/index.html`:
```html
<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Microcosmos control</title>
<style>
:root{--bg:#0e0f12;--fg:#d8d8d8;--dim:#6a6f7a;--acc:#7fb8ff;--ok:#6fcf97;--bad:#e5735a}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.4 system-ui,sans-serif}
header{display:flex;gap:16px;align-items:center;padding:12px 16px;border-bottom:1px solid #222}
.chip{padding:2px 8px;border-radius:10px;background:#222;color:var(--dim)} .chip.on{background:#1d3b2a;color:var(--ok)}
main{display:grid;grid-template-columns:320px 1fr;gap:16px;padding:16px}
section{background:#15171b;border-radius:8px;padding:12px}
h2{font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:var(--dim);margin:0 0 8px}
button{background:#23262d;color:var(--fg);border:0;border-radius:6px;padding:8px 12px;margin:2px;cursor:pointer}
button.primary{background:var(--acc);color:#000}
ol{margin:0;padding-left:20px} li.cur{color:var(--acc);font-weight:600}
.bar{height:6px;background:#23262d;border-radius:3px;overflow:hidden;margin:2px 0 6px} .bar i{display:block;height:100%;background:var(--acc)}
.meter{display:grid;grid-template-columns:220px 1fr 44px;gap:8px;align-items:center;font-family:ui-monospace,monospace;font-size:12px}
.group{margin-bottom:10px} .group h3{font-size:12px;color:var(--dim);margin:6px 0 2px}
#events{font-family:ui-monospace,monospace;font-size:12px;color:var(--dim);max-height:120px;overflow:auto}
</style></head><body>
<header><strong>Microcosmos</strong><span id="sensors"></span><span class="chip" id="sc">SC</span><span class="chip" id="rec">rec</span><span id="cal" style="color:var(--dim)"></span></header>
<main>
<div>
<section><h2>Set list</h2><div id="scene" style="font-size:20px"></div><div class="bar"><i id="prog" style="width:0"></i></div><div id="time" style="color:var(--dim)"></div>
<div><button onclick="cmd({cmd:'prev'})">prev</button><button class="primary" onclick="cmd({cmd:'next'})">next</button><button onclick="cmd({cmd:'pause'})">pause</button></div>
<ol id="list"></ol></section>
<section style="margin-top:16px"><h2>Trigger</h2><div class="bar"><i id="trig" style="width:0;background:var(--ok)"></i></div><div id="trigtxt" style="color:var(--dim)"></div></section>
<section style="margin-top:16px"><h2>Session</h2><button onclick="cmd({cmd:'calibrate'})">calibrate</button><button onclick="cmd({cmd:'record',on:true})">record</button><button onclick="cmd({cmd:'record',on:false})">stop</button><div id="recdir" style="color:var(--dim);font-size:12px"></div></section>
<section style="margin-top:16px"><h2>Events</h2><div id="events"></div></section>
</div>
<section><h2>Features</h2><div id="meters"></div></section>
</main>
<script>
const ws = new WebSocket(`ws://${location.hostname}:${Number(location.port||8765)+1}/`);
function cmd(o){ ws.send(JSON.stringify(o)); }
const evlog=[];
ws.onmessage = e => {
  const s = JSON.parse(e.data);
  const r = s.runner||{};
  document.getElementById('scene').textContent = r.name||'—';
  document.getElementById('prog').style.width = (100*(r.progress||0))+'%';
  document.getElementById('time').textContent = `${(r.elapsed||0).toFixed(0)} / ${r.duration||0} s ${r.paused?'(paused)':''} ${r.finished?'(finished)':''}`;
  document.getElementById('list').innerHTML = (r.scenes||[]).map((n,i)=>`<li class="${i===r.index?'cur':''}" onclick="cmd({cmd:'goto',index:${i}})">${n}</li>`).join('');
  document.getElementById('sensors').innerHTML = Object.entries(s.alive||{}).map(([k,v])=>`<span class="chip ${v?'on':''}">${k}</span>`).join(' ');
  document.getElementById('sc').className = 'chip '+((s.sc||{}).alive?'on':'');
  document.getElementById('rec').className = 'chip '+(s.recording?'on':'');
  document.getElementById('recdir').textContent = s.recording||'';
  const c = s.calibration||{}; document.getElementById('cal').textContent = c.phase?`calibrating: ${c.phase}`:(c.file?`cal: ${c.file}`:'no calibration');
  const t = s.trigger||{}; document.getElementById('trig').style.width = (100*Math.min(1,(t.held||0)/(t.hold||2)))+'%';
  document.getElementById('trigtxt').textContent = `held ${(t.held||0).toFixed(1)} s of ${t.hold||2} s, threshold ${(t.threshold||0).toFixed(2)}`;
  const groups = {};
  for (const [k,v] of Object.entries(s.frame||{})) { const g = k.split('/').slice(1,3).join('/'); (groups[g]=groups[g]||[]).push([k,v]); }
  document.getElementById('meters').innerHTML = Object.entries(groups).sort().map(([g,items])=>`<div class="group"><h3>${g}</h3>`+items.map(([k,v])=>`<div class="meter"><span>${k}</span><div class="bar"><i style="width:${(100*v).toFixed(1)}%"></i></div><span>${v.toFixed(2)}</span></div>`).join('')+`</div>`).join('');
  for (const ev of (s.events||[])) { evlog.unshift(`${ev[1].toFixed(2)} ${ev[0]} ${JSON.stringify(ev[2])}`); }
  evlog.length = Math.min(evlog.length, 30);
  document.getElementById('events').innerHTML = evlog.join('<br>');
};
</script></body></html>
```

- [ ] **Step 5: Run test**

Run: `.venv/bin/python -m pytest tests/hub/test_control.py -q`
Expected: 2 passed

- [ ] **Step 6: Commit**

```bash
git add hub/control tests/hub/test_control.py
git commit -m "feat(hub): control server and page"
```

---

### Task 16: Pipeline, app and CLI

**Files:**
- Create: `hub/pipeline.py`, `hub/app.py`, `hub/__main__.py`
- Modify: `hub/log.py` (add a `threading.Lock` around every write in `SessionWriter`, since sensor threads and the main loop write concurrently)
- Test: `tests/hub/test_pipeline.py`, `tests/hub/test_app.py`

**Interfaces:**
- `Pipeline(config: Config, calibration: Calibration)`: `push(sample: Sample)` (thread-safe; creates the extractor for `(sensor, stream)` on first sight using the sample's rate), `tick(t, alive: dict[str, bool], extra: dict) -> tuple[list[str], list[float], list[Event], bool]` returning sorted names, values, drained events, and whether the name list changed since the last tick. Features of a sensor that is not alive are scaled toward 0 over 2 s. Extractor mapping: `(arm_L|arm_R, emg)` to `EmgFeatures(side)`; `(arm_*, imu)` to `ImuFeatures("/arm/<side>/imu", layout="sifi")`; `(head, accgyro)` to `ImuFeatures("/head/imu", layout="accgyro")`; `(head, eeg)` to `EegFeatures`; `(head, optics)` to `OpticsFeatures`; `(mic, audio)` to `MicFeatures`; `(cam, frame)` to `CamFeatures` with the width and height from `config.sensors["cam"]` (default 80 by 60). `ArmPair` and `BodyState` run after the extractors; `extra` is merged last.
- `App(config, replay=None, replay_speed=1.0, setlist=None, record=True, calibrate=False, calibration_file=None)` with `run()` (blocks until `stop()` or the set list finishes when `replay` is given and `--once`), `stop()`, `command(dict)`. `App.state() -> dict` as described in Task 15. Recording directory: `<recordings_dir>/<YYYYMMDD-HHMMSS>`.
- CLI: `python -m microcosmos_hub run [--config PATH] [--replay DIR] [--speed X] [--setlist PATH] [--no-record] [--calibrate] [--once]`, `python -m microcosmos_hub synth DIR [--duration S]`.

- [ ] **Step 1: Write the failing tests**

`tests/hub/test_pipeline.py`:
```python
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
```

`tests/hub/test_app.py`:
```python
import threading, time
from pathlib import Path
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import ThreadingOSCUDPServer
from microcosmos_hub.config import Config, OscConfig, ControlConfig
from microcosmos_hub.synth import make_session
from microcosmos_hub.app import App

def test_app_replays_session_and_runs_setlist(tmp_path):
    got = []
    d = Dispatcher(); d.set_default_handler(lambda a, *args: got.append((a, args)))
    srv = ThreadingOSCUDPServer(("127.0.0.1", 0), d)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    session = make_session(tmp_path / "syn", duration=4.0)
    sl = tmp_path / "sl.yaml"
    sl.write_text("name: t\nscenes:\n  - {name: sandbox, duration: 1.0, crossfade: 0.5}\n  - {name: tension-spectrum, duration: 1.0}\n")
    cfg = Config(osc=OscConfig(sc_port=srv.server_address[1], hub_port=0), control=ControlConfig(http_port=0, ws_port=0),
                 recordings_dir=str(tmp_path / "rec"), calibration_dir=str(tmp_path / "cal"), setlist=str(sl), root=tmp_path)
    app = App(cfg, replay=session, replay_speed=1.0, record=True)
    th = threading.Thread(target=app.run, daemon=True); th.start()
    time.sleep(3.0)
    app.stop(); th.join(timeout=5)
    srv.shutdown()
    addrs = [g[0] for g in got]
    assert "/features/names" in addrs and addrs.count("/features/values") > 50
    assert ("/scene/load", ("sandbox",)) in got and ("/scene/load", ("tension-spectrum",)) in got
    names = [g for g in got if g[0] == "/features/names"][0][1]
    assert any(n.startswith("/arm/L/emg/env/") for n in names) and "/hub/alive/replay" in names
    rec = list((tmp_path / "rec").iterdir())
    assert rec and (rec[0] / "frames.f32").stat().st_size > 0 and (rec[0] / "streams").exists()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/hub/test_pipeline.py tests/hub/test_app.py -q`
Expected: FAIL with ImportError

- [ ] **Step 3: Add the lock to SessionWriter**

In `hub/log.py`, add `import threading`, set `self._lock = threading.Lock()` in `SessionWriter.__init__`, and wrap the bodies of `write_sample`, `write_frame`, `write_event`, `flush` and `close` in `with self._lock:`.

- [ ] **Step 4: Implement pipeline.py**

```python
from __future__ import annotations
import threading
from .config import Config
from .calibration import Calibration
from .types import Sample, Event
from .features.emg import EmgFeatures
from .features.imu import ImuFeatures
from .features.eeg import EegFeatures
from .features.optics import OpticsFeatures
from .features.mic import MicFeatures
from .features.cam import CamFeatures
from .features.fusion import BodyState, ArmPair

class Pipeline:
    def __init__(self, config: Config, calibration: Calibration):
        self.cfg, self.cal = config, calibration
        self.rate = config.feature_rate
        self.extractors: dict[tuple, object] = {}
        self.body = BodyState(self.rate)
        self.arms = ArmPair(self.rate)
        self.lock = threading.Lock()
        self.names: list[str] | None = None
        self.scale: dict[str, float] = {}
        self.last_t = None

    def _make(self, sensor: str, stream: str, rate: float):
        if stream == "emg" and sensor.startswith("arm_"):
            return EmgFeatures(sensor[-1], fs=rate, feature_rate=self.rate, calibration=self.cal)
        if stream == "imu" and sensor.startswith("arm_"):
            return ImuFeatures(f"/arm/{sensor[-1]}/imu", fs=rate, feature_rate=self.rate, calibration=self.cal, layout="sifi")
        if stream == "imu":
            return ImuFeatures(f"/{sensor}/imu", fs=rate, feature_rate=self.rate, calibration=self.cal, layout="sifi")
        if stream == "accgyro":
            return ImuFeatures("/head/imu", fs=rate, feature_rate=self.rate, calibration=self.cal, layout="accgyro")
        if stream == "eeg":
            return EegFeatures(fs=rate, feature_rate=self.rate, calibration=self.cal)
        if stream == "optics":
            return OpticsFeatures(fs=rate, feature_rate=self.rate, calibration=self.cal)
        if stream == "audio":
            return MicFeatures(fs=rate, feature_rate=self.rate, calibration=self.cal)
        if stream == "frame":
            c = self.cfg.sensors.get("cam", {})
            return CamFeatures(width=int(c.get("width", 80)), height=int(c.get("height", 60)), feature_rate=self.rate, calibration=self.cal)
        return None

    def push(self, s: Sample) -> None:
        key = (s.sensor, s.stream)
        with self.lock:
            ex = self.extractors.get(key)
            if ex is None and key not in self.extractors:
                ex = self._make(s.sensor, s.stream, s.rate)
                self.extractors[key] = ex
            if ex is not None:
                ex.push(s.data, s.t)

    def tick(self, t: float, alive: dict, extra: dict):
        dt = 1.0 / self.rate if self.last_t is None else max(0.0, t - self.last_t)
        self.last_t = t
        frame: dict[str, float] = {}
        events: list[Event] = []
        with self.lock:
            for (sensor, stream), ex in self.extractors.items():
                if ex is None:
                    continue
                f = ex.frame(t)
                events += ex.events()
                if alive.get(sensor, True):
                    self.scale[sensor] = 1.0
                else:
                    self.scale[sensor] = max(0.0, self.scale.get(sensor, 1.0) - dt / 2.0)
                    f = {k: v * self.scale[sensor] for k, v in f.items()}
                frame.update(f)
        frame.update(self.arms.update(t, frame))
        frame.update(self.body.update(t, frame))
        events += self.body.events()
        frame.update(extra)
        names = sorted(frame)
        changed = names != self.names
        self.names = names
        return names, [float(frame[n]) for n in names], events, changed
```

- [ ] **Step 5: Implement app.py**

```python
from __future__ import annotations
import logging, threading, time
from datetime import datetime
from pathlib import Path
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import ThreadingOSCUDPServer
from .config import Config
from .calibration import Calibration, CalibrationRoutine
from .pipeline import Pipeline
from .bus import OscBus
from .log import SessionWriter
from .setlist import SetList, SceneRunner, ClenchTrigger
from .ghost import GhostSource
from .types import Event
from .control.server import ControlServer
from .sensors.replay import ReplaySensor

log = logging.getLogger(__name__)
PHASES = [("rest", 30.0), ("clench_L", 5.0), ("clench_R", 5.0), ("trigger", 10.0)]

def build_sensors(cfg: Config) -> list:
    out = []
    for name, spec in cfg.sensors.items():
        kind = spec.get("type")
        try:
            if kind == "sifi_udp":
                from .sensors.sifi import SifiUdpSensor
                out.append(SifiUdpSensor(name, port=int(spec.get("port", 8841)), host=spec.get("host", "127.0.0.1")))
            elif kind == "sifi_lsl":
                from .sensors.sifi import SifiLslSensor
                out.append(SifiLslSensor(name, match=spec.get("match", "SiFi")))
            elif kind == "muse_lsl":
                from .sensors.muse import MuseLslSensor
                out.append(MuseLslSensor(name, match=spec.get("match", "Muse")))
            elif kind == "camera":
                from .sensors.camera import CameraSensor
                out.append(CameraSensor(name, device=int(spec.get("device", 0)), width=int(spec.get("width", 80)),
                                        height=int(spec.get("height", 60)), fps=float(spec.get("fps", 15))))
            elif kind == "mic":
                from .sensors.mic import MicSensor
                out.append(MicSensor(name, samplerate=int(spec.get("samplerate", 48000)), blocksize=int(spec.get("blocksize", 960)),
                                     device=spec.get("device")))
        except Exception as e:  # noqa: BLE001
            log.warning("sensor %s (%s) not started: %s", name, kind, e)
    return out

class App:
    def __init__(self, cfg: Config, replay=None, replay_speed: float = 1.0, setlist=None, record: bool = True,
                 calibrate: bool = False, calibration_file=None, once: bool = False):
        self.cfg = cfg
        self.root = Path(cfg.root)
        self.once = once
        self.sensors = [ReplaySensor(replay, speed=replay_speed, loop=not once)] if replay else build_sensors(cfg)
        cal_dir = self.root / cfg.calibration_dir
        files = sorted(cal_dir.glob("*.yaml")) if cal_dir.exists() else []
        self.cal_file = Path(calibration_file) if calibration_file else (files[-1] if files else None)
        self.cal = Calibration.load(self.cal_file) if self.cal_file else Calibration.empty()
        self.pipeline = Pipeline(cfg, self.cal)
        self.bus = OscBus(cfg.osc.sc_host, cfg.osc.sc_port)
        self.runner = SceneRunner(SetList.load(setlist or self.root / cfg.setlist), self._send_scene, time.monotonic)
        self.trigger = ClenchTrigger(self.cal.trigger_threshold)
        self.control = ControlServer(cfg.control.http_port, cfg.control.ws_port,
                                     Path(__file__).parent / "control" / "static", self.command)
        self.writer: SessionWriter | None = None
        self.record_wanted = record
        self.routine: CalibrationRoutine | None = None
        self.calibrate_at_start = calibrate
        self.ghost: GhostSource | None = None
        self.sc_last = -1e9
        self.sc_state: dict = {}
        self._pending: list[dict] = []
        self._lock = threading.Lock()
        self._running = False
        self._recent_events: list = []
        self._osc_in = None

    # ---- wiring -------------------------------------------------------------
    def _on_sample(self, s):
        self.pipeline.push(s)
        w = self.writer
        if w:
            w.write_sample(s)

    def _send_scene(self, cmd, *args):
        self.bus.send_scene(cmd, *args)
        if cmd == "load":
            spec = self.runner.current
            self.ghost = None
            if spec and spec.ghost:
                p = self.root / spec.ghost
                if (p / "frames.f32").exists():
                    self.ghost = GhostSource(p, feature_rate=self.cfg.feature_rate)
                else:
                    log.warning("ghost session %s not found", p)
            if self.writer:
                self.writer.write_event(Event("/scene/load", time.monotonic(), [spec.name if spec else ""]))

    def _start_osc_in(self):
        d = Dispatcher()
        d.map("/sc/heartbeat", lambda a, *args: setattr(self, "sc_last", time.monotonic()))
        d.set_default_handler(lambda a, *args: self.sc_state.__setitem__(a, list(args)))
        self._osc_in = ThreadingOSCUDPServer(("127.0.0.1", self.cfg.osc.hub_port), d)
        threading.Thread(target=self._osc_in.serve_forever, daemon=True).start()

    def start_recording(self):
        if self.writer:
            return
        d = self.root / self.cfg.recordings_dir / datetime.now().strftime("%Y%m%d-%H%M%S")
        self.writer = SessionWriter(d)
        self.writer.write_meta({"started": datetime.now().isoformat(), "calibration": str(self.cal_file),
                                "setlist": self.runner.setlist.name})

    def stop_recording(self):
        w, self.writer = self.writer, None
        if w:
            w.close()

    def start_calibration(self):
        self.routine = CalibrationRoutine(PHASES)
        self.routine.start(time.monotonic())
        log.info("calibration started: %s", PHASES)

    def command(self, c: dict):
        with self._lock:
            self._pending.append(c)

    def _apply_commands(self):
        with self._lock:
            cmds, self._pending = self._pending, []
        for c in cmds:
            k = c.get("cmd")
            if k == "next": self.runner.next()
            elif k == "prev": self.runner.prev()
            elif k == "pause": self.runner.toggle_pause()
            elif k == "goto": self.runner.goto(int(c.get("index", 0)))
            elif k == "calibrate": self.start_calibration()
            elif k == "record": (self.start_recording if c.get("on") else self.stop_recording)()
            elif k == "quit": self.stop()

    # ---- main loop ----------------------------------------------------------
    def state(self, frame: dict, events: list) -> dict:
        return {"t": time.monotonic(), "frame": {k: round(v, 3) for k, v in frame.items()},
                "events": [[e.address, e.t, e.args] for e in events], "runner": self.runner.state(),
                "alive": {s.name: s.alive for s in self.sensors},
                "trigger": {"held": self.trigger.held_s, "hold": self.trigger.hold_s, "threshold": self.trigger.threshold},
                "sc": {"alive": time.monotonic() - self.sc_last < 3.0, "state": self.sc_state},
                "calibration": {"phase": self.routine.phase(time.monotonic()) if self.routine else None,
                                "file": str(self.cal_file) if self.cal_file else None},
                "recording": str(self.writer.dir) if self.writer else None}

    def run(self):
        self._running = True
        self._start_osc_in()
        self.control.start()
        log.info("control page: http://localhost:%d/", self.control.http_port)
        for s in self.sensors:
            s.start(self._on_sample)
        if self.record_wanted:
            self.start_recording()
        if self.calibrate_at_start:
            self.start_calibration()
        self.runner.start()
        period = 1.0 / self.cfg.feature_rate
        next_t = time.monotonic()
        last_names, last_ui = -1e9, 0.0
        frame: dict = {}
        try:
            while self._running:
                t = time.monotonic()
                self._apply_commands()
                alive = {s.name: s.alive for s in self.sensors}
                extra = {f"/hub/alive/{n}": 1.0 if a else 0.0 for n, a in alive.items()}
                extra["/hub/scene/progress"] = self.runner.progress
                if self.ghost:
                    extra.update(self.ghost.update(self.runner.elapsed, frame))
                names, values, events, changed = self.pipeline.tick(t, alive, extra)
                frame = dict(zip(names, values))
                if changed or t - last_names > 5.0:
                    self.bus.send_names(names); last_names = t
                self.bus.send_values(t, values)
                for e in events:
                    self.bus.send_event(e)
                if self.writer:
                    self.writer.write_frame(t, names, values)
                    for e in events:
                        self.writer.write_event(e)
                if self.routine:
                    self.routine.observe(t, frame)
                    if self.routine.phase(t) is None:
                        self.cal = self.routine.result()
                        cal_dir = self.root / self.cfg.calibration_dir
                        self.cal_file = cal_dir / (datetime.now().strftime("%Y%m%d-%H%M%S") + ".yaml")
                        self.cal.save(self.cal_file)
                        self.pipeline.cal.rest, self.pipeline.cal.max = self.cal.rest, self.cal.max
                        self.trigger.threshold = self.cal.trigger_threshold
                        self.routine = None
                        log.info("calibration saved to %s", self.cal_file)
                spec = self.runner.current
                if spec and spec.trigger_allowed and self.routine is None and self.trigger.update(t, frame, self.runner.elapsed):
                    log.info("clench trigger: next scene")
                    self.runner.next()
                self.runner.tick()
                if self.once and self.runner.finished:
                    break
                self._recent_events += events
                if t - last_ui >= 0.1:
                    self.control.broadcast(self.state(frame, self._recent_events)); self._recent_events = []; last_ui = t
                next_t += period
                delay = next_t - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                elif delay < -1.0:
                    next_t = time.monotonic()
        finally:
            self._shutdown()

    def _shutdown(self):
        for s in self.sensors:
            try: s.stop()
            except Exception: pass  # noqa: BLE001
        self.stop_recording()
        self.control.stop()
        if self._osc_in:
            self._osc_in.shutdown()

    def stop(self):
        self._running = False
```

- [ ] **Step 6: Implement the microphone sensor and the CLI**

`hub/sensors/mic.py`:
```python
from __future__ import annotations
import logging, time
import numpy as np
from ..types import Sample
from .base import Sensor

log = logging.getLogger(__name__)

class MicSensor(Sensor):
    def __init__(self, name: str = "mic", samplerate: int = 48000, blocksize: int = 960, device=None):
        super().__init__(name)
        self.sr, self.block, self.device = samplerate, blocksize, device
        self.stream = None

    def start(self, on_sample):
        super().start(on_sample)
        try:
            import sounddevice as sd
            self.stream = sd.InputStream(samplerate=self.sr, blocksize=self.block, channels=1, device=self.device,
                                         dtype="float32", callback=self._cb)
            self.stream.start()
        except Exception as e:  # noqa: BLE001
            log.warning("microphone not started: %s", e)
            self.stream = None

    def _cb(self, indata, frames, t, status):
        self._emit(Sample(self.name, "audio", time.monotonic(), np.array(indata, dtype=np.float32), float(self.sr)))

    def stop(self):
        super().stop()
        if self.stream:
            self.stream.stop(); self.stream.close()
```

`hub/__main__.py`:
```python
from __future__ import annotations
import argparse, logging, signal
from pathlib import Path

def main(argv=None):
    ap = argparse.ArgumentParser(prog="microcosmos_hub")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the hub")
    r.add_argument("--config", default="config/config.yaml")
    r.add_argument("--replay", default=None, help="session directory to replay instead of live sensors")
    r.add_argument("--speed", type=float, default=1.0)
    r.add_argument("--setlist", default=None)
    r.add_argument("--no-record", action="store_true")
    r.add_argument("--calibrate", action="store_true", help="start the calibration routine immediately")
    r.add_argument("--calibration", default=None, help="calibration YAML to load")
    r.add_argument("--once", action="store_true", help="exit when the set list finishes")
    s = sub.add_parser("synth", help="write a synthetic session")
    s.add_argument("dir"); s.add_argument("--duration", type=float, default=60.0)
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if a.cmd == "synth":
        from .synth import make_session
        print(make_session(Path(a.dir), duration=a.duration))
        return 0
    from .config import load
    from .app import App
    app = App(load(a.config), replay=a.replay, replay_speed=a.speed, setlist=a.setlist, record=not a.no_record,
              calibrate=a.calibrate, calibration_file=a.calibration, once=a.once)
    signal.signal(signal.SIGINT, lambda *_: app.stop())
    signal.signal(signal.SIGTERM, lambda *_: app.stop())
    app.run()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 7: Run all hub tests**

Run: `.venv/bin/python -m pytest -q`
Expected: all passed

- [ ] **Step 8: Smoke run from the CLI**

Run: `.venv/bin/python -m microcosmos_hub synth recordings/synthetic --duration 20 && timeout 8 .venv/bin/python -m microcosmos_hub run --replay recordings/synthetic --no-record --once --setlist setlists/default.yaml; echo rc=$?`
Expected: log lines showing the control page URL and scene loads; exit code 124 (killed by timeout) or 0.

- [ ] **Step 9: Commit**

```bash
git add hub/pipeline.py hub/app.py hub/__main__.py hub/sensors/mic.py hub/log.py tests/hub/test_pipeline.py tests/hub/test_app.py
git commit -m "feat(hub): pipeline, app main loop and CLI"
```

---

### Task 17: SuperCollider boot, run script, FeatureBus and test harness

**Files:**
- Create: `sc/run.sh`, `sc/microcosmos.scd`, `sc/lib/FeatureBus.sc`, `sc/test/run.sh`, `sc/test/test_featurebus.scd`
- Modify: `.gitignore` (add `sc/sclang_conf.yaml`, which the scripts generate)

**Interfaces:**
- `FeatureBus(server)` singleton (`FeatureBus.instance`): receives `/features/names` and `/features/values`; allocates one contiguous control-bus block; `bus(name) -> Bus` (a shared zero bus with a warning for unknown names); `value(name) -> Float` (language-side cache); `onEvent(address, func)` registers a handler called with the message args (`[t, ...]`); `clearEvents`; `ready` (true after the first names message); `names`, `block`, `zero`, `lastT`. It calls `this.changed(\names)` when the name list changes.
- Boot file: reads `config/sc.json`, sets output count and device, boots, creates FeatureBus, the Radiator (Task 18) and the SceneLoader (Task 19), and sends `/sc/heartbeat` to the hub every second. If the server has not booted after 10 s it falls back to the default device with 2 outputs and the Stereo radiator.
- Environment variable `MICROCOSMOS_ROOT` points to the repo root and is set by the scripts. Scripts export `QT_QPA_PLATFORM=offscreen` so sclang runs headless.
- Test harness: `sc/test/run.sh` runs each `sc/test/test_*.scd` with a timeout; a test prints `PASS <msg>` or `FAIL <msg>` lines and exits with `0.exit` or `1.exit`. Exit code 2 from the harness means sclang is not installed.

- [ ] **Step 1: Write the scripts**

`sc/run.sh`:
```bash
#!/usr/bin/env bash
# Starts the Microcosmos sound engine. Usage: sc/run.sh
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CONF="$ROOT/sc/sclang_conf.yaml"
printf 'includePaths:\n    - %s/sc/lib\nexcludePaths: []\npostInlineWarnings: false\n' "$ROOT" > "$CONF"
export MICROCOSMOS_ROOT="$ROOT"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"
cd "$ROOT"
exec sclang -l "$CONF" "$ROOT/sc/microcosmos.scd"
```

`sc/test/run.sh`:
```bash
#!/usr/bin/env bash
# Runs the language-side SuperCollider tests. No audio server is needed.
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
if ! command -v sclang >/dev/null 2>&1; then echo "sclang not found; SuperCollider tests skipped"; exit 2; fi
CONF="$ROOT/sc/sclang_conf.yaml"
printf 'includePaths:\n    - %s/sc/lib\nexcludePaths: []\npostInlineWarnings: false\n' "$ROOT" > "$CONF"
export MICROCOSMOS_ROOT="$ROOT"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"
rc=0
for t in "$ROOT"/sc/test/test_*.scd; do
  echo "== $(basename "$t")"
  timeout 90 sclang -l "$CONF" "$t" > /tmp/mc_sc_test.log 2>&1
  code=$?
  grep -E "^(PASS|FAIL)|ERROR" /tmp/mc_sc_test.log
  if [ $code -ne 0 ]; then echo "exit code $code"; rc=1; fi
done
exit $rc
```

Run: `chmod +x sc/run.sh sc/test/run.sh && printf '\nsc/sclang_conf.yaml\n' >> .gitignore`

- [ ] **Step 2: Write the failing test**

`sc/test/test_featurebus.scd`:
```supercollider
(
var fb, me, failed = false, got;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
fb = FeatureBus(Server.default);
me = NetAddr("127.0.0.1", NetAddr.langPort);
fb.onEvent('/x/onset', { |args| got = args });
me.sendMsg('/features/names', "/a", "/b/c");
me.sendMsg('/features/values', 1.5, 0.1, 0.9);
me.sendMsg('/x/onset', 1.5, 3, 0.5);
SystemClock.sched(0.5, {
	assert.(fb.ready, "ready after names");
	assert.(fb.names == ['/a', '/b/c'], "names stored");
	assert.((fb.value("/b/c") - 0.9).abs < 1e-6, "value lookup");
	assert.(fb.bus("/b/c").index == (fb.block.index + 1), "bus index follows name order");
	assert.(fb.bus("/nope").index == fb.zero.index, "unknown feature gives the zero bus");
	assert.(got == [1.5, 3, 0.5], "event dispatched with args");
	assert.(fb.lastT == 1.5, "last timestamp kept");
	if (failed) { 1.exit } { 0.exit };
	nil
});
)
```

- [ ] **Step 3: Run the harness to verify it fails**

Run: `sc/test/run.sh`
Expected: exit code 2 if sclang is missing (then continue writing the code and note it as untested), otherwise `ERROR: Class not defined: FeatureBus` and exit 1.

- [ ] **Step 4: Write FeatureBus.sc**

`sc/lib/FeatureBus.sc`:
```supercollider
// Receives the hub's feature bus and exposes it as server control buses and a language-side cache.
FeatureBus {
	classvar <instance;
	var <server, <names, <index, <values, <block, <zero, <handlers, <ready, <lastT, recvFunc;

	*new { |server|
		^super.new.init(server)
	}

	init { |srv|
		server = srv ? Server.default;
		names = [];
		index = IdentityDictionary.new;
		values = [];
		handlers = IdentityDictionary.new;
		ready = false;
		lastT = 0;
		zero = Bus.control(server, 1);
		recvFunc = { |msg, time, addr, port| this.prReceive(msg) };
		thisProcess.addOSCRecvFunc(recvFunc);
		instance = this;
	}

	prReceive { |msg|
		var addr = msg[0];
		case
		{ addr == '/features/names' } { this.prNames(msg[1..]) }
		{ addr == '/features/values' } { this.prValues(msg[1..]) }
		{ handlers[addr].notNil } { handlers[addr].do { |f| f.value(msg[1..]) } };
	}

	prNames { |list|
		var syms = list.collect(_.asSymbol);
		if (syms != names) {
			names = syms;
			index = IdentityDictionary.new;
			names.do { |n, i| index[n] = i };
			if (block.notNil) { block.free };
			block = Bus.control(server, max(names.size, 1));
			ready = true;
			this.changed(\names);
		};
	}

	prValues { |list|
		if (ready.not) { ^this };
		lastT = list[0];
		values = list[1..];
		if (values.size == names.size and: { server.serverRunning }) {
			server.sendMsg(\c_setn, block.index, values.size, *values);
		};
	}

	bus { |name|
		var i = index[name.asSymbol];
		if (i.isNil) {
			("FeatureBus: unknown feature " ++ name ++ ", using zero").warn;
			^zero
		};
		^Bus(\control, block.index + i, 1, server)
	}

	value { |name|
		var i = index[name.asSymbol];
		^if (i.isNil or: { values.size <= i }) { 0.0 } { values[i] }
	}

	onEvent { |address, func|
		var a = address.asSymbol;
		handlers[a] = handlers[a].add(func);
	}

	clearEvents {
		handlers = IdentityDictionary.new;
	}

	free {
		thisProcess.removeOSCRecvFunc(recvFunc);
		if (block.notNil) { block.free };
		zero.free;
		if (instance == this) { instance = nil };
	}
}
```

- [ ] **Step 5: Write the boot file**

`sc/microcosmos.scd`:
```supercollider
// Microcosmos sound engine boot. Start with sc/run.sh (sets MICROCOSMOS_ROOT and the class path).
(
var root = "MICROCOSMOS_ROOT".getenv ?? { thisProcess.nowExecutingPath.dirname.dirname };
var cfg = File.readAllString(root +/+ "config/sc.json").parseJSON;
var numOut = cfg["numOutputs"].asString.asInteger.max(2);
var mode = cfg["output"].asString;
var device = cfg["device"];
var hub = NetAddr("127.0.0.1", cfg["hubPort"].asString.asInteger);
var s = Server.default;
var fellBack = false;
var start;

s.options.numInputBusChannels = 2;
s.options.memSize = 2 ** 18;
s.options.maxNodes = 4096;

start = {
	s.options.numOutputBusChannels = numOut;
	if (device.notNil and: { device.asString != "null" } and: { device.asString.size > 0 }) {
		s.options.device = device.asString;
	} {
		s.options.device = nil;
	};
	s.boot;
};

s.doWhenBooted {
	var fb, radiator, loader;
	fb = FeatureBus(s);
	radiator = Radiator.load(s, mode, root +/+ cfg["geometry"].asString, cfg["masterLevel"].asString.asFloat);
	s.sync;
	loader = SceneLoader(root +/+ "sc/scenes", radiator, hub);
	Routine { loop { hub.sendMsg('/sc/heartbeat', radiator.class.name.asString); 1.wait } }.play(SystemClock);
	"microcosmos ready: % outputs, % radiator%".format(numOut, radiator.class.name, if (fellBack) { " (fallback)" } { "" }).postln;
};

SystemClock.sched(10, {
	if (s.serverRunning.not and: { fellBack.not }) {
		"server did not boot with the configured device; falling back to stereo on the default device".warn;
		fellBack = true;
		device = nil;
		numOut = 2;
		mode = "stereo";
		s.quit;
		start.value;
	};
	nil
});

start.value;
)
```

- [ ] **Step 6: Run the FeatureBus test**

Run: `sc/test/run.sh`
Expected: 7 PASS lines and exit 0, or exit 2 with the skip message when sclang is absent.

- [ ] **Step 7: Commit**

```bash
git add sc/run.sh sc/microcosmos.scd sc/lib/FeatureBus.sc sc/test .gitignore
git commit -m "feat(sc): boot file, run script, FeatureBus and test harness"
```

---

### Task 18: Radiator output stage (Hemisphere and Stereo)

**Files:**
- Create: `sc/lib/Radiator.sc`, `sc/test/test_radiator.scd`

**Interfaces:**
- `Radiator.load(server, mode, geometryPath, masterLevel) -> Hemisphere | Stereo` (mode `"hemisphere"` or `"stereo"`); instance has `server`, `layerGroup` (Group where scenes put their synths), `radGroup` (after it), `masterGroup` (tail), `defName`, `numOutputs`, `synth(inBus, az, el, spread, amp, attack, target) -> Synth` where `az, el, spread, amp` are control Buses to map, `attack` is the fade-in seconds, and `target` is the Group to place the radiator synth in (added to tail). The radiator synth has `gate` (release with `\gate, 0` and `\release, seconds`).
- Direction convention on the buses: `az` is a fraction of a turn clockwise from the front (0 front, 0.25 right, 0.5 back), `el` is 0 (horizontal) to 1 (straight up), `spread` is 0 (focused) to 1 (omnidirectional), `amp` 0 to 1.
- `Hemisphere.gains(az, el, spread, drivers) -> Array` computes the six gains in the language with the same formula as the SynthDef (driver azimuths and elevations in degrees, trims in dB): dot product of the source direction with each driver axis, clipped at 0, raised to a power from 4 (spread 0) to 0 (spread 1), normalised to unit power, times trim.
- `Radiator.readGeometry(path) -> Array of (az, el, trim) Events`.

- [ ] **Step 1: Write the failing test**

`sc/test/test_radiator.scd`:
```supercollider
(
var failed = false, root = "MICROCOSMOS_ROOT".getenv;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
var drivers = Radiator.readGeometry(root +/+ "config/speaker-hemisphere.json");
var g;
assert.(drivers.size == 6, "six drivers read");
assert.(drivers[5].el == 90, "top driver elevation read as number");
g = Hemisphere.gains(0, 0, 0, drivers);
assert.(g.maxIndex == 0, "front source drives the front driver most");
assert.((g.squared.sum - 1).abs < 1e-3, "gains are power normalised");
g = Hemisphere.gains(0.5, 0, 0, drivers);
assert.(g[0] < 0.01, "back source is silent in the front driver");
g = Hemisphere.gains(0, 0, 1, drivers);
assert.((g.maxItem - g.minItem).abs < 1e-6, "full spread is omnidirectional");
g = Hemisphere.gains(0, 1, 0, drivers);
assert.(g.maxIndex == 5, "upward source drives the top driver");
assert.(Radiator.load(Server.default, "stereo", root +/+ "config/speaker-hemisphere.json", 0.7).class == Stereo, "stereo mode loads Stereo");
assert.(Radiator.load(Server.default, "hemisphere", root +/+ "config/speaker-hemisphere.json", 0.7).class == Hemisphere, "hemisphere mode loads Hemisphere");
if (failed) { 1.exit } { 0.exit };
)
```

- [ ] **Step 2: Run the harness to verify it fails**

Run: `sc/test/run.sh`
Expected: `ERROR: Class not defined: Radiator` (or skip code 2)

- [ ] **Step 3: Write Radiator.sc**

`sc/lib/Radiator.sc`:
```supercollider
// Output stage. Layers write mono into a bus with a direction; the radiator puts it on the speakers.
Radiator {
	var <server, <drivers, <masterLevel, <layerGroup, <radGroup, <masterGroup, <numOutputs, master;

	*load { |server, mode, geometryPath, masterLevel = 0.7|
		var drivers = this.readGeometry(geometryPath);
		^if (mode.asString == "hemisphere") {
			Hemisphere(server, drivers, masterLevel)
		} {
			Stereo(server, drivers, masterLevel)
		}
	}

	*readGeometry { |path|
		var raw = File.readAllString(path).parseJSON;
		^raw["drivers"].collect { |d|
			(az: d["az"].asString.asFloat, el: d["el"].asString.asFloat, trim: (d["trim"] ? "0").asString.asFloat)
		}
	}

	*new { |server, drivers, masterLevel = 0.7|
		^super.newCopyArgs(server, drivers, masterLevel).init
	}

	init {
		numOutputs = this.numChannels;
		this.defineSynthDefs;
		layerGroup = Group(server);
		radGroup = Group.after(layerGroup);
		masterGroup = Group.after(radGroup);
		if (server.serverRunning) {
			server.sync;
			master = Synth(\mc_master, [\level, masterLevel], masterGroup);
		};
	}

	numChannels { ^2 }
	defName { ^\mc_rad2 }

	defineSynthDefs {
		var n = numOutputs;
		SynthDef(\mc_master, { |level = 0.7|
			var sig = In.ar(0, n);
			ReplaceOut.ar(0, Limiter.ar(sig * level, 0.95, 0.01));
		}).add;
		SynthDef(\mc_map, { |in, out, lo = 0, hi = 1, curve = 0, invert = 0, lag = 0.05|
			var x = In.kr(in);
			var lin, grow, a, b, cur;
			x = Select.kr(invert, [x, 1 - x]);
			lin = x.linlin(0, 1, lo, hi);
			grow = curve.exp;
			a = (hi - lo) / (1 - grow + 1e-6);
			b = lo + a;
			cur = b - (a * (grow ** x));
			x = Select.kr(curve.abs < 0.001, [cur, lin]);
			Out.kr(out, Lag.kr(x, lag));
		}).add;
		this.defineRadiator;
	}

	defineRadiator {
		SynthDef(\mc_rad2, { |in, az = 0, el = 0, spread = 0.5, amp = 1, gate = 1, attack = 0.01, release = 1|
			var sig = In.ar(in) * amp * EnvGen.kr(Env.asr(attack, 1, release), gate, doneAction: 2);
			Out.ar(0, Pan2.ar(sig, sin(az * 2pi) * (1 - spread)));
		}).add;
	}

	synth { |inBus, az, el, spread, amp, attack = 0.01, target|
		if (master.isNil and: { server.serverRunning }) { master = Synth(\mc_master, [\level, masterLevel], masterGroup) };
		^Synth(this.defName, [\in, inBus, \az, az.asMap, \el, el.asMap, \spread, spread.asMap, \amp, amp.asMap, \attack, attack]
			++ this.extraArgs, target ? radGroup, \addToTail)
	}

	extraArgs { ^[] }

	free {
		[layerGroup, radGroup, masterGroup].do(_.free);
	}
}

Stereo : Radiator {
}

Hemisphere : Radiator {
	numChannels { ^6 }
	defName { ^\mc_rad6 }

	*gains { |az, el, spread, drivers|
		var azr = az * 2pi, elr = el * 0.5pi;
		var r = [sin(azr) * cos(elr), cos(azr) * cos(elr), sin(elr)];
		var p = spread.linlin(0, 1, 4, 0);
		var g = drivers.collect { |d|
			var da = d.az.degrad, de = d.el.degrad;
			var dot = (r[0] * sin(da) * cos(de)) + (r[1] * cos(da) * cos(de)) + (r[2] * sin(de));
			max(dot, 0) ** p
		};
		var norm = max(g.squared.sum.sqrt, 0.001);
		^g.collect { |v, i| v / norm * drivers[i].trim.dbamp }
	}

	defineRadiator {
		SynthDef(\mc_rad6, { |in, az = 0, el = 0, spread = 0.5, amp = 1, gate = 1, attack = 0.01, release = 1,
			dAz = #[0, 0, 0, 0, 0, 0], dEl = #[0, 0, 0, 0, 0, 0], trim = #[1, 1, 1, 1, 1, 1]|
			var sig = In.ar(in) * amp * EnvGen.kr(Env.asr(attack, 1, release), gate, doneAction: 2);
			var azr = az * 2pi, elr = el * 0.5pi;
			var r = [sin(azr) * cos(elr), cos(azr) * cos(elr), sin(elr)];
			var p = spread.linlin(0, 1, 4, 0);
			var g = 6.collect { |i|
				var dot = (r[0] * sin(dAz[i]) * cos(dEl[i])) + (r[1] * cos(dAz[i]) * cos(dEl[i])) + (r[2] * sin(dEl[i]));
				max(dot, 0) ** p
			};
			var norm = max(g.squared.sum.sqrt, 0.001);
			g = g / norm * trim;
			Out.ar(0, sig * g);
		}).add;
	}

	extraArgs {
		^[\dAz, drivers.collect { |d| d.az.degrad }, \dEl, drivers.collect { |d| d.el.degrad }, \trim, drivers.collect { |d| d.trim.dbamp }]
	}
}
```

- [ ] **Step 4: Run the harness**

Run: `sc/test/run.sh`
Expected: all PASS for both test files (or skip code 2). `Radiator.load` in the test creates groups on an unbooted server, which only sends messages; the `serverRunning` guards in `init` and `synth` keep it from blocking on `sync`.

- [ ] **Step 5: Commit**

```bash
git add sc/lib/Radiator.sc sc/test/test_radiator.scd
git commit -m "feat(sc): hemisphere and stereo radiators with mapper and master synthdefs"
```

---

### Task 19: Layer, Scene and SceneLoader

**Files:**
- Create: `sc/lib/Layer.sc`, `sc/lib/Scene.sc`, `sc/test/test_scene.scd`, `sc/scenes/_test.scd`

**Interfaces:**
- `Layer(name, defName, args)`: declarative before play. `map(param, feature, lo=0, hi=1, curve=0, invert=false, lag=0.05)` records a scalar mapping; `mapArray(param, features, lo, hi, curve, invert, lag)` records an array mapping (the synth arg named `param` receives the index of an n-channel control bus that the SynthDef reads with `In.kr(param, n)`); `dir(az=0, el=0, spread=0.5, amp=1)` sets static direction defaults. `play(scene)` creates the buses, mapper synths, the layer synth (in `scene.group`, `\addToHead`) and the radiator synth; `set(...args)` forwards to the synth; `synth`; `release(fade)` gates the radiator synth; `freeBuses`. Direction params `\az, \el, \spread, \amp` map onto the radiator synth; every other param maps onto the layer synth.
- `Scene(name, buildFunc)`: `enter(radiator, hubAddr, attack)`; `add(layer) -> layer`; `onEvent(address, func)`; `every(seconds, func) -> Routine` (for 20 Hz simulations use `every(0.05, ...)`); `onUpdate(func)` receives progress 0 to 1; `update(progress)`; `report(key, ...values)` sends `/state/<scene>/<key>` to the hub; `exit(fade)` stops routines, clears event handlers, releases every layer and frees the group after the fade; `group`, `radiator`, `server`, `progress`, `fb` (the FeatureBus), `state` (an Event for scene-local data).
- `SceneLoader(dir, radiator, hub)`: listens to `/scene/load name`, `/scene/exit fade`, `/scene/progress p`. `load(name)` evaluates `<dir>/<name>.scd`, which must return a `Scene`, and enters it with the last exit fade as attack; if the FeatureBus is not ready it defers the load until the names arrive. `current`.
- Scene files end with the Scene expression, for example `Scene(\sandbox, { |scene| ... })`.

- [ ] **Step 1: Write the failing test and the test scene**

`sc/scenes/_test.scd`:
```supercollider
Scene(\_test, { |scene|
	scene.state[\built] = true;
	scene.onEvent('/x/ping', { |args| scene.state[\ping] = args });
	scene.onUpdate { |p| scene.state[\p] = p };
})
```

`sc/test/test_scene.scd`:
```supercollider
(
var failed = false, root = "MICROCOSMOS_ROOT".getenv;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
var fb = FeatureBus(Server.default);
var rad = Radiator.load(Server.default, "stereo", root +/+ "config/speaker-hemisphere.json", 0.7);
var hub = NetAddr("127.0.0.1", 57131);
var loader = SceneLoader(root +/+ "sc/scenes", rad, hub);
var me = NetAddr("127.0.0.1", NetAddr.langPort);
var layer = Layer(\l, \mc_test);
layer.map(\freq, "/a", 100, 200);
layer.mapArray(\amps, ["/a", "/b"]);
assert.(layer.mappings.size == 1 and: { layer.arrayMappings.size == 1 }, "layer records mappings before play");
me.sendMsg('/scene/load', "_test");
SystemClock.sched(0.3, {
	assert.(loader.current.isNil and: { loader.pending == "_test" }, "load deferred until features arrive");
	me.sendMsg('/features/names', "/a", "/b");
	me.sendMsg('/features/values', 0.0, 0.2, 0.4);
	nil
});
SystemClock.sched(0.8, {
	assert.(loader.current.notNil and: { loader.current.name == \_test }, "scene loaded after names");
	assert.(loader.current.state[\built] == true, "build function ran");
	me.sendMsg('/x/ping', 1.0, 7);
	me.sendMsg('/scene/progress', 0.25);
	nil
});
SystemClock.sched(1.2, {
	assert.(loader.current.state[\ping] == [1.0, 7], "scene event handler called");
	assert.(loader.current.state[\p] == 0.25, "progress delivered");
	me.sendMsg('/scene/exit', 0.1);
	nil
});
SystemClock.sched(1.6, {
	assert.(loader.current.isNil, "scene exited");
	if (failed) { 1.exit } { 0.exit };
	nil
});
)
```

- [ ] **Step 2: Run the harness to verify it fails**

Run: `sc/test/run.sh`
Expected: `ERROR: Class not defined: SceneLoader` (or skip code 2)

- [ ] **Step 3: Write Layer.sc**

`sc/lib/Layer.sc`:
```supercollider
// One sound layer: a SynthDef instance, its feature mappings, and its radiator synth.
Layer {
	var <name, <defName, <args, <mappings, <arrayMappings, <scene, <synth, <radSynth, <outBus, <dirBuses, <mappers, <paramBuses, <group;
	var <az = 0, <el = 0, <spread = 0.5, <amp = 1;

	*new { |name, defName, args|
		^super.newCopyArgs(name, defName, args ? []).init
	}

	init {
		mappings = [];
		arrayMappings = [];
		mappers = [];
		paramBuses = [];
	}

	map { |param, feature, lo = 0, hi = 1, curve = 0, invert = false, lag = 0.05|
		mappings = mappings.add((param: param.asSymbol, feature: feature, lo: lo, hi: hi, curve: curve, invert: invert, lag: lag));
	}

	mapArray { |param, features, lo = 0, hi = 1, curve = 0, invert = false, lag = 0.05|
		arrayMappings = arrayMappings.add((param: param.asSymbol, features: features, lo: lo, hi: hi, curve: curve, invert: invert, lag: lag));
	}

	dir { |az_ = 0, el_ = 0, spread_ = 0.5, amp_ = 1|
		az = az_; el = el_; spread = spread_; amp = amp_;
	}

	play { |scene_|
		var server, fb, extra = [], target;
		scene = scene_;
		server = scene.server;
		fb = scene.fb;
		group = Group(scene.group, \addToTail);
		outBus = Bus.audio(server, 1);
		dirBuses = (az: Bus.control(server, 1), el: Bus.control(server, 1), spread: Bus.control(server, 1), amp: Bus.control(server, 1));
		dirBuses[\az].set(az); dirBuses[\el].set(el); dirBuses[\spread].set(spread); dirBuses[\amp].set(amp);
		arrayMappings.do { |m|
			var pb = Bus.control(server, m.features.size);
			m.features.do { |f, i|
				mappers = mappers.add(Synth(\mc_map, [\in, fb.bus(f), \out, pb.index + i, \lo, m.lo, \hi, m.hi, \curve, m.curve,
					\invert, m.invert.binaryValue, \lag, m.lag], group, \addToTail));
			};
			paramBuses = paramBuses.add(pb);
			extra = extra ++ [m.param, pb.index];
		};
		synth = Synth(defName, [\out, outBus] ++ args ++ extra, group, \addToTail);
		radSynth = scene.radiator.synth(outBus, dirBuses[\az], dirBuses[\el], dirBuses[\spread], dirBuses[\amp], scene.attack, scene.radGroup);
		mappings.do { |m|
			var pb = Bus.control(server, 1);
			mappers = mappers.add(Synth(\mc_map, [\in, fb.bus(m.feature), \out, pb, \lo, m.lo, \hi, m.hi, \curve, m.curve,
				\invert, m.invert.binaryValue, \lag, m.lag], group, \addToHead));
			paramBuses = paramBuses.add(pb);
			target = if (#[az, el, spread, amp].includes(m.param)) { radSynth } { synth };
			target.map(m.param, pb);
		};
	}

	set { |...pairs|
		if (synth.notNil) { synth.set(*pairs) };
	}

	setDir { |az_, el_, spread_, amp_|
		if (dirBuses.isNil) { ^this };
		az_ !? { dirBuses[\az].set(az_) };
		el_ !? { dirBuses[\el].set(el_) };
		spread_ !? { dirBuses[\spread].set(spread_) };
		amp_ !? { dirBuses[\amp].set(amp_) };
	}

	release { |fade = 1|
		if (radSynth.notNil) { radSynth.set(\release, fade, \gate, 0) };
	}

	freeBuses {
		if (outBus.notNil) { outBus.free };
		dirBuses !? { dirBuses.do(_.free) };
		paramBuses.do(_.free);
	}
}
```

- [ ] **Step 4: Write Scene.sc**

`sc/lib/Scene.sc`:
```supercollider
// A scene: a set of layers, event handlers and routines, entered and exited as a whole.
Scene {
	var <name, <buildFunc, <group, <radGroup, <layers, <radiator, <server, <routines, <updateFunc, <state, <progress, <fb, <hub, <attack;

	*new { |name, buildFunc|
		^super.newCopyArgs(name.asSymbol, buildFunc).init
	}

	init {
		layers = [];
		routines = [];
		state = ();
		progress = 0;
		fb = FeatureBus.instance;
	}

	enter { |radiator_, hubAddr, attack_ = 0.01|
		radiator = radiator_;
		server = radiator.server;
		hub = hubAddr;
		attack = attack_;
		group = Group(radiator.layerGroup, \addToTail);
		radGroup = Group(radiator.radGroup, \addToTail);
		buildFunc.value(this);
	}

	add { |layer|
		layer.play(this);
		layers = layers.add(layer);
		^layer
	}

	onEvent { |address, func|
		fb.onEvent(address, func);
	}

	every { |seconds, func|
		var r = Routine { loop { func.value; seconds.wait } }.play(SystemClock);
		routines = routines.add(r);
		^r
	}

	onUpdate { |func|
		updateFunc = func;
	}

	update { |p|
		progress = p;
		updateFunc.value(p);
	}

	report { |key ...values|
		hub !? { hub.sendMsg("/state/" ++ name ++ "/" ++ key, *values) };
	}

	exit { |fade = 4|
		routines.do(_.stop);
		routines = [];
		fb.clearEvents;
		layers.do { |l| l.release(fade) };
		SystemClock.sched(fade + 0.5, {
			group.free;
			radGroup.free;
			layers.do(_.freeBuses);
			nil
		});
	}
}

// Loads scene files on command from the hub.
SceneLoader {
	var <dir, <radiator, <hub, <current, <pending, <lastFade = 0.01, fb, oscFuncs, dependant;

	*new { |dir, radiator, hub|
		^super.newCopyArgs(dir, radiator, hub).init
	}

	init {
		fb = FeatureBus.instance;
		oscFuncs = [
			OSCFunc({ |msg| { this.load(msg[1].asString) }.defer }, '/scene/load'),
			OSCFunc({ |msg| { this.exit(msg[1].asFloat) }.defer }, '/scene/exit'),
			OSCFunc({ |msg| current !? { current.update(msg[1].asFloat) } }, '/scene/progress')
		];
		dependant = { |obj, what| if (what == \names and: { pending.notNil }) { { this.load(pending) }.defer } };
		fb.addDependant(dependant);
	}

	load { |name|
		var path = dir +/+ (name ++ ".scd"), scene;
		if (File.exists(path).not) { ("SceneLoader: scene not found: " ++ path).warn; ^this };
		if (fb.ready.not) { pending = name; ("SceneLoader: waiting for features before loading " ++ name).postln; ^this };
		pending = nil;
		scene = path.load;
		if (scene.isKindOf(Scene).not) { ("SceneLoader: " ++ path ++ " did not return a Scene").warn; ^this };
		if (current.notNil) { this.exit(lastFade) };
		current = scene;
		scene.enter(radiator, hub, lastFade);
		("scene: " ++ name).postln;
	}

	exit { |fade = 4|
		lastFade = fade;
		current !? { current.exit(fade) };
		current = nil;
	}

	free {
		oscFuncs.do(_.free);
		fb.removeDependant(dependant);
	}
}
```

Note: `Radiator` needs a `SynthDef(\mc_test, { |out, freq = 100, amps| Out.ar(out, SinOsc.ar(freq, 0, In.kr(amps, 2).sum * 0.1)) }).add;` for the test; put it in `sc/test/test_scene.scd` before the layer is created rather than in the library.

- [ ] **Step 5: Run the harness**

Run: `sc/test/run.sh`
Expected: all PASS (or skip code 2). Because no server is booted, synth creation only sends messages; that is fine for these language-side checks.

- [ ] **Step 6: Commit**

```bash
git add sc/lib/Layer.sc sc/lib/Scene.sc sc/test/test_scene.scd sc/scenes/_test.scd
git commit -m "feat(sc): Layer, Scene and SceneLoader"
```

---

### Task 20: Layer SynthDefs and the simple layer classes

**Files:**
- Create: `sc/lib/Layers.sc`, `sc/test/test_layers.scd`
- Modify: `sc/microcosmos.scd` (call `LayerDefs.define` right after `Radiator.load`)

**Interfaces:**
- `LayerDefs.define` adds every layer SynthDef. Convention: every layer SynthDef has `out` (mono audio bus) and `gain` (synth-level amplitude); the radiator's `amp` is the scene-level amplitude. SynthDefs: `\mc_partials` (`freq, amps, detune, gain`; `amps` is a 16-channel control bus index), `\mc_modal` (`t_strike, freq, damp, pos, bright, gain`), `\mc_string` (`t_pluck, freq, decay, coef, gain`), `\mc_impulse` (`freq, decay, gain`; one-shot, frees itself), `\mc_agent` (`freq, period, decay, shape, gain, gate`), `\mc_drone` (`freq, calm, gain`), `\mc_noiseband` (`freq, q, gain`), `\mc_sine` (`freq, gain`).
- `PartialBank(name, freq, features, gain)`: Layer over `\mc_partials`, `features` is a list of 16 feature addresses (shorter lists are wrapped to 16). `ModalBody(name, freq, gain)` with `strike(pos, vel)`. `WaveguideString(name, freq, gain)` with `pluck(vel)`. `Drone(name, freq, gain)`. `NoiseBand(name, freq, q, gain)`. `Sine(name, freq, gain)`.

- [ ] **Step 1: Write the failing test**

`sc/test/test_layers.scd`:
```supercollider
(
var failed = false;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
var bank, body, str;
LayerDefs.define;
assert.(SynthDescLib.global[\mc_partials].notNil, "mc_partials defined");
assert.(SynthDescLib.global[\mc_modal].controlNames.includes(\t_strike), "mc_modal has a strike trigger");
assert.(SynthDescLib.global[\mc_string].controlNames.includes(\t_pluck), "mc_string has a pluck trigger");
assert.(SynthDescLib.global[\mc_agent].controlNames.includes(\gate), "mc_agent gated");
[\mc_impulse, \mc_drone, \mc_noiseband, \mc_sine].do { |d| assert.(SynthDescLib.global[d].notNil, d.asString ++ " defined") };
bank = PartialBank(\b, 110, (0..7).collect { |i| "/arm/L/emg/env/" ++ i }, 0.2);
assert.(bank.arrayMappings[0].features.size == 16, "partial bank wraps eight features to sixteen");
assert.(bank.defName == \mc_partials, "partial bank uses mc_partials");
body = ModalBody(\m, 220, 0.3);
assert.(body.respondsTo(\strike), "modal body strikes");
str = WaveguideString(\s, 220, 0.3);
assert.(str.respondsTo(\pluck), "string plucks");
if (failed) { 1.exit } { 0.exit };
)
```

- [ ] **Step 2: Run the harness to verify it fails**

Run: `sc/test/run.sh`
Expected: `ERROR: Class not defined: LayerDefs` (or skip code 2)

- [ ] **Step 3: Write Layers.sc**

`sc/lib/Layers.sc`:
```supercollider
// SynthDefs for every layer, plus thin Layer subclasses.
LayerDefs {
	*define {
		SynthDef(\mc_partials, { |out, freq = 110, amps, detune = 0, gain = 0.2|
			var a = Lag.kr(In.kr(amps, 16), 0.1);
			var freqs = (1..16).collect { |i| freq * i * (1 + (detune * 0.002 * i)) };
			var sig = SinOsc.ar(freqs, 0, a / (1..16).sqrt).sum;
			Out.ar(out, sig * gain * 0.25);
		}).add;

		SynthDef(\mc_modal, { |out, t_strike = 0, freq = 220, damp = 0.5, pos = 0.5, bright = 0.5, gain = 0.3|
			var ratios = #[1, 2.0, 2.4, 3.0, 4.5, 5.33, 6.7, 8.1];
			var exc = LPF.ar(WhiteNoise.ar, bright.linexp(0, 1, 800, 8000)) * Decay2.kr(t_strike, 0.001, 0.02);
			var amps = ratios.collect { |r, i| sin(pos * pi * (i + 1)).abs.max(0.05) / (i + 1) };
			var rings = ratios.collect { |r| damp.linexp(0, 1, 6, 0.15) / r.sqrt };
			var sig = DynKlank.ar(`[ratios * freq, amps, rings], exc);
			Out.ar(out, sig * gain * 0.3);
		}).add;

		SynthDef(\mc_string, { |out, t_pluck = 0, freq = 220, decay = 4, coef = 0.3, gain = 0.3|
			var vel = Latch.kr(t_pluck, t_pluck).max(0.05);
			var sig = Pluck.ar(PinkNoise.ar(vel), T2A.ar(t_pluck), 0.2, 1 / freq.max(20), decay, coef);
			Out.ar(out, sig * gain);
		}).add;

		SynthDef(\mc_impulse, { |out, freq = 440, decay = 0.5, gain = 0.2|
			var sig = Ringz.ar(Impulse.ar(0), freq, decay) * 0.1;
			Line.kr(0, 1, decay + 0.2, doneAction: 2);
			Out.ar(out, sig * gain);
		}).add;

		SynthDef(\mc_agent, { |out, freq = 220, period = 1, decay = 0.3, shape = 0.5, gain = 0.1, gate = 1|
			var trig = Impulse.kr(1 / period.max(0.05));
			var env = Decay2.kr(trig, 0.005, decay);
			var sig = XFade2.ar(SinOsc.ar(freq), LFTri.ar(freq) * 0.6, shape * 2 - 1) * env;
			sig = sig * EnvGen.kr(Env.asr(1, 1, 2), gate, doneAction: 2);
			Out.ar(out, sig * gain);
		}).add;

		SynthDef(\mc_drone, { |out, freq = 55, calm = 0.5, gain = 0.2|
			var ratios = #[1, 1.5, 2, 3, 4, 6];
			var levels = #[1, 0.4, 0.6, 0.3, 0.2, 0.1];
			var det = 6.collect { |i| 1 + (LFNoise1.kr(0.05 + (i * 0.01)) * 0.003 * (1 - calm)) };
			var sig = Mix(SinOsc.ar(freq * ratios * det) * levels);
			sig = LPF.ar(sig, calm.linexp(0, 1, 3000, 300));
			Out.ar(out, sig * gain * 0.2);
		}).add;

		SynthDef(\mc_noiseband, { |out, freq = 500, q = 0.05, gain = 0.2|
			Out.ar(out, BPF.ar(PinkNoise.ar, Lag.kr(freq, 0.1), q.max(0.01)) * Lag.kr(gain, 0.05));
		}).add;

		SynthDef(\mc_sine, { |out, freq = 440, gain = 0.1|
			Out.ar(out, SinOsc.ar(Lag.kr(freq, 0.1)) * Lag.kr(gain, 0.05));
		}).add;
	}
}

PartialBank : Layer {
	*new { |name, freq = 110, features, gain = 0.2|
		var l = super.new(name, \mc_partials, [\freq, freq, \gain, gain]);
		l.mapArray(\amps, features.wrapExtend(16));
		^l
	}
}

ModalBody : Layer {
	*new { |name, freq = 220, gain = 0.3|
		^super.new(name, \mc_modal, [\freq, freq, \gain, gain])
	}
	strike { |pos = 0.5, vel = 1|
		this.set(\pos, pos, \t_strike, vel.clip(0.05, 1));
	}
}

WaveguideString : Layer {
	*new { |name, freq = 220, gain = 0.3|
		^super.new(name, \mc_string, [\freq, freq, \gain, gain])
	}
	pluck { |vel = 1|
		this.set(\t_pluck, vel.clip(0.05, 1));
	}
}

Drone : Layer {
	*new { |name, freq = 55, gain = 0.2|
		^super.new(name, \mc_drone, [\freq, freq, \gain, gain])
	}
}

NoiseBand : Layer {
	*new { |name, freq = 500, q = 0.05, gain = 0.2|
		^super.new(name, \mc_noiseband, [\freq, freq, \q, q, \gain, gain])
	}
}

Sine : Layer {
	*new { |name, freq = 440, gain = 0.1|
		^super.new(name, \mc_sine, [\freq, freq, \gain, gain])
	}
}
```

- [ ] **Step 4: Call LayerDefs.define from the boot file**

In `sc/microcosmos.scd`, inside `s.doWhenBooted`, add `LayerDefs.define;` on the line after `radiator = Radiator.load(...)`.

- [ ] **Step 5: Run the harness**

Run: `sc/test/run.sh`
Expected: all PASS (or skip code 2)

- [ ] **Step 6: Commit**

```bash
git add sc/lib/Layers.sc sc/test/test_layers.scd sc/microcosmos.scd
git commit -m "feat(sc): layer synthdefs and simple layer classes"
```

---

### Task 21: PendulumChain, Automaton and Ecosystem

**Files:**
- Create: `sc/lib/Simulations.sc`, `sc/test/test_simulations.scd`
- Modify: `sc/lib/Scene.sc` (add `onExit(func)`; `exit` calls each registered function before releasing layers)

**Interfaces:**
- `PendulumChain(scene, n=5, baseFreq=110, lengths=nil)`: a chain of coupled pendulums, each driving a `WaveguideString` added to the scene. `setForce(array)` sets one external torque per pendulum, `step(dt=0.05)` integrates (four substeps), plucks a string on every zero crossing whose angular speed exceeds 0.3 rad/s with velocity proportional to the speed, and reports `/state/<scene>/pendulum theta...` to the hub. `theta`, `omega`, `strings`. Parameters `k` (coupling), `damping`, `g`.
- `Automaton(scene, n=16, rule=110, root=55, scale=nil)`: a one-dimensional cellular automaton. `seedFunc` is a function returning an n-array of 0 or 1 that is OR-ed into the cells every step. `step` computes the next generation, spawns one `\mc_impulse` per live cell on one of six fixed-direction outputs (cell i uses output i mod 6, at azimuth i/6 of a turn), and reports `/state/<scene>/automaton cells...`. `cells`, `rule`. `decay` seconds per impulse (default 0.6). `free` releases the six radiator synths and frees the buses (registered with `scene.onExit`).
- `Ecosystem(scene, size=12, root=110)`: a population of `\mc_agent` synths with genomes `(ratio, period, decay, shape, az)`. `setEnvironment(targetPeriod, targetRatio, mutation)`. `generation` scores fitness, kills the least fit third, and refills from mutated copies of the fittest. `pop`, `generationCount`. `free` registered with `scene.onExit`. Fitness: `1 - min(1, |period - targetPeriod| / targetPeriod)` plus `0.5 * (1 - |ratio/12 - targetRatio|)`.
- `Scene.onExit(func)`: registers a function run at the start of `exit`.

- [ ] **Step 1: Write the failing test**

`sc/test/test_simulations.scd`:
```supercollider
(
var failed = false, root = "MICROCOSMOS_ROOT".getenv;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
var fb = FeatureBus(Server.default);
var rad = Radiator.load(Server.default, "stereo", root +/+ "config/speaker-hemisphere.json", 0.7);
var scene = Scene(\sim, { });
var chain, auto, eco, before, seedCalls = 0, exited = false;
LayerDefs.define;
scene.enter(rad, nil, 0.01);
chain = PendulumChain(scene, 3, 110);
chain.setForce([5, 0, 0]);
10.do { chain.step(0.05) };
assert.(chain.theta[0].abs > 0.01, "forced pendulum moves");
assert.(chain.theta[1].abs > 0.0, "coupling moves the neighbour");
assert.(chain.strings.size == 3, "one string per pendulum");
auto = Automaton(scene, 8, 110, 55);
auto.seedFunc = { seedCalls = seedCalls + 1; [1, 0, 0, 0, 0, 0, 0, 0] };
before = auto.cells.copy;
auto.step;
assert.(auto.cells[0] == 1, "seed is OR-ed into the cells");
assert.(auto.cells != before, "cells changed after a step");
assert.(seedCalls == 1, "seed function called once per step");
eco = Ecosystem(scene, 6, 110);
assert.(eco.pop.size == 6, "population created");
eco.setEnvironment(1.0, 0.5, 0.2);
eco.generation;
assert.(eco.pop.size == 6, "population size kept after a generation");
assert.(eco.generationCount == 1, "generation counted");
scene.onExit { exited = true };
scene.exit(0.1);
assert.(exited, "onExit hooks run");
if (failed) { 1.exit } { 0.exit };
)
```

- [ ] **Step 2: Run the harness to verify it fails**

Run: `sc/test/run.sh`
Expected: `ERROR: Class not defined: PendulumChain` (or skip code 2)

- [ ] **Step 3: Add onExit to Scene.sc**

In `Scene`, add `exitFuncs` to the `var` line, initialise `exitFuncs = [];` in `init`, add the method:
```supercollider
	onExit { |func|
		exitFuncs = exitFuncs.add(func);
	}
```
and as the first line of `exit` add `exitFuncs.do(_.value); exitFuncs = [];`.

- [ ] **Step 4: Write Simulations.sc**

`sc/lib/Simulations.sc`:
```supercollider
// Language-side simulations that drive layers: a pendulum chain, a cellular automaton and an evolving population.

PendulumChain {
	var <scene, <n, <baseFreq, <lengths, <strings, <theta, <omega, <force, <lastSign;
	var <>k = 2.0, <>damping = 0.15, <>g = 9.81;

	*new { |scene, n = 5, baseFreq = 110, lengths|
		^super.new.init(scene, n, baseFreq, lengths)
	}

	init { |scene_, n_, baseFreq_, lengths_|
		scene = scene_; n = n_; baseFreq = baseFreq_;
		lengths = lengths_ ?? { n.collect { |i| 0.6 + (i * 0.25) } };
		theta = 0.0 ! n; omega = 0.0 ! n; force = 0.0 ! n; lastSign = 0 ! n;
		strings = n.collect { |i|
			var s = WaveguideString(("pend" ++ i).asSymbol, baseFreq * (lengths[0] / lengths[i]).sqrt * #[1, 1.5, 2, 2.5, 3, 4, 5, 6].wrapAt(i), 0.3);
			s.dir(az: (i / n) - 0.5, el: 0.2, spread: 0.3);
			scene.add(s);
		};
	}

	setForce { |arr|
		force = arr.wrapExtend(n);
	}

	step { |dt = 0.05|
		var sub = 4, h = dt / sub;
		sub.do {
			var acc = n.collect { |i|
				var coupling = 0.0;
				if (i > 0) { coupling = coupling + (k * (theta[i - 1] - theta[i])) };
				if (i < (n - 1)) { coupling = coupling + (k * (theta[i + 1] - theta[i])) };
				(g / lengths[i] * sin(theta[i])).neg - (damping * omega[i]) + coupling + force[i]
			};
			n.do { |i|
				omega[i] = omega[i] + (acc[i] * h);
				theta[i] = theta[i] + (omega[i] * h);
			};
		};
		n.do { |i|
			var sign = theta[i].sign;
			if ((sign != lastSign[i]) and: { omega[i].abs > 0.3 }) { strings[i].pluck(omega[i].abs.clip(0.3, 3) / 3) };
			lastSign[i] = sign;
		};
		scene.report(\pendulum, *theta);
	}
}

Automaton {
	var <scene, <n, <>rule, <root, <scale, <cells, <>seedFunc, <>decay = 0.6, outBuses, dirs, rads;

	*new { |scene, n = 16, rule = 110, root = 55, scale|
		^super.new.init(scene, n, rule, root, scale)
	}

	init { |scene_, n_, rule_, root_, scale_|
		var server;
		scene = scene_; n = n_; rule = rule_; root = root_;
		server = scene.server;
		scale = scale_ ?? { [0, 2, 4, 7, 9, 12, 14, 16, 19, 21, 24, 26, 28, 31, 33, 36] };
		cells = 0 ! n; cells[n div: 2] = 1;
		seedFunc = { 0 ! n };
		outBuses = 6.collect { Bus.audio(server, 1) };
		dirs = 6.collect { |i|
			var d = (az: Bus.control(server, 1), el: Bus.control(server, 1), spread: Bus.control(server, 1), amp: Bus.control(server, 1));
			d[\az].set(i / 6); d[\el].set(0.1); d[\spread].set(0.2); d[\amp].set(1);
			d
		};
		rads = 6.collect { |i| scene.radiator.synth(outBuses[i], dirs[i][\az], dirs[i][\el], dirs[i][\spread], dirs[i][\amp], scene.attack, scene.radGroup) };
		scene.onExit { this.free };
	}

	step {
		var next = n.collect { |i|
			var l = cells.wrapAt(i - 1), c = cells[i], r = cells.wrapAt(i + 1);
			(rule >> ((l * 4) + (c * 2) + r)) & 1
		};
		var seed = seedFunc.value.wrapExtend(n);
		cells = n.collect { |i| max(next[i], seed[i]) };
		cells.do { |c, i|
			if (c == 1) {
				Synth(\mc_impulse, [\out, outBuses[i % 6], \freq, (root.cpsmidi + scale.wrapAt(i)).midicps, \decay, decay, \gain, 0.3], scene.group, \addToTail);
			};
		};
		scene.report(\automaton, *cells);
	}

	setAmp { |amp|
		dirs.do { |d| d[\amp].set(amp) };
	}

	free {
		rads.do { |r| r.set(\release, 1, \gate, 0) };
		SystemClock.sched(2, { outBuses.do(_.free); dirs.do { |d| d.do(_.free) }; nil });
	}
}

Ecosystem {
	var <scene, <size, <root, <pop, <generationCount = 0, <mutation = 0.1, <targetPeriod = 1.0, <targetRatio = 0.5;

	*new { |scene, size = 12, root = 110|
		^super.new.init(scene, size, root)
	}

	init { |scene_, size_, root_|
		scene = scene_; size = size_; root = root_;
		pop = size.collect { this.spawn(this.randomGenome) };
		scene.onExit { this.free };
	}

	randomGenome {
		^(ratio: rrand(1, 12), period: exprand(0.3, 4.0), decay: exprand(0.1, 2.0), shape: 1.0.rand, az: 1.0.rand)
	}

	spawn { |genome|
		var server = scene.server;
		var out = Bus.audio(server, 1);
		var dirs = (az: Bus.control(server, 1), el: Bus.control(server, 1), spread: Bus.control(server, 1), amp: Bus.control(server, 1));
		var synth, rad;
		dirs[\az].set(genome.az); dirs[\el].set(0.2); dirs[\spread].set(0.4); dirs[\amp].set(1);
		synth = Synth(\mc_agent, [\out, out, \freq, root * genome.ratio / 2, \period, genome.period, \decay, genome.decay,
			\shape, genome.shape, \gain, 0.08], scene.group, \addToTail);
		rad = scene.radiator.synth(out, dirs[\az], dirs[\el], dirs[\spread], dirs[\amp], 1.0, scene.radGroup);
		^(genome: genome, synth: synth, rad: rad, out: out, dirs: dirs, age: 0, fitness: 0)
	}

	kill { |agent|
		agent.synth.set(\gate, 0);
		agent.rad.set(\release, 2, \gate, 0);
		SystemClock.sched(3, { agent.out.free; agent.dirs.do(_.free); nil });
	}

	fitness { |agent|
		var g = agent.genome;
		^(1 - ((g.period - targetPeriod).abs / targetPeriod).min(1)) + (0.5 * (1 - ((g.ratio / 12) - targetRatio).abs))
	}

	mutate { |g|
		^(ratio: (g.ratio + (mutation * 12 * 1.0.rand2)).round.clip(1, 16),
			period: (g.period * (1 + (mutation * 2 * 1.0.rand2))).clip(0.2, 6),
			decay: (g.decay * (1 + (mutation * 1.0.rand2))).clip(0.05, 4),
			shape: (g.shape + (mutation * 1.0.rand2)).clip(0, 1),
			az: (g.az + (mutation * 0.5.rand2)).wrap(0, 1))
	}

	setEnvironment { |period, ratio, mut|
		targetPeriod = period.max(0.2); targetRatio = ratio.clip(0, 1); mutation = mut.clip(0.005, 0.8);
	}

	generation {
		var sorted, nKill;
		pop.do { |a| a.fitness = this.fitness(a); a.age = a.age + 1 };
		sorted = pop.copy.sort { |a, b| a.fitness > b.fitness };
		nKill = (size / 3).asInteger.max(1);
		sorted.copyRange(size - nKill, size - 1).do { |a| this.kill(a) };
		pop = sorted.copyRange(0, size - nKill - 1);
		nKill.do { |i| pop = pop.add(this.spawn(this.mutate(pop[i % pop.size].genome))) };
		generationCount = generationCount + 1;
		scene.report(\ecosystem, generationCount, *pop.collect { |a| [a.genome.ratio, a.genome.period, a.genome.az] }.flat);
	}

	free {
		pop.do { |a| this.kill(a) };
		pop = [];
	}
}
```

- [ ] **Step 5: Run the harness**

Run: `sc/test/run.sh`
Expected: all PASS (or skip code 2)

- [ ] **Step 6: Commit**

```bash
git add sc/lib/Simulations.sc sc/lib/Scene.sc sc/test/test_simulations.scd
git commit -m "feat(sc): pendulum chain, cellular automaton and ecosystem simulations"
```

---

### Task 22: The scenes

**Files:**
- Create: `sc/scenes/sandbox.scd`, `sc/scenes/tension-spectrum.scd`, `sc/scenes/struck-body.scd`, `sc/scenes/pendulum.scd`, `sc/scenes/automaton.scd`, `sc/scenes/ecosystem.scd`, `sc/scenes/ghost.scd`, `sc/scenes/slow-tide.scd`, `sc/test/test_scenes.scd`

**Interfaces:**
- Consumes everything above. Each file returns a `Scene`. Event args are `[t, ...]`: EMG onset `[t, channel, magnitude]`, IMU spike `[t, magnitude]`, mic onset `[t, magnitude]`, breath in `[t, period]`, heartbeat `[t, period]`, state change `[t, old, new]`.
- The test loads every scene file on an unbooted server with a synthetic feature list and checks it returns a Scene with at least one layer, and that `exit` runs without error.

- [ ] **Step 1: Write the failing test**

`sc/test/test_scenes.scd`:
```supercollider
(
var failed = false, root = "MICROCOSMOS_ROOT".getenv;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
var fb = FeatureBus(Server.default);
var rad = Radiator.load(Server.default, "hemisphere", root +/+ "config/speaker-hemisphere.json", 0.7);
var me = NetAddr("127.0.0.1", NetAddr.langPort);
var names = ["/body/qom/fast", "/body/qom/mid", "/body/qom/slow", "/body/still", "/body/still_time", "/arms/asym", "/arms/coherence",
	"/head/imu/yaw", "/head/eeg/band/alpha/L", "/head/eeg/band/alpha/R", "/head/fnirs/hbo", "/head/ppg/hr", "/head/ppg/phase", "/mic/breath/phase", "/mic/level/fast", "/ghost/coherence"]
	++ (0..7).collect { |i| "/arm/L/emg/env/" ++ i } ++ (0..7).collect { |i| "/arm/R/emg/env/" ++ i }
	++ ["/arm/L/emg/total/fast", "/arm/R/emg/total/fast", "/arm/L/emg/total/mid", "/arm/R/emg/total/mid", "/arm/L/emg/centroid", "/arm/R/emg/centroid",
		"/arm/L/imu/qom/fast", "/arm/R/imu/qom/fast", "/arm/L/imu/qom/mid", "/arm/R/imu/qom/mid", "/arm/L/imu/tilt/pitch", "/arm/R/imu/tilt/pitch", "/arm/L/imu/tilt/roll", "/arm/R/imu/tilt/roll"]
	++ (0..7).collect { |i| "/ghost/arm/L/emg/env/" ++ i };
var scenes = ["sandbox", "tension-spectrum", "struck-body", "pendulum", "automaton", "ecosystem", "ghost", "slow-tide"];
LayerDefs.define;
me.sendMsg('/features/names', *names);
me.sendMsg('/features/values', 0.0, *(0.3 ! names.size));
SystemClock.sched(0.3, {
	scenes.do { |name|
		var scene = (root +/+ "sc/scenes" +/+ (name ++ ".scd")).load;
		assert.(scene.isKindOf(Scene), name ++ " returns a Scene");
		scene.enter(rad, nil, 0.01);
		assert.(scene.layers.size > 0 or: { scene.state.size > 0 }, name ++ " builds layers or state");
		scene.update(0.5);
		scene.exit(0.1);
	};
	nil
});
SystemClock.sched(1.0, { if (failed) { 1.exit } { 0.exit }; nil });
)
```

- [ ] **Step 2: Run the harness to verify it fails**

Run: `sc/test/run.sh`
Expected: FAIL lines for missing scene files (or skip code 2)

- [ ] **Step 3: Write the scene files**

`sc/scenes/sandbox.scd`:
```supercollider
// Sandbox: every sensor family audible on its own, for calibration and learning.
Scene(\sandbox, { |scene|
	var bell = ModalBody(\bell, 330, 0.3);
	var motion = NoiseBand(\motion, 400, 0.1, 0);
	#[\L, \R].do { |side, i|
		var s = Sine(("sine" ++ side).asSymbol, 220, 0);
		s.map(\freq, "/arm/" ++ side ++ "/imu/tilt/pitch", 110, 880, 2);
		s.map(\gain, "/arm/" ++ side ++ "/emg/total/fast", 0, 0.25);
		s.dir(az: [0.8, 0.2][i], el: 0.1, spread: 0.3);
		scene.add(s);
	};
	motion.map(\gain, "/body/qom/fast", 0, 0.4);
	motion.map(\freq, "/head/imu/yaw", 200, 2000, 3);
	motion.dir(spread: 1);
	scene.add(motion);
	bell.dir(el: 0.8, spread: 0.6);
	scene.add(bell);
	scene.onEvent('/arm/L/emg/onset', { |a| bell.strike(0.3, a[2]) });
	scene.onEvent('/arm/R/emg/onset', { |a| bell.strike(0.7, a[2]) });
	scene.onEvent('/mic/onset', { |a| bell.strike(0.5, a[1]) });
	scene.onEvent('/head/ppg/beat', { |a| bell.strike(0.5, 0.15) });
})
```

`sc/scenes/tension-spectrum.scd`:
```supercollider
// Tension Spectrum: sixteen partials per arm over two fundamentals tuned to beat; amplitudes from the EMG envelopes;
// the whole spectrum only appears with stillness and grows with time spent still (inverse microinteraction).
Scene(\tension_spectrum, { |scene|
	#[\L, \R].do { |side, i|
		var feats = (0..7).collect { |c| "/arm/" ++ side ++ "/emg/env/" ++ c };
		var bank = PartialBank(("bank" ++ side).asSymbol, [55, 55.4][i], feats ++ feats, 0.25);
		bank.map(\amp, "/body/qom/mid", 0, 1, 2, invert: true, lag: 0.5);
		bank.map(\gain, "/body/still_time", 0.05, 0.35, -2, lag: 2);
		bank.map(\detune, "/arm/" ++ side ++ "/imu/qom/mid", 0, 1, 0, false, 0.3);
		bank.map(\az, "/head/imu/yaw", [-0.7, -0.3][i], [0.3, 0.7][i]);
		bank.dir(el: 0.2, spread: 0.4);
		scene.add(bank);
	};
})
```

`sc/scenes/struck-body.scd`:
```supercollider
// Struck Body: three modal bodies struck by muscle onsets, postural spikes, breath and voice. Tension damps them. Silence between events.
Scene(\struck_body, { |scene|
	var plate = ModalBody(\plate, 82, 0.35);
	var bell = ModalBody(\bell, 247, 0.3);
	var bowl = ModalBody(\bowl, 660, 0.25);
	plate.map(\damp, "/arm/L/emg/total/mid", 0.1, 0.9);
	bell.map(\damp, "/arms/asym", 0.2, 0.8);
	bowl.map(\damp, "/arm/R/emg/total/mid", 0.1, 0.9);
	[plate, bell, bowl].do { |b, i|
		b.map(\bright, "/body/qom/slow", 0.2, 0.8);
		b.map(\az, "/head/imu/yaw", -0.5, 0.5);
		b.dir(el: [0.1, 0.4, 0.8][i], spread: [0.3, 0.5, 0.7][i]);
		scene.add(b);
	};
	scene.onEvent('/arm/L/emg/onset', { |a| plate.strike(a[1] / 8, a[2]) });
	scene.onEvent('/arm/R/emg/onset', { |a| bowl.strike(a[1] / 8, a[2]) });
	scene.onEvent('/arm/L/imu/spike', { |a| bell.strike(0.2, a[1]) });
	scene.onEvent('/arm/R/imu/spike', { |a| bell.strike(0.8, a[1]) });
	scene.onEvent('/mic/onset', { |a| bell.strike(0.5, a[1]) });
	scene.onEvent('/mic/breath/in', { |a| plate.strike(0.5, 0.2) });
	scene.onEvent('/body/state/change', { |a| bowl.strike(0.5, 0.4) });
})
```

`sc/scenes/pendulum.scd`:
```supercollider
// Pendulum: sway is the force on a chain of coupled pendulums; their swings pluck strings and keep ringing after the body stops.
Scene(\pendulum, { |scene|
	var chain = PendulumChain(scene, 5, 110);
	var drone = Drone(\drone, 55, 0.15);
	var fb = scene.fb;
	drone.map(\calm, "/body/qom/slow", 0, 1, 0, true, 2);
	drone.map(\amp, "/body/still_time", 0.2, 1, -2, false, 2);
	drone.dir(spread: 1);
	scene.add(drone);
	scene.every(0.05, {
		var l = fb.value("/arm/L/imu/tilt/roll") - 0.5, r = fb.value("/arm/R/imu/tilt/roll") - 0.5;
		var q = fb.value("/body/qom/fast");
		chain.setForce([l * 12, q * 6, (l + r) * 4, q * 6, r * 12]);
		chain.step(0.05);
	});
})
```

`sc/scenes/automaton.scd`:
```supercollider
// Automaton: the sixteen EMG channels seed a cellular automaton clocked by breath (or heart, or a slow fallback clock);
// every live cell fires an impulse through a tuned resonator on one of the six drivers.
Scene(\automaton, { |scene|
	var auto = Automaton(scene, 16, 110, 55);
	var fb = scene.fb;
	var lastClock = 0, fallback = 4.0;
	var tick = { lastClock = SystemClock.seconds; auto.step };
	auto.seedFunc = {
		(0..7).collect { |i| (fb.value("/arm/L/emg/env/" ++ i) > 0.5).binaryValue }
		++ (0..7).collect { |i| (fb.value("/arm/R/emg/env/" ++ i) > 0.5).binaryValue }
	};
	scene.onEvent('/mic/breath/in', { tick.value });
	scene.onEvent('/head/ppg/beat', { if (fb.value("/hub/alive/mic") < 0.5) { tick.value } });
	scene.every(0.25, {
		if (SystemClock.seconds - lastClock > (fallback * 2)) { tick.value };
		auto.setAmp(fb.value("/body/qom/mid").linlin(0, 1, 1, 0.2));
	});
	scene.onUpdate { |p| auto.rule = [110, 30, 90, 150].wrapAt((p * 4).floor) };
})
```

`sc/scenes/ecosystem.scd`:
```supercollider
// Ecosystem: a population of pulsing agents evolves under the slow features. Stillness converges it; motion diversifies it.
Scene(\ecosystem, { |scene|
	var eco = Ecosystem(scene, 12, 110);
	var fb = scene.fb;
	scene.every(10, {
		var period = 1.0, headAlive = fb.value("/hub/alive/head") > 0.5, micAlive = fb.value("/hub/alive/mic") > 0.5;
		if (headAlive) { period = 60 / fb.value("/head/ppg/hr").linlin(0, 1, 40, 140) };
		if (headAlive.not and: micAlive) { period = 4.0 };
		eco.setEnvironment(period, fb.value("/arms/asym"), fb.value("/body/qom/slow").linlin(0, 1, 0.02, 0.4));
		eco.generation;
	});
})
```

`sc/scenes/ghost.scd`:
```supercollider
// Ghost: your logged micromotion as a second body. Two partial banks, one live and one from the log; a drone opens with coherence.
Scene(\ghost, { |scene|
	var live = PartialBank(\live, 110, (0..7).collect { |i| "/arm/L/emg/env/" ++ i } ++ (0..7).collect { |i| "/arm/R/emg/env/" ++ i }, 0.25);
	var ghost = PartialBank(\ghost, 110.6, (0..7).collect { |i| "/ghost/arm/L/emg/env/" ++ i } ++ (0..7).collect { |i| "/ghost/arm/R/emg/env/" ++ i }, 0.25);
	var drone = Drone(\coh, 55, 0.12);
	live.map(\amp, "/body/qom/mid", 0, 1, 2, true, 0.5);
	live.dir(az: -0.15, el: 0.2, spread: 0.4);
	ghost.map(\amp, "/ghost/body/qom/mid", 0, 1, 2, true, 0.5);
	ghost.dir(az: 0.15, el: 0.2, spread: 0.4);
	drone.map(\calm, "/ghost/coherence", 0, 1);
	drone.map(\amp, "/ghost/coherence", 0, 1, 3);
	drone.dir(el: 0.9, spread: 1);
	scene.add(live); scene.add(ghost); scene.add(drone);
})
```

`sc/scenes/slow-tide.scd`:
```supercollider
// Slow Tide: a drone whose calm follows alpha power and whose pitch drifts with oxygenation; a pulse slightly slower than the heart.
Scene(\slow_tide, { |scene|
	var drone = Drone(\tide, 48, 0.2);
	var pulse = Layer(\pulse, \mc_agent, [\freq, 96, \period, 1.0, \decay, 0.4, \shape, 0.2, \gain, 0.08]);
	var fb = scene.fb;
	drone.map(\calm, "/head/eeg/band/alpha/L", 0, 1, 0, false, 5);
	drone.map(\freq, "/head/fnirs/hbo", 44, 52, 0, false, 10);
	drone.map(\amp, "/body/qom/slow", 0.3, 1, 0, true, 5);
	drone.dir(spread: 1);
	scene.add(drone);
	pulse.map(\amp, "/body/still", 0, 1, 0, false, 3);
	pulse.dir(el: 0.5, spread: 0.8);
	scene.add(pulse);
	scene.every(2, {
		var hr = fb.value("/head/ppg/hr").linlin(0, 1, 40, 140);
		pulse.set(\period, 60 / hr * 1.1);
	});
})
```

- [ ] **Step 4: Run the harness**

Run: `sc/test/run.sh`
Expected: all PASS (or skip code 2)

- [ ] **Step 5: Commit**

```bash
git add sc/scenes sc/test/test_scenes.scd
git commit -m "feat(sc): the first scene set"
```

---

### Task 23: Server smoke test, spike scripts and README

**Files:**
- Create: `sc/test/smoke.sh`, `sc/test/smoke.scd`, `spikes/README.md`, `spikes/lsl_probe.py`, `spikes/sifi_udp_probe.py`, `spikes/sc_6ch.scd`, `README.md`

**Interfaces:**
- `sc/test/smoke.sh`: boots a real server (stereo, default device), starts the hub replaying a synthetic session, loads every scene from the default set list for 4 s each, and reports whether the server stayed up with synths playing. Needs a working audio system; the harness in `sc/test/run.sh` does not run it.
- `spikes/lsl_probe.py DURATION [--match TEXT]`: lists LSL streams and prints measured sample rates and chunk intervals.
- `spikes/sifi_udp_probe.py PORT DURATION`: counts sifibridge UDP packets per type and their sample rates.
- `spikes/sc_6ch.scd`: prints audio devices, boots with `config/sc.json`, plays a 1 s tone on each output in turn.

- [ ] **Step 1: Write the smoke test**

`sc/test/smoke.scd`:
```supercollider
// Boots a real server, feeds it synthetic features via the hub replay, and loads every scene briefly.
(
var root = "MICROCOSMOS_ROOT".getenv, failed = false;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
var s = Server.default, scenes = ["sandbox", "tension-spectrum", "struck-body", "pendulum", "automaton", "ecosystem", "ghost", "slow-tide"];
s.options.numOutputBusChannels = 2;
s.waitForBoot {
	var fb = FeatureBus(s), rad, loader, me = NetAddr("127.0.0.1", NetAddr.langPort);
	rad = Radiator.load(s, "stereo", root +/+ "config/speaker-hemisphere.json", 0.5);
	LayerDefs.define;
	s.sync;
	loader = SceneLoader(root +/+ "sc/scenes", rad, NetAddr("127.0.0.1", 57130));
	assert.(s.serverRunning, "server booted");
	Routine {
		var t0 = Main.elapsedTime;
		while { fb.ready.not and: { (Main.elapsedTime - t0) < 20 } } { 0.2.wait };
		assert.(fb.ready, "features arrived from the hub");
		scenes.do { |name|
			me.sendMsg('/scene/load', name);
			3.wait;
			s.queryAllNodes;
			assert.(s.numSynths > 2, name ++ " has synths playing (" ++ s.numSynths ++ ")");
			me.sendMsg('/scene/exit', 0.5);
			1.wait;
		};
		assert.(s.serverRunning, "server still running at the end");
		if (failed) { 1.exit } { 0.exit };
	}.play;
};
)
```

`sc/test/smoke.sh`:
```bash
#!/usr/bin/env bash
# Full smoke test with a real audio server and the hub replaying a synthetic session. Needs PipeWire/JACK.
set -e
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
CONF="$ROOT/sc/sclang_conf.yaml"
printf 'includePaths:\n    - %s/sc/lib\nexcludePaths: []\npostInlineWarnings: false\n' "$ROOT" > "$CONF"
export MICROCOSMOS_ROOT="$ROOT" QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"
[ -d recordings/synthetic ] || .venv/bin/python -m microcosmos_hub synth recordings/synthetic --duration 60
.venv/bin/python -m microcosmos_hub run --replay recordings/synthetic --no-record --setlist setlists/default.yaml > /tmp/mc_hub.log 2>&1 &
HUB=$!
trap 'kill $HUB 2>/dev/null || true' EXIT
sleep 2
timeout 120 sclang -l "$CONF" sc/test/smoke.scd 2>&1 | grep -E "^(PASS|FAIL)|ERROR|ready"
```

Run: `chmod +x sc/test/smoke.sh`

- [ ] **Step 2: Write the spike scripts**

`spikes/lsl_probe.py`:
```python
"""List LSL streams and measure their real sample rates. Usage: lsl_probe.py [duration] [--match TEXT]"""
import sys, time
import pylsl

dur = float(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else 20.0
match = sys.argv[sys.argv.index("--match") + 1] if "--match" in sys.argv else ""
infos = [i for i in pylsl.resolve_streams(wait_time=3.0) if match in i.name() or match in i.source_id()]
if not infos:
    print("no LSL streams found"); sys.exit(1)
inlets = []
for i in infos:
    print(f"{i.name():40s} type={i.type():8s} ch={i.channel_count():3d} nominal={i.nominal_srate():7.1f} Hz  src={i.source_id()}")
    inlets.append((i.name(), pylsl.StreamInlet(i, max_chunklen=128)))
counts = {n: 0 for n, _ in inlets}; chunks = {n: [] for n, _ in inlets}
t0 = time.time()
while time.time() - t0 < dur:
    for n, inl in inlets:
        chunk, ts = inl.pull_chunk(timeout=0.0)
        if ts:
            counts[n] += len(ts); chunks[n].append(time.time())
    time.sleep(0.002)
el = time.time() - t0
for n, _ in inlets:
    iv = [b - a for a, b in zip(chunks[n], chunks[n][1:])]
    print(f"{n:40s} measured {counts[n]/el:7.1f} Hz over {el:.1f} s, {len(chunks[n])} chunks, mean interval {sum(iv)/max(len(iv),1)*1000:.1f} ms")
```

`spikes/sifi_udp_probe.py`:
```python
"""Count sifibridge UDP JSON packets per type. Usage: sifi_udp_probe.py PORT [duration]"""
import json, socket, sys, time
port = int(sys.argv[1]); dur = float(sys.argv[2]) if len(sys.argv) > 2 else 20.0
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); sock.bind(("127.0.0.1", port)); sock.settimeout(0.5)
counts, samples = {}, {}
t0 = time.time()
while time.time() - t0 < dur:
    try:
        data, _ = sock.recvfrom(65536)
    except socket.timeout:
        continue
    for line in data.decode(errors="ignore").splitlines():
        try:
            pkt = json.loads(line)
        except ValueError:
            continue
        pt = pkt.get("packet_type", "?"); counts[pt] = counts.get(pt, 0) + 1
        d = pkt.get("data") or {}
        if d:
            samples[pt] = samples.get(pt, 0) + len(next(iter(d.values())))
el = time.time() - t0
for pt in counts:
    print(f"{pt:14s} {counts[pt]:6d} packets, {samples.get(pt,0)/el:8.1f} samples/s")
if not counts:
    print("no packets received")
```

`spikes/sc_6ch.scd`:
```supercollider
// Lists audio devices, boots with config/sc.json, and plays a tone on each output in turn.
(
var root = "MICROCOSMOS_ROOT".getenv ?? { thisProcess.nowExecutingPath.dirname.dirname };
var cfg = File.readAllString(root +/+ "config/sc.json").parseJSON;
var n = cfg["numOutputs"].asString.asInteger;
"devices:".postln; ServerOptions.devices.do(_.postln);
Server.default.options.numOutputBusChannels = n;
if (cfg["device"].notNil and: { cfg["device"].asString != "null" }) { Server.default.options.device = cfg["device"].asString };
Server.default.waitForBoot {
	Routine {
		n.do { |i|
			("output " ++ i).postln;
			{ Out.ar(i, SinOsc.ar(220 * (i + 1)) * EnvGen.kr(Env.perc(0.01, 0.8), doneAction: 2) * 0.3) }.play;
			1.wait;
		};
		"done".postln;
		0.exit;
	}.play;
};
)
```

`spikes/README.md`:
```markdown
# Hardware spikes

Run these with the hardware switched on. Each answers one question and should take under fifteen minutes.

## 1. Two SiFiBands into the hub

Path A, UDP JSON (deterministic, documented schema). One bridge per band, each on its own port:

    tools/sifibridge --udp-out 127.0.0.1:8841 --no-stdout-data -p
    >>> list ble
    >>> create left
    >>> connect <MAC of left band>
    >>> configure channels off on off on off
    >>> start

Then in another terminal: `.venv/bin/python spikes/sifi_udp_probe.py 8841 20`. Repeat with port 8842 for the right band.
Expected: `emg_armband` near 2000 samples/s and `imu` near 50 samples/s. The hub's default config uses these ports.

Path B, LSL: start the bridge with `--lsl` instead and run `.venv/bin/python spikes/lsl_probe.py 20 --match SiFi`. Note the stream names printed;
put the distinguishing text into `config/config.yaml` as `arm_L: {type: sifi_lsl, match: <text>}`.

## 2. Muse S Athena on Linux

    .venv/bin/OpenMuse find
    .venv/bin/OpenMuse stream --address <MAC>
    .venv/bin/python spikes/lsl_probe.py 20 --match Muse

Expected: `Muse-EEG` at 256 Hz, `Muse-ACCGYRO` at 52 Hz, `Muse-OPTICS` at 64 Hz. If Bluetooth pairing fails on Linux, run OpenMuse on
another machine on the same network; LSL streams cross the network and the hub is unchanged. Alternative: the Mind Monitor app streaming OSC
(a small adapter in the hub would be needed; not written yet).

## 3. Six outputs through PipeWire

Set `config/sc.json`: `"output": "hemisphere"`, `"numOutputs": 6`, and `"device"` to the interface name shown by the script.

    MICROCOSMOS_ROOT=$PWD QT_QPA_PLATFORM=offscreen sclang -l sc/sclang_conf.yaml spikes/sc_6ch.scd

If scsynth cannot open the device, start it through PipeWire's JACK layer: `pw-jack sclang ...`, or set `"device": null` and pick the interface as
the PipeWire default. Fill `config/speaker-hemisphere.json` with the real driver order and angles.
```

- [ ] **Step 3: Write the README**

`README.md`:
```markdown
# microcosmos

A performance environment for human micromotion: one performer standing still, body-worn and room sensors, a set list of scenes rendered on
stereo or a six-driver hemispherical speaker.

Design: `docs/superpowers/specs/2026-09-15-microcosmos-design.md`. Plan: `docs/superpowers/plans/2026-09-15-microcosmos-core.md`.

## Setup

    sudo apt install supercollider sc3-plugins      # sound engine
    python3 -m venv --system-site-packages .venv
    .venv/bin/pip install -e . "https://github.com/DominiqueMakowski/OpenMuse/zipball/main"

The SiFi bridge binary lives in `tools/sifibridge` (download from https://github.com/SiFiLabs/sifi-bridge-pub/releases).

## Run

Terminal 1, sound engine: `sc/run.sh`
Terminal 2, hub with live sensors: `.venv/bin/python -m microcosmos_hub run`
Control page: http://localhost:8765/

Without hardware: `.venv/bin/python -m microcosmos_hub synth recordings/synthetic --duration 120` then
`.venv/bin/python -m microcosmos_hub run --replay recordings/synthetic --no-record`.

Calibrate from the control page (30 s rest, 5 s clench per arm, three trigger clenches) or start with `--calibrate`. The newest file in
`calibration/` is loaded automatically.

## Structure

- `hub/` Python sensor hub: sensors, features, calibration, set list, control page, session logs.
- `sc/` SuperCollider: `microcosmos.scd` boot, `lib/` classes, `scenes/` one file per scene.
- `config/` hub config, SC config, speaker geometry. `setlists/` set lists. `recordings/` session logs (ignored by git).
- `spikes/` hardware checks to run with the devices on.

## Tests

    .venv/bin/python -m pytest -q      # hub
    sc/test/run.sh                     # SuperCollider, language side
    sc/test/smoke.sh                   # full run with a real audio server

## Feature bus

The hub sends `/features/names` and `/features/values` at 50 Hz to port 57120, events as their own addresses, and `/scene/*` commands.
Addresses are listed in the spec, section 5. SuperCollider answers with `/sc/heartbeat` and `/state/*` on 57130.

## Adding a scene

Create `sc/scenes/<name>.scd` returning `Scene(\name, { |scene| ... })`, add it to a set list in `setlists/`, and restart nothing: the loader
reads the file each time the scene is loaded.

## Not yet done

Camera pose landmarks, the projected visuals, the Mind Monitor OSC fallback, and the hardware spikes in `spikes/README.md`.
```

- [ ] **Step 4: Run everything that can run**

Run: `.venv/bin/python -m pytest -q && sc/test/run.sh; echo "sc rc=$?"`
Expected: hub tests pass; SC harness passes or reports skip (2).

- [ ] **Step 5: Commit**

```bash
git add sc/test/smoke.sh sc/test/smoke.scd spikes README.md
git commit -m "docs: README, spike scripts and server smoke test"
```
