"""Start and stop the armband bridges from the control page.

Each side runs `bin/bands.sh left|right` in its own process group, so stopping a side stops its
bridge and nothing else. The Bluetooth addresses come from config/bands.local, which the script
reads; the hub never sees them.
"""
from __future__ import annotations
import logging, os, signal, subprocess
from pathlib import Path

log = logging.getLogger(__name__)
SCRIPT = Path(__file__).resolve().parent.parent / "bin" / "bands.sh"
SIDES = ("left", "right")


class Bands:
    def __init__(self, script: Path = SCRIPT, popen=subprocess.Popen):
        self.script, self._popen = Path(script), popen
        self.procs: dict[str, subprocess.Popen] = {}

    def running(self, side: str) -> bool:
        p = self.procs.get(side)
        return p is not None and p.poll() is None

    def start(self, side: str) -> None:
        if side not in SIDES:
            raise ValueError(f"unknown side {side!r}")
        if self.running(side):
            return
        log.info("connecting the %s band", side)
        self.procs[side] = self._popen([str(self.script), side], cwd=str(self.script.parent.parent),
                                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL, start_new_session=True)

    def stop(self, side: str) -> None:
        p = self.procs.pop(side, None)
        if p is None or p.poll() is not None:
            return
        log.info("disconnecting the %s band", side)
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass

    def stop_all(self) -> None:
        for side in SIDES:
            self.stop(side)

    def state(self) -> dict:
        return {side: self.running(side) for side in SIDES}
