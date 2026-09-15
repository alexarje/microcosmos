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
    bus.close()
    srv.shutdown()
    srv.server_close()
    addrs = [g[0] for g in got]
    assert addrs == ["/features/names", "/features/values", "/arm/L/emg/onset", "/scene/load"]
    assert got[0][1] == ("/a", "/b")
    assert got[1][1][0] == 1.5 and abs(got[1][1][2] - 0.9) < 1e-6
    assert got[2][1] == (1.5, 3, 0.5)
    assert got[3][1] == ("sandbox",)
