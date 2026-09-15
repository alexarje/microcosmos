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
