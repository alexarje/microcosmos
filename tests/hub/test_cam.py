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

def test_presence_empty_appears_still_and_leaves():
    rng = np.random.default_rng(0)
    c = CamFeatures(width=80, height=60)
    empty = rng.uniform(40, 200, (60, 80)).astype(np.float32)
    person = empty.copy(); person[10:60, 30:50] = 20.0      # a dark figure, 21% of the view
    t, fps = 0.0, 15.0
    def run(img, seconds):
        nonlocal t
        out = []
        for _ in range(int(seconds * fps)):
            t += 1 / fps
            c.push((img + rng.normal(0, 3, img.shape)).ravel()[None, :], t)
            out.append(c.frame(t)["/cam/presence"])
        return out
    assert max(run(empty, 3)) == 0.0                     # reference taken, nobody there
    assert run(person, 1)[-1] == 1.0                     # appears
    assert min(run(person, 10)) == 1.0                   # stands still: stays present
    gone = run(empty, 4)
    assert gone[int(1.0 * fps)] == 1.0                   # held for a moment after leaving
    assert gone[-1] == 0.0                               # then gone
    # a short blend with the background does not count as leaving
    run(person, 1); blink = run(empty, 1.0); assert min(blink) == 1.0
    # a new reference with the person in view makes the view count as empty
    c.presence.reset(); run(person, 1)
    assert run(person, 3)[-1] == 0.0
