from pathlib import Path
from microcosmos_hub.setlist import SetList, SceneRunner, ClenchTrigger, SceneSpec

ROOT = Path(__file__).resolve().parents[2]

def test_load_default_setlist():
    sl = SetList.load(ROOT / "setlists" / "default.yaml")
    assert sl.scenes and sl.scenes[0].name == "sandbox"
    assert all(s.duration > 0 for s in sl.scenes)

def test_runner_advances_on_timer_and_manual():
    sl = SetList("t", [SceneSpec("a", 2.0, crossfade=1.0), SceneSpec("b", 2.0), SceneSpec("c", 2.0)])
    sent = []
    clock = [0.0]
    r = SceneRunner(sl, lambda *a: sent.append(a), now=lambda: clock[0])
    r.start()
    assert sent[-1] == ("load", "a")
    clock[0] = 1.0; r.tick()
    assert sent[-1][0] == "progress" and abs(sent[-1][1] - 0.5) < 1e-9
    clock[0] = 2.1; r.tick()
    assert ("exit", 1.0) in sent and sent[-1] == ("load", "b") and r.index == 1
    r.next()
    assert r.current.name == "c"
    r.prev()
    assert r.current.name == "b"
    r.toggle_pause(); clock[0] = 10.0; r.tick()
    assert r.paused and r.index == 1
    r.toggle_pause(); clock[0] = 20.0; r.tick(); clock[0] = 30.0; r.tick()
    assert r.finished and r.index == 2
    st = r.state()
    assert st["scenes"] == ["a", "b", "c"] and st["name"] == "c"

def test_clench_trigger_fires_only_after_hold_and_release():
    tr = ClenchTrigger(threshold=0.5, hold_s=1.0, lockout_s=5.0, refractory_s=2.0)
    hi = {"/arm/L/emg/total/fast": 0.8, "/arm/R/emg/total/fast": 0.8}
    lo = {"/arm/L/emg/total/fast": 0.1, "/arm/R/emg/total/fast": 0.1}
    # short clench: no fire
    assert not any(tr.update(t, hi, 10) for t in (0.0, 0.2, 0.4))
    assert not tr.update(0.6, lo, 10)
    # long clench during lockout: no fire
    for t in (1.0, 1.5, 2.2):
        tr.update(t, hi, 3)
    assert not tr.update(2.4, lo, 3)
    # long clench after lockout: fires on release, once
    for t in (5.0, 5.5, 6.2):
        assert not tr.update(t, hi, 10)
    assert tr.held_s >= 1.0
    assert tr.update(6.4, lo, 10)
    assert not tr.update(6.5, lo, 10)
    # refractory
    for t in (7.0, 7.5, 8.2):
        tr.update(t, hi, 12)
    assert not tr.update(8.3, lo, 12)

def test_clench_trigger_needs_both_arms():
    """Spec section 11: a single-arm clench is a false positive."""
    tr = ClenchTrigger(threshold=0.5, hold_s=1.0, lockout_s=5.0, refractory_s=2.0)
    one = {"/arm/L/emg/total/fast": 1.0, "/arm/R/emg/total/fast": 0.1}
    both = {"/arm/L/emg/total/fast": 0.8, "/arm/R/emg/total/fast": 0.8}
    lo = {"/arm/L/emg/total/fast": 0.1, "/arm/R/emg/total/fast": 0.1}
    for t in (0.0, 1.0, 2.0, 3.0, 4.0):          # one arm, held well past hold_s
        assert not tr.update(t, one, 10.0)
    assert tr.held_s == 0.0
    assert not tr.update(5.0, lo, 10.0)          # and released: still no fire
    for t in (6.0, 7.0, 8.0):                    # both arms
        assert not tr.update(t, both, 20.0)
    assert tr.held_s >= 1.0
    assert tr.update(9.0, lo, 20.0)

def test_presence_gate_option_defaults_off(tmp_path):
    p = tmp_path / "s.yaml"
    p.write_text("scenes:\n  - {name: rising, duration: 10}\n  - {name: rising, duration: 10, presence_gate: true}\n")
    sl = SetList.load(p)
    assert [s.presence_gate for s in sl.scenes] == [False, True]

def test_lifetimes_arms_setlist():
    from pathlib import Path
    sl = SetList.load(Path(__file__).resolve().parents[2] / "setlists" / "lifetimes-arms.yaml")
    names = [s.name for s in sl.scenes]
    assert names[0] == "rising"
    # the other scenes stay available after Rising
    assert {"slow-tide", "tension-spectrum", "struck-pulse"} <= set(names)
    assert sl.scenes[0].requires == ("arm_L", "arm_R") and sl.scenes[0].presence_gate
    assert 420 <= sl.scenes[0].duration <= 600   # the performance itself
