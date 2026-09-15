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
        self.client.close()
