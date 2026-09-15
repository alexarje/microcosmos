from __future__ import annotations
import asyncio, functools, json, logging, threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)

class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args, **kwargs) -> None:
        pass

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
        self._stopped = False

    def start(self) -> None:
        handler = functools.partial(_QuietHandler, directory=str(self.static_dir))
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
        finally:
            # Drain any remaining tasks/transports before closing the loop so
            # closing sockets don't surface as ResourceWarnings after the
            # thread (and loop) are gone.
            try:
                self.loop.run_until_complete(self.loop.shutdown_asyncgens())
            except Exception:  # noqa: BLE001
                pass
            self.loop.close()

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
        try:
            asyncio.run_coroutine_threadsafe(send_all(), self.loop)
        except RuntimeError:
            pass  # loop already stopped/closed

    def stop(self) -> None:
        """Idempotent: safe to call any number of times, including after the
        websocket loop has already closed."""
        if self._stopped:
            return
        self._stopped = True
        if self._http:
            self._http.shutdown()
            self._http.server_close()
            self._http = None
        if self.loop is not None and not self.loop.is_closed() and self._ws_server:
            def _close():
                self._ws_server.close()
            self.loop.call_soon_threadsafe(_close)
        for th in self._threads:
            th.join(timeout=5.0)
        self._ws_server = None
