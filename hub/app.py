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
from .bands import Bands
from .log import SessionWriter
from .setlist import SetList, SceneRunner, ClenchTrigger
from .ghost import GhostSource
from .types import Event
from .features.fusion import ArmHeight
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
# With no camera frame for this long, the presence gate opens: a failed camera must not silence the piece.
CAM_STALL_S = 3.0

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
        # The control page's presence gate switch. App state, so it survives a scene change.
        self.presence_gate_on = True
        # The overall level, from the control page; starts at config/sc.json's masterLevel and is resent
        # every two seconds, so a restarted sound engine picks it up.
        try:
            import json as _json
            self.volume = float(_json.loads((Path(__file__).resolve().parent.parent / "config" / "sc.json").read_text()).get("masterLevel", 0.7))
        except Exception:  # noqa: BLE001
            self.volume = 0.7
        self._volume_sent = -1e9
        # The presence gate works on the master level, so it applies to every scene whose set list entry asks
        # for it: 3 s to fade in when the performer enters the frame, 5 s to fade out when he leaves.
        self.gate_level = 1.0
        self._gate_t = None
        self._sent_master = None
        # The armband bridges, started and stopped from the control page.
        self.bands = Bands()
        self.cam_last_frame = -1e9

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
        if s.stream == "frame":
            self.cam_last_frame = time.monotonic()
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
        old = self.cal
        self.cal = self.routine.result()
        for k in CalibrationRoutine.SKIP:   # endpoints the routine does not learn
            if k in old.rest: self.cal.rest[k] = old.rest[k]
            if k in old.max: self.cal.max[k] = old.max[k]
        cal_dir = self.root / self.cfg.calibration_dir
        self.cal_file = cal_dir / (datetime.now().strftime("%Y%m%d-%H%M%S") + ".yaml")
        self.cal.save(self.cal_file)
        self.pipeline.cal.raw = False
        self.pipeline.cal.rest, self.pipeline.cal.max = self.cal.rest, self.cal.max
        self.trigger.threshold = self.cal.trigger_threshold
        self.routine = None
        log.info("calibration saved to %s", self.cal_file)

    def set_arm_endpoint(self, which: str) -> None:
        """Take the present mean forearm elevation as the arms-down or arms-up end of
        /body/arms/height, and save it with the rest of the calibration in a new file."""
        raw = self.pipeline.arm_height.raw
        if raw is None:
            log.warning("arms %s: no armband elevation yet", which)
            return
        (self.cal.rest if which == "down" else self.cal.max)[ArmHeight.ADDRESS] = raw
        self.pipeline.cal.rest, self.pipeline.cal.max = self.cal.rest, self.cal.max
        cal_dir = self.root / self.cfg.calibration_dir
        self.cal_file = cal_dir / (datetime.now().strftime("%Y%m%d-%H%M%S") + ".yaml")
        self.cal.save(self.cal_file)
        log.info("arms %s set to elevation %.3f, saved to %s", which, raw, self.cal_file)

    def presence_gate(self, t: float) -> dict:
        """Whether the current scene's level follows /cam/presence: only when its set list entry
        asks for it, the control page's switch is on and camera frames are arriving."""
        spec = self.runner.current
        wanted = bool(spec and spec.presence_gate)
        cam_ok = t - self.cam_last_frame < CAM_STALL_S
        warning = None
        if wanted and self.presence_gate_on and not cam_ok:
            warning = "no camera frames: presence gate open"
        return {"scene": wanted, "on": self.presence_gate_on, "camera": cam_ok,
                "active": wanted and self.presence_gate_on and cam_ok, "warning": warning}

    def step_gate(self, t: float, gate: dict, frame: dict) -> None:
        """Move the gate level towards the camera's presence (or towards open) and send the master
        level, volume times gate, when it changes, and at least every two seconds."""
        dt = 0.0 if self._gate_t is None else max(0.0, t - self._gate_t)
        self._gate_t = t
        target = (1.0 if frame.get("/cam/presence", 0.0) > 0.5 else 0.0) if gate["active"] else 1.0
        if target > self.gate_level:
            self.gate_level = min(target, self.gate_level + dt / 3.0)
        elif target < self.gate_level:
            self.gate_level = max(target, self.gate_level - dt / 5.0)
        master = round(self.volume * self.gate_level, 4)
        if master != self._sent_master or t - self._volume_sent > 2.0:
            self.bus.send_scene("volume", master)
            self._sent_master, self._volume_sent = master, t

    def reset_cam_reference(self) -> None:
        """Take a new reference frame of the empty view for /cam/presence."""
        with self.pipeline.lock:
            for (sensor, stream), ex in self.pipeline.extractors.items():
                if stream == "frame" and ex is not None:
                    ex.presence.reset()
        log.info("camera: new reference of the empty view")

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
            elif k == "arms_down": self.set_arm_endpoint("down")
            elif k == "arms_up": self.set_arm_endpoint("up")
            elif k == "arms_flip":
                ah = self.pipeline.arm_height
                ah.flip = bool(c["on"]) if "on" in c else not ah.flip
                log.info("arm height flipped %s", "on" if ah.flip else "off")
            elif k == "cam_reference": self.reset_cam_reference()
            elif k == "presence_gate":
                self.presence_gate_on = bool(c["on"]) if "on" in c else not self.presence_gate_on
                log.info("presence gate switched %s", "on" if self.presence_gate_on else "off")
            elif k == "record": (self.start_recording if c.get("on") else self.stop_recording)()
            elif k == "volume":
                self.volume = max(0.0, min(4.0, float(c.get("value", self.volume))))
                self._sent_master = None          # the next loop sends volume times gate at once
                log.info("volume %.2f", self.volume)
            elif k == "bands":
                sides = ("left", "right") if c.get("side", "both") == "both" else (c.get("side"),)
                for side in sides:
                    (self.bands.start if c.get("on", True) else self.bands.stop)(side)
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
                "presence": self.presence_gate(time.monotonic()),
                "bands": self.bands.state(),
                "volume": self.volume,
                "gate_level": round(self.gate_level, 3),
                "arms_flip": bool(getattr(self.pipeline.arm_height, "flip", False)),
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
                    gate = self.presence_gate(t)
                    if gate["warning"] and t - self._err_log_t.get("cam_stall", -1e9) > 10.0:
                        log.warning(gate["warning"]); self._err_log_t["cam_stall"] = t
                    # Scenes no longer gate themselves (Rising did); the hub gates the master level instead.
                    extra["/hub/scene/presence_gate"] = 0.0
                    self.step_gate(t, gate, frame)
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
        self.bands.stop_all()           # only bridges started from the control page

    def stop(self):
        self._running = False
