(
var fb, me, failed = false, got;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
fb = FeatureBus(Server.default);
me = NetAddr("127.0.0.1", NetAddr.langPort);
fb.onEvent('/x/onset', { |args| got = args });
me.sendMsg('/features/names', "/a", "/b/c");
me.sendMsg('/features/values', 1.5, 0.1, 0.9);
me.sendMsg('/x/onset', 1.5, 3, 0.5);
SystemClock.sched(0.5, {
	assert.(fb.ready, "ready after names");
	assert.(fb.names == ['/a', '/b/c'], "names stored");
	assert.((fb.value("/b/c") - 0.9).abs < 1e-6, "value lookup");
	assert.(fb.bus("/b/c").index == (fb.block.index + 1), "bus index follows name order");
	assert.(fb.bus("/nope").index == fb.zero.index, "unknown feature gives the zero bus");
	assert.(got == [1.5, 3, 0.5], "event dispatched with args");
	assert.(fb.lastT == 1.5, "last timestamp kept");
	if (failed) { 1.exit } { 0.exit };
	nil
});
)
