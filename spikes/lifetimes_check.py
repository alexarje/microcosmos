"""Check a recorded hub session for the Lifetimes performance: mains hum in the EMG, heart rate from
the Athena optics, and drop-outs in every stream. Each check prints PASS or FAIL.

Usage: lifetimes_check.py SESSION_DIR [--hand-bpm N --from S]

  --hand-bpm N  pulse counted by hand over one minute, compared with the optics over the same minute
  --from S      start of that minute, in seconds from the start of the recording (default 60)
"""
import sys
from pathlib import Path
import numpy as np
from scipy.signal import welch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from microcosmos_hub.log import SessionReader
from microcosmos_hub.features.optics import OpticsFeatures

MAINS_RATIO = 10.0   # 50 Hz peak against the median of the bins 40-45 and 55-60 Hz
HR_TOLERANCE = 10.0  # beats per minute, optics against the hand count
GAP_S = 1.0          # longest allowed hole in a stream


def mains(name, rate, arr):
    """Peak near 50 Hz per channel: ratio to the neighbouring bins and the interpolated frequency."""
    x = arr[:, 1:].astype(float)
    x -= x.mean(axis=0)
    nper = int(rate * 10)  # 10 s windows, 0.1 Hz bins
    if len(x) < nper:
        print(f"  {name}: only {len(x) / rate:.1f} s of EMG, need at least 10 s")
        return False
    f, p = welch(x, fs=rate, nperseg=nper, axis=0)
    band = (f >= 45) & (f <= 55)
    side = ((f >= 40) & (f < 45)) | ((f > 55) & (f <= 60))
    ok = False
    for c in range(x.shape[1]):
        i = np.flatnonzero(band)[np.argmax(p[band, c])]
        a, b, g = np.log(p[i - 1:i + 2, c])
        hz = f[i] + 0.5 * (a - g) / (a - 2 * b + g) * (f[1] - f[0])  # parabolic interpolation
        ratio = p[i, c] / np.median(p[side, c])
        ok |= ratio >= MAINS_RATIO
        print(f"  {name} ch{c}: peak {hz:7.3f} Hz, {ratio:8.1f} times the neighbours")
    return ok


def heart(rate, arr):
    """Beats from the optics through the hub's own feature code; returns beat times and periods."""
    feat = OpticsFeatures(fs=rate)
    t, x = arr[:, 0], arr[:, 1:]
    n = max(1, int(rate * 0.25))
    for i in range(0, len(x), n):
        feat.push(x[i:i + n], float(t[min(i + n, len(t)) - 1]))
    ev = feat.events()
    return np.array([e.t for e in ev]) - t[0], np.array([e.args[0] for e in ev])


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(2)
    session = SessionReader(sys.argv[1])
    streams = session.streams()
    hand = float(sys.argv[sys.argv.index("--hand-bpm") + 1]) if "--hand-bpm" in sys.argv else None
    start = float(sys.argv[sys.argv.index("--from") + 1]) if "--from" in sys.argv else 60.0
    results = {}

    print("1. Mains hum in the armband EMG")
    emg = {k: v for k, v in streams.items() if k[1] == "emg"}
    results["mains"] = any([mains(f"{s}", r, a) for (s, _), (r, a) in sorted(emg.items())]) if emg else False
    if not emg:
        print("  no EMG streams in the session")

    print("3. Heart rate from the Athena optics")
    if ("head", "optics") in streams:
        rate, arr = streams[("head", "optics")]
        bt, per = heart(rate, arr)
        dur = (arr[-1, 0] - arr[0, 0])
        for m in range(int(np.ceil(dur / 60 - 0.01))):
            sel = (bt >= m * 60) & (bt < (m + 1) * 60)
            bpm = 60 / per[sel].mean() if sel.any() else float("nan")
            print(f"  minute {m + 1}: {sel.sum():3d} beats found, {bpm:5.1f} bpm")
        sel = (bt >= start) & (bt < start + 60)
        if hand is None:
            print(f"  no --hand-bpm given; optics give {60 / per[sel].mean() if sel.any() else float('nan'):.1f} bpm from {start:.0f} s to {start + 60:.0f} s")
            results["heart"] = None
        elif sel.any():
            bpm = 60 / per[sel].mean()
            results["heart"] = abs(bpm - hand) <= HR_TOLERANCE
            print(f"  {start:.0f}-{start + 60:.0f} s: optics {bpm:.1f} bpm, hand {hand:.0f} bpm, difference {bpm - hand:+.1f}")
        else:
            print(f"  no beats found between {start:.0f} and {start + 60:.0f} s")
            results["heart"] = False
    else:
        print("  no head_optics stream: is the Athena on, and streaming optics?")
        results["heart"] = False

    print("4. Drop-outs")
    ok = True
    for (s, k), (rate, arr) in sorted(streams.items()):
        if len(arr) < 2:
            print(f"  {s}_{k}: empty"); ok = False; continue
        gaps = np.diff(arr[:, 0])
        dur = arr[-1, 0] - arr[0, 0]
        holes = gaps[gaps > GAP_S]
        ok &= not len(holes)
        print(f"  {s}_{k:8s} {dur:7.1f} s, {len(arr) / max(dur, 1e-9):8.1f} samples/s (nominal {rate:g}), "
              f"longest gap {gaps.max():6.2f} s, {len(holes)} gaps over {GAP_S:g} s")
    results["dropouts"] = ok

    print()
    for k, v in results.items():
        print(f"{k:9s} {'not judged' if v is None else 'PASS' if v else 'FAIL'}")


if __name__ == "__main__":
    main()
