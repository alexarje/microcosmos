(
var fb, me, failed = false, got, arrived, bBefore;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
fb = FeatureBus(Server.default);
me = NetAddr("127.0.0.1", NetAddr.langPort);
fb.onEvent('/x/onset', { |args| got = args });
fb.addDependant({ |obj, what, list| if (what == \names) { arrived = list } });
me.sendMsg('/features/names', "/a", "/b/c");
me.sendMsg('/features/values', 1.5, 0.1, 0.9);
me.sendMsg('/x/onset', 1.5, 3, 0.5);
SystemClock.sched(0.5, {
	assert.(fb.ready, "ready after names");
	assert.(fb.names == ['/a', '/b/c'], "names stored");
	assert.((fb.value("/b/c") - 0.9).abs < 1e-6, "value lookup");
	assert.(fb.bus("/b/c").index == (fb.block.index + 1), "bus index follows name order");
	assert.(fb.bus("/nope").index == fb.zero.index, "unknown feature gives the zero bus");
	assert.(fb.missing.includes('/nope'), "unknown feature recorded as missing");
	assert.(got == [1.5, 3, 0.5], "event dispatched with args");
	assert.(fb.lastT == 1.5, "last timestamp kept");
	bBefore = fb.bus("/b/c").index;
	arrived = nil;
	// A later name set with an alphabetically earlier name inserted: every
	// existing feature must keep its bus, or running mc_map synths would
	// silently start reading a different feature.
	me.sendMsg('/features/names', "/a", "/aa", "/b/c", "/nope");
	me.sendMsg('/features/values', 2.5, 0.1, 0.2, 0.9, 0.3);
	nil
});
SystemClock.sched(1.0, {
	assert.(fb.bus("/b/c").index == bBefore, "bus index stable when an earlier name is inserted");
	assert.(fb.bus("/aa").index == (fb.block.index + 2), "a new name takes the next free index");
	assert.((fb.value("/b/c") - 0.9).abs < 1e-6, "value lookup follows the new order");
	assert.((fb.value("/nope") - 0.3).abs < 1e-6, "value lookup for the newly arrived name");
	assert.(arrived == ['/nope'], "changed delivered the arrived names");
	assert.(fb.missing.includes('/nope').not, "arrived name cleared from missing");
	if (failed) { 1.exit } { 0.exit };
	nil
});
)
