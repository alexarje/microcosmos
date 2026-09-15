import time
import numpy as np
import pylsl
from microcosmos_hub.sensors.muse import MuseLslSensor

def test_muse_sensor_maps_streams():
    outs = [pylsl.StreamOutlet(pylsl.StreamInfo("Muse-EEG (T)", "EEG", 4, 256, pylsl.cf_float32, "t_eeg")),
            pylsl.StreamOutlet(pylsl.StreamInfo("Muse-ACCGYRO (T)", "ACCGYRO", 6, 52, pylsl.cf_float32, "t_acc")),
            pylsl.StreamOutlet(pylsl.StreamInfo("Muse-OPTICS (T)", "PPG", 16, 64, pylsl.cf_float32, "t_opt"))]
    got = []
    s = MuseLslSensor("head", match="(T)")
    s.start(got.append)
    t0 = time.monotonic()
    while len({g.stream for g in got}) < 3 and time.monotonic() - t0 < 6:
        for o, n in zip(outs, (4, 6, 16)):
            o.push_chunk(np.random.rand(8, n).astype(np.float32).tolist())
        time.sleep(0.05)
    s.stop()
    assert {g.stream for g in got} == {"eeg", "accgyro", "optics"}
