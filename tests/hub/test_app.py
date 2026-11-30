import asyncio, json, sys, threading, time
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
    # Poll with a bounded deadline instead of a fixed sleep: the very first
    # /features/names message is sent before the replay thread has pushed its
    # first sample (extractors don't exist yet), so it legitimately lacks the
    # arm/emg names and scene-load events take a moment to arrive. Wait until
    # everything the assertions below check for has actually shown up, or
    # give up after a generous deadline so a real failure still fails.
    deadline = time.monotonic() + 8.0
    while time.monotonic() < deadline:
        addrs = [g[0] for g in got]
        names_msgs = [g[1] for g in got if g[0] == "/features/names"]
        ready = (
            addrs.count("/features/values") > 50
            and ("/scene/load", ("sandbox",)) in got
            and ("/scene/load", ("tension-spectrum",)) in got
            and any(any(n.startswith("/arm/L/emg/env/") for n in names) and "/hub/alive/replay" in names
                    for names in names_msgs)
        )
        if ready:
            break
        time.sleep(0.1)
    app.stop(); th.join(timeout=5)
    srv.shutdown()
    srv.server_close()
    addrs = [g[0] for g in got]
    assert "/features/names" in addrs and addrs.count("/features/values") > 50
    assert ("/scene/load", ("sandbox",)) in got and ("/scene/load", ("tension-spectrum",)) in got
    names_msgs = [g[1] for g in got if g[0] == "/features/names"]
    assert any(any(n.startswith("/arm/L/emg/env/") for n in names) and "/hub/alive/replay" in names
               for names in names_msgs)
    rec = list((tmp_path / "rec").iterdir())
    assert rec and (rec[0] / "frames.f32").stat().st_size > 0 and (rec[0] / "streams").exists()


def _app(tmp_path, **kw):
    sl = tmp_path / "sl.yaml"
    sl.write_text("name: t\nscenes:\n  - {name: sandbox, duration: 60.0}\n")
    cfg = Config(osc=OscConfig(sc_port=57199, hub_port=0), control=ControlConfig(http_port=0, ws_port=0),
                 recordings_dir=str(tmp_path / "rec"), calibration_dir=str(tmp_path / "cal"),
                 setlist=str(sl), root=tmp_path)
    return App(cfg, record=False, **kw)

def test_calibration_observes_raw_units_and_restores_the_scale(tmp_path):
    app = _app(tmp_path)
    try:
        assert app.pipeline.cal.raw is False
        app.start_calibration()
        assert app.pipeline.cal.raw is True         # extractors report raw units
        for i in range(200):                        # one very short synthetic routine
            app.routine.observe(0.01 * i, {"/arm/L/emg/total/fast": 0.3, "/arm/R/emg/total/fast": 0.3})
        app._finish_calibration()
        assert app.pipeline.cal.raw is False        # and normalise again afterwards
        assert app.routine is None and app.cal_file.exists()
    finally:
        app.bus.close()


class _FakeWs:
    async def send(self, data):
        pass

def test_state_snapshots_sc_state(tmp_path):
    app = _app(tmp_path)
    try:
        app.sc_state["/state/a"] = [1.0]
        st = app.state({}, [])
        app.sc_state["/state/b"] = [2.0]          # the OSC-in thread, later
        assert "/state/b" not in st["sc"]["state"]
    finally:
        app.bus.close()

def test_broadcast_survives_concurrent_sc_state_writes(tmp_path):
    """The OSC-in thread inserts and removes /state/* keys while the control
    server JSON-encodes the same dict. json's C encoder happens to walk a
    plain dict without yielding the GIL, so the pure-Python encoder is forced
    here: it is what actually interleaves, and any encoder may."""
    app = _app(tmp_path)
    loop = asyncio.new_event_loop()
    lt = threading.Thread(target=loop.run_forever, daemon=True); lt.start()
    app.control.loop = loop
    app.control.clients = {_FakeWs()}
    stop = threading.Event()

    def churn():
        i = 0
        while not stop.is_set():                  # size changes both ways
            app.sc_state["/state/scene/k%d" % (i % 400)] = [float(i), float(i)]
            app.sc_state.pop("/state/scene/k%d" % ((i + 200) % 400), None)
            i += 1

    switch, c_encoder = sys.getswitchinterval(), json.encoder.c_make_encoder
    sys.setswitchinterval(1e-6)
    json.encoder.c_make_encoder = None
    th = threading.Thread(target=churn, daemon=True); th.start()
    try:
        for _ in range(200):
            app.control.broadcast(app.state({"/a": 0.5}, []))
    finally:
        stop.set(); th.join(timeout=2.0)
        sys.setswitchinterval(switch)
        json.encoder.c_make_encoder = c_encoder
        loop.call_soon_threadsafe(loop.stop); lt.join(timeout=2.0); loop.close()
        app.bus.close()

def test_sc_restart_reloads_the_current_scene(tmp_path):
    app = _app(tmp_path)
    sent = []
    app.bus.send_scene = lambda cmd, *a: sent.append((cmd, a))
    try:
        app.runner.start()
        sent.clear()
        t = 100.0
        app.sc_last = -1e9
        assert app._check_sc_alive(t) is False and sent == []      # never seen
        app.sc_last = t
        assert app._check_sc_alive(t) is True                      # first heartbeat
        assert sent == [("load", ("sandbox",))]
        sent.clear()
        assert app._check_sc_alive(t + 1.0) is False and sent == []  # still alive
        app.sc_last = t - 10.0
        assert app._check_sc_alive(t + 1.0) is False and sent == []  # gone quiet
        app.sc_last = t + 2.0
        assert app._check_sc_alive(t + 2.0) is True                 # restarted
        assert sent == [("load", ("sandbox",))]
    finally:
        app.bus.close()


def test_arm_endpoints_are_set_saved_and_kept_by_a_calibration(tmp_path):
    from microcosmos_hub.calibration import Calibration
    app = _app(tmp_path)
    try:
        app.set_arm_endpoint("down")                 # no band yet: nothing set, nothing saved
        assert "/body/arms/height" not in app.cal.rest and app.cal_file is None
        app.pipeline.arm_height.raw = 0.12
        app.set_arm_endpoint("down")
        app.pipeline.arm_height.raw = 0.48
        app.set_arm_endpoint("up")
        assert app.pipeline.arm_height.endpoints() == (0.12, 0.48)
        saved = Calibration.load(app.cal_file)
        assert saved.rest["/body/arms/height"] == 0.12 and saved.max["/body/arms/height"] == 0.48
        app.start_calibration()
        for i in range(200):
            app.routine.observe(0.01 * i, {"/body/arms/height": 0.3, "/arm/L/emg/total/fast": 0.3})
        app._finish_calibration()
        assert app.pipeline.arm_height.endpoints() == (0.12, 0.48)
    finally:
        app.bus.close()


def _gate_app(tmp_path):
    app = _app(tmp_path)
    (tmp_path / "sl.yaml").write_text("name: t\nscenes:\n  - {name: rising, duration: 60, presence_gate: true}\n"
                                     "  - {name: rising, duration: 60, presence_gate: true}\n  - {name: sandbox, duration: 60}\n")
    from microcosmos_hub.setlist import SetList
    app.runner.setlist = SetList.load(tmp_path / "sl.yaml")
    app.runner.start()
    return app

def test_presence_gate_follows_the_camera_only_when_switched_on(tmp_path):
    app = _gate_app(tmp_path)
    try:
        t = time.monotonic()
        app.cam_last_frame = t
        assert app.presence_gate(t)["active"]
        app.command({"cmd": "presence_gate"}); app._apply_commands()       # the page's toggle (key g)
        g = app.presence_gate(t)
        assert not g["on"] and not g["active"] and g["warning"] is None    # off: sound through, whatever presence says
        app.command({"cmd": "presence_gate", "on": True}); app._apply_commands()
        assert app.presence_gate(t)["active"]
        app.runner.goto(2)                                                # a scene without the option
        assert not app.presence_gate(t)["active"]
    finally:
        app.bus.close()

def test_presence_gate_opens_when_the_camera_stalls(tmp_path):
    from microcosmos_hub.app import CAM_STALL_S
    app = _gate_app(tmp_path)
    try:
        t = time.monotonic()
        app.cam_last_frame = t - CAM_STALL_S - 0.5
        g = app.presence_gate(t)
        assert not g["active"] and "camera" in g["warning"]
        assert app.state({}, [])["presence"]["warning"]                   # shown on the control page
        app.cam_last_frame = t
        assert app.presence_gate(t)["active"] and app.presence_gate(t)["warning"] is None
    finally:
        app.bus.close()

def test_presence_gate_switch_survives_a_scene_change(tmp_path):
    app = _gate_app(tmp_path)
    try:
        t = time.monotonic(); app.cam_last_frame = t
        app.command({"cmd": "presence_gate", "on": False}); app._apply_commands()
        app.runner.next()
        assert app.runner.index == 1 and not app.presence_gate(t)["on"] and not app.presence_gate(t)["active"]
    finally:
        app.bus.close()


def test_volume_command_clamps_and_is_reported(tmp_path):
    from microcosmos_hub.app import App
    app = App.__new__(App)
    import threading
    app._lock = threading.Lock(); app._pending = []
    sent = []
    class Bus:
        def send_scene(self, cmd, *args): sent.append((cmd, args))
    app.bus = Bus(); app.volume = 0.7; app._volume_sent = 0.0
    app._sent_master = 0.7
    app.command({"cmd": "volume", "value": 1.4}); app._apply_commands()
    assert app.volume == 1.4 and app._sent_master is None   # the main loop sends volume times gate next
    app.command({"cmd": "volume", "value": 9}); app._apply_commands()
    assert app.volume == 4.0


def test_presence_gate_fades_the_master_level():
    from microcosmos_hub.app import App
    app = App.__new__(App)
    sent = []
    class Bus:
        def send_scene(self, cmd, *args): sent.append(args[0])
    app.bus = Bus(); app.volume = 1.0; app.gate_level = 0.0; app._gate_t = None
    app._sent_master = None; app._volume_sent = -1e9
    on = {"active": True}
    t = 0.0
    for _ in range(31):                      # 3 s in steps of 0.1 s with the performer present
        app.step_gate(t, on, {"/cam/presence": 1.0}); t += 0.1
    assert app.gate_level == 1.0 and sent[-1] == 1.0
    for _ in range(26):                      # 2.5 s after leaving: halfway out
        app.step_gate(t, on, {"/cam/presence": 0.0}); t += 0.1
    assert 0.4 < app.gate_level < 0.6
    app.step_gate(t, {"active": False}, {"/cam/presence": 0.0})   # gate switched off: back towards open
    assert app.gate_level > 0.5
