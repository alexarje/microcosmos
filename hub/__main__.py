from __future__ import annotations
import argparse, logging, signal
from pathlib import Path

def main(argv=None):
    ap = argparse.ArgumentParser(prog="microcosmos_hub")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the hub")
    r.add_argument("--config", default="config/config.yaml")
    r.add_argument("--replay", default=None, help="session directory to replay instead of live sensors")
    r.add_argument("--speed", type=float, default=1.0)
    r.add_argument("--setlist", default=None)
    r.add_argument("--no-record", action="store_true")
    r.add_argument("--calibrate", action="store_true", help="start the calibration routine immediately")
    r.add_argument("--calibration", default=None, help="calibration YAML to load")
    r.add_argument("--once", action="store_true", help="exit when the set list finishes")
    s = sub.add_parser("synth", help="write a synthetic session")
    s.add_argument("dir"); s.add_argument("--duration", type=float, default=60.0)
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if a.cmd == "synth":
        from .synth import make_session
        print(make_session(Path(a.dir), duration=a.duration))
        return 0
    from .config import load
    from .app import App
    app = App(load(a.config), replay=a.replay, replay_speed=a.speed, setlist=a.setlist, record=not a.no_record,
              calibrate=a.calibrate, calibration_file=a.calibration, once=a.once)
    signal.signal(signal.SIGINT, lambda *_: app.stop())
    signal.signal(signal.SIGTERM, lambda *_: app.stop())
    app.run()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
