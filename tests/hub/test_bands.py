import signal
from microcosmos_hub.bands import Bands


class FakeProc:
    def __init__(self, args, **kw):
        self.args, self.kw, self.pid, self.code = args, kw, 4242, None
    def poll(self):
        return self.code


def make():
    made = []
    def popen(args, **kw):
        p = FakeProc(args, **kw); made.append(p); return p
    return Bands(script="/x/bin/bands.sh", popen=popen), made


def test_start_runs_the_script_for_one_side_in_its_own_session():
    b, made = make()
    b.start("left")
    assert made[0].args == ["/x/bin/bands.sh", "left"]
    assert made[0].kw["start_new_session"] is True
    assert b.state() == {"left": True, "right": False}


def test_start_twice_does_not_start_a_second_bridge():
    b, made = make()
    b.start("right"); b.start("right")
    assert len(made) == 1


def test_stop_signals_only_that_sides_process_group(monkeypatch):
    killed = []
    monkeypatch.setattr("os.killpg", lambda pid, sig: killed.append((pid, sig)))
    b, made = make()
    b.start("left"); b.stop("left")
    assert killed == [(4242, signal.SIGTERM)]
    assert b.state()["left"] is False


def test_a_bridge_that_exited_counts_as_off_and_can_be_started_again():
    b, made = make()
    b.start("left"); made[0].code = 1
    assert b.state()["left"] is False
    b.start("left")
    assert len(made) == 2


def test_unknown_side_is_refused():
    b, _ = make()
    try:
        b.start("middle")
    except ValueError:
        return
    raise AssertionError("expected ValueError")
