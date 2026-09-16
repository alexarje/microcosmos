(
var failed = false, root = "MICROCOSMOS_ROOT".getenv;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
var fb, rad, hub, loader, me, layer;
SynthDef(\mc_test, { |out, freq = 100, amps| Out.ar(out, SinOsc.ar(freq, 0, In.kr(amps, 2).sum * 0.1)) }).add;
fb = FeatureBus(Server.default);
rad = Radiator.load(Server.default, "stereo", root +/+ "config/speaker-hemisphere.json", 0.7);
hub = NetAddr("127.0.0.1", 57131);
loader = SceneLoader(root +/+ "sc/scenes", rad, hub);
me = NetAddr("127.0.0.1", NetAddr.langPort);
layer = Layer(\l, \mc_test);
layer.map(\freq, "/a", 100, 200);
layer.mapArray(\amps, ["/a", "/b"]);
assert.(layer.mappings.size == 1 and: { layer.arrayMappings.size == 1 }, "layer records mappings before play");
me.sendMsg('/scene/load', "_test");
SystemClock.sched(0.3, {
	assert.(loader.current.isNil and: { loader.pending == "_test" }, "load deferred until features arrive");
	me.sendMsg('/features/names', "/a", "/b");
	me.sendMsg('/features/values', 0.0, 0.2, 0.4);
	nil
});
SystemClock.sched(0.8, {
	assert.(loader.current.notNil and: { loader.current.name == \_test }, "scene loaded after names");
	assert.(loader.current.state[\built] == 1, "build function ran");
	assert.(loader.currentFile == "_test", "loader remembers the file it loaded");
	assert.(loader.current.state[\late].index == fb.zero.index, "a feature the hub lacks is the zero bus");
	me.sendMsg('/x/ping', 1.0, 7);
	me.sendMsg('/scene/progress', 0.25);
	nil
});
SystemClock.sched(1.2, {
	assert.(loader.current.state[\ping] == [1.0, 7], "scene event handler called");
	assert.(loader.current.state[\p] == 0.25, "progress delivered");
	// The feature the scene asked for turns up late, as it does when a sensor
	// comes up after the scene was loaded.
	me.sendMsg('/features/names', "/a", "/b", "/x/late");
	me.sendMsg('/features/values', 1.0, 0.2, 0.4, 0.6);
	nil
});
SystemClock.sched(2.0, {
	assert.(loader.current.notNil and: { loader.current.state[\built] == 2 }, "scene re-entered when a feature arrived");
	assert.(loader.current.state[\late].index != fb.zero.index, "the rebuilt scene binds to the real bus");
	me.sendMsg('/scene/exit', 0.1);
	nil
});
SystemClock.sched(2.6, {
	assert.(loader.current.isNil, "scene exited");
	if (failed) { 1.exit } { 0.exit };
	nil
});
)
