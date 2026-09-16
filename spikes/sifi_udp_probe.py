"""Count sifibridge UDP JSON packets per type. Usage: sifi_udp_probe.py PORT [duration]"""
import json, socket, sys, time
port = int(sys.argv[1]); dur = float(sys.argv[2]) if len(sys.argv) > 2 else 20.0
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); sock.bind(("127.0.0.1", port)); sock.settimeout(0.5)
counts, samples = {}, {}
t0 = time.time()
while time.time() - t0 < dur:
    try:
        data, _ = sock.recvfrom(65536)
    except socket.timeout:
        continue
    for line in data.decode(errors="ignore").splitlines():
        try:
            pkt = json.loads(line)
        except ValueError:
            continue
        pt = pkt.get("packet_type", "?"); counts[pt] = counts.get(pt, 0) + 1
        d = pkt.get("data") or {}
        if d:
            samples[pt] = samples.get(pt, 0) + len(next(iter(d.values())))
el = time.time() - t0
for pt in counts:
    print(f"{pt:14s} {counts[pt]:6d} packets, {samples.get(pt,0)/el:8.1f} samples/s")
if not counts:
    print("no packets received")
