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
