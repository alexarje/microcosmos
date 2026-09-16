from __future__ import annotations
import logging, threading, time
import numpy as np
from ..types import Sample
from .base import Sensor

log = logging.getLogger(__name__)

# An inlet that delivers nothing for this long is assumed dead (the bridge was
# restarted, the band dropped its link) and is thrown away so discovery can
# find whatever replaced it. With recover=False the inlet would otherwise sit
# there silently for the rest of the session.
QUIET_S = 3.0
# Never re-resolve more often than this while inlets are still being pulled.
REDISCOVER_S = 2.0


def _channel_labels(info) -> list[str]:
    """Channel labels from an LSL StreamInfo's <desc><channels><channel><label>.

    `info` must be the *full* info (e.g. from `StreamInlet.info()`); the bare
    info returned by `resolve_streams` carries an empty <desc>.
    """
    labels = []
    ch = info.desc().child("channels").child("channel")
    while not ch.empty():
        labels.append(ch.child_value("label"))
        ch = ch.next_sibling()
    return labels


class LslSensor(Sensor):
    """Shared discovery-and-pull thread for LSL-sourced sensors.

    `classify(info) -> (stream_name, expected_labels) | None` decides, for
    each stream found by discovery, whether to keep it. `expected_labels` is
    either the channel labels features expect, in order (used to build a
    column permutation so emitted data follows that order regardless of the
    inlet's physical channel order), or None when channel order doesn't need
    reordering.
    """

    def __init__(self, name: str, classify):
        super().__init__(name)
        self.classify = classify
        self.inlet_streams: list[str] = []   # stream names currently held
        self._thread = None

    def start(self, on_sample):
        super().start(on_sample)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        super().stop()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _discover(self, pylsl, held=(), wait_time: float = 1.0) -> list[dict]:
        inlets: list[dict] = []
        try:
            infos = pylsl.resolve_streams(wait_time=wait_time)
        except Exception as e:
            log.warning("%s: lsl resolve_streams failed: %s", self.name, e)
            time.sleep(0.1)  # avoid a tight busy-loop if resolution keeps failing
            return inlets
        for info in infos:
            try:
                result = self.classify(info)
            except Exception as e:
                log.warning("%s: lsl classify failed: %s", self.name, e)
                continue
            if result is None:
                continue
            stream, expected = result
            try:
                uid = info.uid()
                if uid in held:       # already pulling this exact outlet
                    continue
                # recover=False: a vanished outlet must surface as an error
                # (and then as a re-discovery) rather than block forever.
                inlet = pylsl.StreamInlet(info, max_chunklen=64, recover=False)
                perm = None
                if expected:
                    labels = _channel_labels(inlet.info())
                    if labels and all(l in labels for l in expected):
                        perm = [labels.index(l) for l in expected]
                inlets.append({"stream": stream, "inlet": inlet, "rate": float(info.nominal_srate()),
                               "perm": perm, "uid": uid, "last": time.monotonic()})
            except Exception as e:
                log.warning("%s: lsl inlet setup failed: %s", self.name, e)
        return inlets

    def _drop(self, d: dict) -> None:
        try:
            d["inlet"].close_stream()
        except Exception:  # noqa: BLE001
            pass

    def _run(self):
        import pylsl
        inlets: list[dict] = []
        quiet_logged: set = set()
        want_discover, next_discover = True, 0.0
        while self.running:
            now = time.monotonic()
            if want_discover and (not inlets or now >= next_discover):
                # A short wait while inlets are live: discovery blocks this
                # thread, and the streams that still work must keep flowing.
                found = self._discover(pylsl, {d["uid"] for d in inlets},
                                       wait_time=1.0 if not inlets else 0.1)
                inlets += found
                self.inlet_streams = [d["stream"] for d in inlets]
                next_discover = time.monotonic() + REDISCOVER_S
                if found:
                    want_discover = False
                if not inlets:
                    continue
            got_any = False
            still = []
            for d in inlets:
                try:
                    chunk, ts = d["inlet"].pull_chunk(timeout=0.0)
                except Exception as e:
                    log.warning("%s: lsl pull_chunk failed for %s: %s", self.name, d["stream"], e)
                    self._drop(d)
                    want_discover = True
                    continue  # drop this inlet and look for a replacement
                now = time.monotonic()
                if ts:
                    d["last"] = now
                    got_any = True
                    arr = np.asarray(chunk, dtype=np.float32)
                    if d["perm"] is not None:
                        arr = arr[:, d["perm"]]
                    self._emit(Sample(self.name, d["stream"], now, arr, d["rate"]))
                elif now - d["last"] > QUIET_S:
                    if d["uid"] not in quiet_logged:
                        quiet_logged.add(d["uid"])
                        log.warning("%s: lsl stream %s silent for %.1f s; dropping it and re-discovering",
                                    self.name, d["stream"], now - d["last"])
                    self._drop(d)
                    want_discover = True
                    continue
                still.append(d)
            if len(still) != len(inlets):
                inlets = still
                self.inlet_streams = [d["stream"] for d in inlets]
            if not got_any:
                time.sleep(0.005)
