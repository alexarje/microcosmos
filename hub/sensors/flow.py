from __future__ import annotations
import asyncio, logging, threading, time
import numpy as np
from ..types import Sample
from .base import Sensor

log = logging.getLogger(__name__)

# SweetZpot FLOW (BreathZpot) breathing belt over Bluetooth LE. Service and characteristic from
# the RITMO Web Bluetooth bridge of 2019 (github.com/SweetzpotAS/WebBluetoothToOSCBridge): each
# notification carries little-endian 16-bit values, of which that bridge used the first seven.
SERVICE = "0000ffb0-0000-1000-8000-00805f9b34fb"
CHAR = "0000ffb3-0000-1000-8000-00805f9b34fb"
VALUES_PER_PACKET = 7

def parse(data: bytes) -> np.ndarray:
    """One notification to an (n, 1) float32 array of strain values."""
    n = min(VALUES_PER_PACKET, len(data) // 2)
    return np.frombuffer(bytes(data[: 2 * n]), dtype="<i2").astype(np.float32).reshape(-1, 1)

async def find(address: str | None, timeout: float = 10.0):
    """The belt's BLEDevice: by address if given, else the first device offering the FLOW service or a Zpot name."""
    from bleak import BleakScanner
    if address:
        return await BleakScanner.find_device_by_address(address, timeout=timeout)
    return await BleakScanner.find_device_by_filter(
        lambda d, ad: SERVICE in [u.lower() for u in ad.service_uuids] or "zpot" in (d.name or "").lower(), timeout=timeout)

class FlowBleSensor(Sensor):
    """Streams 'belt' samples. rate is the nominal sample rate; spikes/flow_probe.py measures the real one."""
    def __init__(self, name: str, address: str | None = None, rate: float = 10.0):
        super().__init__(name)
        self.address, self.rate = address, rate
        self._thread = None

    def start(self, on_sample):
        super().start(on_sample)
        self._thread = threading.Thread(target=lambda: asyncio.run(self._run()), daemon=True)
        self._thread.start()

    def stop(self):
        super().stop()
        if self._thread:
            self._thread.join(timeout=2.0)

    async def _run(self):
        from bleak import BleakClient
        while self.running:
            try:
                dev = await find(self.address)
                if dev is None:
                    log.warning("%s: no FLOW belt found, scanning again", self.name)
                    continue
                async with BleakClient(dev) as client:
                    log.info("%s: connected to %s (%s)", self.name, dev.name, dev.address)
                    await client.start_notify(CHAR, lambda _c, data: self._emit(Sample(self.name, "belt", time.monotonic(), parse(data), self.rate)))
                    while self.running and client.is_connected:
                        await asyncio.sleep(0.2)
                log.warning("%s: disconnected", self.name)
            except Exception as e:  # noqa: BLE001
                log.warning("%s: %s", self.name, e)
                await asyncio.sleep(2.0)
