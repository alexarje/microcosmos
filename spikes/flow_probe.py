"""Find a SweetZpot FLOW belt, stream it, and check that it sees breathing.

Usage: flow_probe.py [--address MAC] [--seconds 40]

Breathe slowly and deeply for the whole run. Prints the packet size and the real sample rate
(put that in config.yaml as `rate`), a trace of the strain once a second, and PASS if the strongest
rhythm lies at a breathing rate (6 to 30 breaths per minute) and holds at least half the power.
"""
import asyncio, sys, time
from pathlib import Path
import numpy as np
from scipy.signal import welch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from microcosmos_hub.sensors.flow import CHAR, SERVICE, find, parse

arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


async def main():
    from bleak import BleakClient, BleakScanner
    address, seconds = arg("--address", None), float(arg("--seconds", 40))
    print("Scanning 10 s for Bluetooth LE devices ...")
    for d, ad in (await BleakScanner.discover(timeout=10.0, return_adv=True)).values():
        flag = "  <- FLOW service" if SERVICE in [u.lower() for u in ad.service_uuids] else ""
        if d.name or flag:
            print(f"  {d.address}  {d.name or '':24s} {ad.rssi:4d} dBm{flag}")
    dev = await find(address)
    if dev is None:
        print("No FLOW belt found. Is it switched on, and not connected to a phone?"); sys.exit(1)
    print(f"Connecting to {dev.name} ({dev.address}) ...")
    t, x, sizes = [], [], []

    def on(_c, data):
        sizes.append(len(data))
        v = parse(data)[:, 0]
        t.extend([time.monotonic()] * len(v)); x.extend(v)

    async with BleakClient(dev) as client:
        await client.start_notify(CHAR, on)
        t0 = time.monotonic()
        while time.monotonic() - t0 < seconds:
            await asyncio.sleep(1.0)
            recent = np.array(x[-10:]) if x else np.zeros(1)
            print(f"  {time.monotonic() - t0:5.1f} s  {len(sizes):4d} packets  strain {recent.mean():9.1f}")
        await client.stop_notify(CHAR)

    if len(x) < 20:
        print("Too few samples."); sys.exit(1)
    dur = t[-1] - t[0]
    fs = (len(x) - 1) / dur
    print(f"\nPacket sizes: {sorted(set(sizes))} bytes; {len(sizes) / dur:.2f} packets/s, {fs:.2f} samples/s")
    print(f"Strain: min {min(x):.0f}, max {max(x):.0f}")
    xs = np.asarray(x) - np.mean(x)
    f, p = welch(xs, fs=fs, nperseg=min(len(xs), int(fs * 30)))
    band = (f >= 0.1) & (f <= 0.5)
    lo = f > 0.05
    peak = f[lo][np.argmax(p[lo])]
    share = p[band].sum() / p[lo].sum()
    ok = 0.1 <= peak <= 0.5 and share >= 0.5
    print(f"Strongest rhythm {peak:.3f} Hz ({peak * 60:.1f} per minute), {share:.0%} of the power at breathing rates")
    print("PASS" if ok else "FAIL")
    print(f"\nFor config/config.yaml:\n  belt: {{type: flow_ble, address: {dev.address}, rate: {fs:.1f}}}")


asyncio.run(main())
