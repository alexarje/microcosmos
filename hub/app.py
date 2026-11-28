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
# Every phase but "rest" is a source of maxima. "sway" is there for the QoM
# and camera features: without a phase where the body deliberately moves,
# their scale is learned from standing still and from arm clenches, and a
# real sway then pins them at full.
PHASES = [("rest", 30.0), ("sway", 10.0), ("clench_L", 5.0), ("clench_R", 5.0), ("trigger", 10.0)]
# SuperCollider is considered dead this long after its last heartbeat.
SC_TIMEOUT = 3.0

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
            elif kind == "flow_ble":
                from .sensors.flow import FlowBleSensor
                out.append(FlowBleSensor(name, address=spec.get("address"), rate=float(spec.get("rate", 10.0))))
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
        self.sc_alive = False
        self.sc_state: dict = {}
        self._pending: list[dict] = []
        self._lock = threading.Lock()
        self._running = False
        self._recent_events: list = []
        self._osc_in = None
        self._err_log_t: dict = {}

    def _log_rate_limited(self, key, msg, *args) -> None:
        """Log at most once every 10 s per key, so a persistently failing
        sensor/tick doesn't spam the log (or hide behind a single silent
        failure)."""
        now = time.monotonic()
        if now - self._err_log_t.get(key, -1e9) > 10.0:
            log.warning(msg, *args, exc_info=True)
            self._err_log_t[key] = now

    # ---- wiring -------------------------------------------------------------
    def _on_sample(self, s):
        try:
            self.pipeline.push(s)
        except Exception:
            self._log_rate_limited(("push", s.sensor), "pipeline.push failed for %s/%s", s.sensor, s.stream)
        w = self.writer
        if w:
            try:
                w.write_sample(s)
            except Exception:
                self._log_rate_limited(("write", s.sensor), "writer.write_sample failed for %s/%s", s.sensor, s.stream)

    def _send_scene(self, cmd, *args):
        spec = self.runner.current if cmd == "load" else None
        if cmd == "load":
            # Build the ghost before the load command goes out, so its
            # /ghost/* names are part of the very next /features/names
            # message rather than appearing a scene-load later.
            self.ghost = None
            if spec and spec.ghost:
                p = self.root / spec.ghost
                if (p / "frames.f32").exists():
                    self.ghost = GhostSource(p, feature_rate=self.cfg.feature_rate)
                else:
                    log.warning("ghost session %s not found", p)
        self.bus.send_scene(cmd, *args)
        if cmd == "load":
            log.info("scene load: %s", spec.name if spec else None)
            alive = {s.name for s in self.sensors if s.alive}
            missing = [n for n in (spec.requires if spec else ()) if n not in alive]
            if missing:
                log.warning("scene %s requires %s, which %s not alive", spec.name, ", ".join(missing),
                            "is" if len(missing) == 1 else "are")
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

    def _calibration_status(self) -> dict:
        prog = self.routine.progress(time.monotonic()) if self.routine else None
        return {"phase": prog[0] if prog else None, "remaining": round(prog[1], 1) if prog else None,
                "next": prog[2] if prog else None, "file": str(self.cal_file) if self.cal_file else None}

    def start_calibration(self):
        self.routine = CalibrationRoutine(PHASES)
        self.routine.start(time.monotonic())
        # Observe raw units while the routine runs. Any calibration already
        # loaded would otherwise normalise the frames the routine learns from,
        # and the new file would describe normalised values, not the body.
        self.pipeline.cal.raw = True
        log.info("calibration started: %s", PHASES)

    def _finish_calibration(self):
        """Save the finished routine's result and put it in force."""
        self.cal = self.routine.result()
        cal_dir = self.root / self.cfg.calibration_dir
        self.cal_file = cal_dir / (datetime.now().strftime("%Y%m%d-%H%M%S") + ".yaml")
        self.cal.save(self.cal_file)
        self.pipeline.cal.raw = False
        self.pipeline.cal.rest, self.pipeline.cal.max = self.cal.rest, self.cal.max
        self.trigger.threshold = self.cal.trigger_threshold
        self.routine = None
        log.info("calibration saved to %s", self.cal_file)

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
                # A copy: the OSC-in thread inserts into sc_state while the
                # control server JSON-encodes this, and encoding iterates.
                "sc": {"alive": time.monotonic() - self.sc_last < SC_TIMEOUT, "state": dict(self.sc_state)},
                "calibration": self._calibration_status(),
                "recording": str(self.writer.dir) if self.writer else None}

    def _check_sc_alive(self, t: float) -> bool:
        """Track SuperCollider's heartbeat. A restarted engine comes up with no
        scene loaded and would stay silent for the rest of the set, so on a
        dead->alive transition the current scene is loaded again (a load, not
        an exit-then-load: there is nothing to fade out). Returns whether a
        reload was sent."""
        alive = t - self.sc_last < SC_TIMEOUT
        sent = False
        if alive and not self.sc_alive:
            spec = self.runner.current
            if spec is not None:
                self.bus.send_scene("load", spec.name)
                log.info("SuperCollider heartbeat back: reloading scene %s", spec.name)
                sent = True
        self.sc_alive = alive
        return sent

    def _broadcast(self, frame: dict, events: list) -> None:
        try:
            self.control.broadcast(self.state(frame, events))
        except Exception:
            self._log_rate_limited("broadcast", "control.broadcast failed")

    def run(self):
        self._running = True
        self._start_osc_in()
        self.control.start()
        log.info("control page: http://localhost:%d/", self.control.http_port)
        http, ws = self.cfg.control.http_port, self.cfg.control.ws_port
        if 0 not in (http, ws) and ws != http + 1:
            log.warning("control ws_port %d is not http_port %d + 1; the page derives the websocket "
                        "port from its own port and will not connect", ws, http)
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
                events: list[Event] = []
                try:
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
                            self._finish_calibration()
                    spec = self.runner.current
                    if spec and spec.trigger_allowed and self.routine is None and self.trigger.update(t, frame, self.runner.elapsed):
                        log.info("clench trigger: next scene")
                        self.runner.next()
                    self.runner.tick()
                    self._check_sc_alive(t)
                except Exception:
                    self._log_rate_limited("tick", "tick failed")
                self._recent_events += events
                if self.once and self.runner.finished:
                    # Broadcast the final state to the control page before
                    # exiting, instead of dropping it on the floor.
                    self._broadcast(frame, self._recent_events)
                    self._recent_events = []
                    break
                if t - last_ui >= 0.1:
                    self._broadcast(frame, self._recent_events); self._recent_events = []; last_ui = t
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
            self._osc_in.server_close()
        self.bus.close()

    def stop(self):
        self._running = False
