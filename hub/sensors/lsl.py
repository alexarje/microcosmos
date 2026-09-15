from __future__ import annotations
import logging, threading, time
import numpy as np
from ..types import Sample
from .base import Sensor

log = logging.getLogger(__name__)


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
        self._thread = None

    def start(self, on_sample):
        super().start(on_sample)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        super().stop()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _discover(self, pylsl):
        inlets = []
        try:
            infos = pylsl.resolve_streams(wait_time=1.0)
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
                inlet = pylsl.StreamInlet(info, max_chunklen=64)
                perm = None
                if expected:
                    labels = _channel_labels(inlet.info())
                    if labels and all(l in labels for l in expected):
                        perm = [labels.index(l) for l in expected]
                inlets.append((stream, inlet, float(info.nominal_srate()), perm))
            except Exception as e:
                log.warning("%s: lsl inlet setup failed: %s", self.name, e)
        return inlets

    def _run(self):
        import pylsl
        inlets: list[tuple] = []
        while self.running:
            if not inlets:
                inlets = self._discover(pylsl)
                if not inlets:
                    continue
            got_any = False
            still = []
            for stream, inlet, rate, perm in inlets:
                try:
                    chunk, ts = inlet.pull_chunk(timeout=0.0)
                except Exception as e:
                    log.warning("%s: lsl pull_chunk failed for %s: %s", self.name, stream, e)
                    continue  # drop this inlet; re-discover once none remain
                still.append((stream, inlet, rate, perm))
                if ts:
                    got_any = True
                    arr = np.asarray(chunk, dtype=np.float32)
                    if perm is not None:
                        arr = arr[:, perm]
                    self._emit(Sample(self.name, stream, time.monotonic(), arr, rate))
            inlets = still
            if not got_any:
                time.sleep(0.005)
