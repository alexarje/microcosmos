import asyncio, json, socket, threading, time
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

def test_static_page_served_without_access_log(capfd):
    import urllib.request
    srv = ControlServer(http_port=0, ws_port=0, static_dir=STATIC, on_command=lambda c: None)
    srv.start()
    urllib.request.urlopen(f"http://127.0.0.1:{srv.http_port}/").read()
    time.sleep(0.05)  # give the handler thread a moment to (not) log
    srv.stop()
    out, err = capfd.readouterr()
    assert "GET /" not in out and "GET /" not in err

def test_stop_is_idempotent_and_releases_resources():
    srv = ControlServer(http_port=0, ws_port=0, static_dir=STATIC, on_command=lambda c: None)
    srv.start()
    http_port = srv.http_port

    srv.stop()
    srv.stop()  # must not raise, e.g. RuntimeError: Event loop is closed

    assert srv.loop is not None and srv.loop.is_closed()

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        try:
            s.connect(("127.0.0.1", http_port))
        except (ConnectionRefusedError, OSError):
            pass
        else:
            raise AssertionError("expected the HTTP port to refuse connections after stop()")

    alive = [t for t in threading.enumerate() if t in srv._threads and t.is_alive()]
    assert alive == []

def test_static_page_binds_pedal_keys():
    """Spec section 8: a pedal or clicker delivering next/previous/pause."""
    body = (STATIC / "index.html").read_text()
    assert "keydown" in body
    for key in ("ArrowRight", "PageDown", "ArrowLeft", "PageUp"):
        assert key in body
    assert "activeElement" in body  # not while typing in a field
