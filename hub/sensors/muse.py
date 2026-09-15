from __future__ import annotations
from .lsl import LslSensor

KINDS = {"Muse-EEG": "eeg", "Muse-ACCGYRO": "accgyro", "Muse-OPTICS": "optics"}

def _muse_classify(match: str):
    def classify(info):
        nm = info.name()
        if match not in nm:
            return None
        for prefix, stream in KINDS.items():
            if nm.startswith(prefix):
                return (stream, None)
        return None
    return classify

class MuseLslSensor(LslSensor):
    def __init__(self, name: str = "head", match: str = "Muse"):
        super().__init__(name, _muse_classify(match))
        self.match = match
