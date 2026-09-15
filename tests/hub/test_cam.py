import numpy as np
from microcosmos_hub.features.cam import CamFeatures

def test_frame_difference_qom_and_centroid():
    c = CamFeatures(width=80, height=60)
    cal_max = None
    yy, xx = np.mgrid[0:60, 0:80]
    t = 0.0
    for i in range(60):
        t += 0.1
        cx = 20 if i % 2 == 0 else 60
        img = (np.exp(-((xx - cx) ** 2 + (yy - 30) ** 2) / 30.0) * 255).astype(np.float32).ravel()[None, :]
        c.push(img, t)
        f = c.frame(t)
    assert f["/cam/qom/fast"] > 0.02
    assert 0.3 < f["/cam/motion/x"] < 0.7 and 0.4 < f["/cam/motion/y"] < 0.6
    for i in range(60):
        t += 0.1
        c.push(img, t)
        f = c.frame(t)
    assert f["/cam/qom/fast"] < 0.001
