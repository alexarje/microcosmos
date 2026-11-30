// Full smoke test: boots a real server through Boot.start (same path microcosmos.scd uses), feeds it
// synthetic features from the hub (started by sc/test/smoke.sh, replaying recordings/synthetic) over the
// loopback OSC connection, and loads every scene from the default set list briefly.
// Run via sc/test/smoke.sh, which starts the hub, writes the sclang conf and invokes this file.
(
var root = "MICROCOSMOS_ROOT".getenv;
var cfg = File.readAllString(root +/+ "config/sc.json").parseJSON;
var hub = NetAddr("127.0.0.1", cfg["hubPort"].asString.asInteger);
var failed = false;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
var scenes = ["sandbox", "tension-spectrum", "struck-body", "pendulum", "automaton", "ecosystem", "ghost", "slow-tide", "rising"];

Boot.start(cfg, root, hub, { |s, radiator, loader, fellBack|
	var me = NetAddr("127.0.0.1", NetAddr.langPort);
	var fb = FeatureBus.instance;
	assert.(s.serverRunning, "server booted");
	Routine {
		var t0 = Main.elapsedTime;
		while { fb.ready.not and: { (Main.elapsedTime - t0) < 20 } } { 0.2.wait };
		assert.(fb.ready, "features arrived from the hub");
		scenes.do { |name|
			me.sendMsg('/scene/load', name);
			3.wait;
			s.queryAllNodes;
			0.5.wait;
			assert.(s.numSynths > 2, name ++ " has synths playing (" ++ s.numSynths ++ ")");
			me.sendMsg('/scene/exit', 0.5);
			1.wait;
		};
		assert.(s.serverRunning, "server still running at the end");
		if (failed) { 1.exit } { 0.exit };
	}.play(SystemClock);
});
)
