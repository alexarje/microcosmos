"""List LSL streams and measure their real sample rates. Usage: lsl_probe.py [duration] [--match TEXT]"""
import sys, time
import pylsl

dur = float(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else 20.0
match = sys.argv[sys.argv.index("--match") + 1] if "--match" in sys.argv else ""
infos = [i for i in pylsl.resolve_streams(wait_time=3.0) if match in i.name() or match in i.source_id()]
if not infos:
    print("no LSL streams found"); sys.exit(1)
inlets = []
for i in infos:
    print(f"{i.name():40s} type={i.type():8s} ch={i.channel_count():3d} nominal={i.nominal_srate():7.1f} Hz  src={i.source_id()}")
    inlets.append((i.name(), pylsl.StreamInlet(i, max_chunklen=128)))
counts = {n: 0 for n, _ in inlets}; chunks = {n: [] for n, _ in inlets}
t0 = time.time()
while time.time() - t0 < dur:
    for n, inl in inlets:
        chunk, ts = inl.pull_chunk(timeout=0.0)
        if ts:
            counts[n] += len(ts); chunks[n].append(time.time())
    time.sleep(0.002)
el = time.time() - t0
for n, _ in inlets:
    iv = [b - a for a, b in zip(chunks[n], chunks[n][1:])]
    print(f"{n:40s} measured {counts[n]/el:7.1f} Hz over {el:.1f} s, {len(chunks[n])} chunks, mean interval {sum(iv)/max(len(iv),1)*1000:.1f} ms")
