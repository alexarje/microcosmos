import numpy as np
from microcosmos_hub.log import SessionWriter, SessionReader
from microcosmos_hub.types import Sample, Event
from microcosmos_hub.synth import make_session

def test_writer_reader_roundtrip(tmp_path):
    w = SessionWriter(tmp_path / "s")
    w.write_meta({"note": "test"})
    w.write_sample(Sample("arm_L", "emg", 0.01, np.ones((20, 8)), 2000.0))
    w.write_sample(Sample("arm_L", "emg", 0.02, np.zeros((20, 8)), 2000.0))
    w.write_frame(0.02, ["/a", "/b"], [0.1, 0.2])
    w.write_event(Event("/x", 0.02, [1, "y"]))
    w.close()
    r = SessionReader(tmp_path / "s")
    st = r.streams()
    rate, arr = st[("arm_L", "emg")]
    assert rate == 2000.0 and arr.shape == (40, 9)
    assert arr[0, 0] < arr[-1, 0]
    names, frames = r.frames()
    assert names == ["/a", "/b"] and frames.shape == (1, 3)
    ev = r.events()
    assert ev[0].address == "/x" and ev[0].args == [1, "y"]
    samples = list(r.iter_samples(chunk_s=0.01))
    assert samples and all(s.sensor == "arm_L" for s in samples)

def test_synthetic_session_streams(tmp_path):
    d = make_session(tmp_path / "syn", duration=3.0)
    r = SessionReader(d)
    st = r.streams()
    for key in [("arm_L", "emg"), ("arm_R", "imu"), ("head", "eeg"), ("head", "optics"), ("mic", "audio"), ("cam", "frame")]:
        assert key in st
    rate, emg = st[("arm_L", "emg")]
    assert rate == 2000.0 and abs(len(emg) - 6000) < 10
