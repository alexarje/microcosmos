import numpy as np
from microcosmos_hub.log import SessionWriter
from microcosmos_hub.ghost import GhostSource

def test_ghost_remaps_and_correlates(tmp_path):
    w = SessionWriter(tmp_path / "g")
    names = ["/body/qom/mid", "/arm/L/emg/env/0", "/hub/scene/progress"]
    for i in range(500):
        t = i * 0.02
        w.write_frame(t, names, [0.5 + 0.4 * np.sin(2 * np.pi * 0.5 * t), 0.3, t / 10])
    w.close()
    g = GhostSource(tmp_path / "g", window_s=2)
    out = {}
    for i in range(500):
        t = i * 0.02
        live = {"/body/qom/mid": 0.5 + 0.4 * np.sin(2 * np.pi * 0.5 * t)}
        out = g.update(t, live)
    assert "/ghost/body/qom/mid" in out and "/ghost/arm/L/emg/env/0" in out
    assert "/ghost/hub/scene/progress" not in out
    assert out["/ghost/coherence"] > 0.95
    out2 = g.update(20.0, {"/body/qom/mid": 0.5})   # wraps around a 10 s log
    assert "/ghost/body/qom/mid" in out2
