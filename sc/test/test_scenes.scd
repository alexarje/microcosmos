(
var failed = false, root = "MICROCOSMOS_ROOT".getenv;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
var fb = FeatureBus(Server.default);
var rad = Radiator.load(Server.default, "hemisphere", root +/+ "config/speaker-hemisphere.json", 0.7);
var me = NetAddr("127.0.0.1", NetAddr.langPort);
var names = ["/body/qom/fast", "/body/qom/mid", "/body/qom/slow", "/body/still", "/body/still_time", "/arms/asym", "/arms/coherence",
	"/head/imu/yaw", "/head/eeg/band/alpha/L", "/head/eeg/band/alpha/R", "/head/fnirs/hbo", "/head/ppg/hr", "/head/ppg/phase", "/mic/breath/phase", "/mic/level/fast", "/ghost/coherence",
	"/body/arms/height", "/cam/presence", "/hub/alive/cam", "/hub/scene/presence_gate", "/arm/L/emg/total/slow", "/arm/R/emg/total/slow"]
	++ (0..7).collect { |i| "/arm/L/emg/env/" ++ i } ++ (0..7).collect { |i| "/arm/R/emg/env/" ++ i }
	++ ["/arm/L/emg/total/fast", "/arm/R/emg/total/fast", "/arm/L/emg/total/mid", "/arm/R/emg/total/mid", "/arm/L/emg/centroid", "/arm/R/emg/centroid",
		"/arm/L/imu/qom/fast", "/arm/R/imu/qom/fast", "/arm/L/imu/qom/mid", "/arm/R/imu/qom/mid", "/arm/L/imu/tilt/pitch", "/arm/R/imu/tilt/pitch", "/arm/L/imu/tilt/roll", "/arm/R/imu/tilt/roll"]
	++ (0..7).collect { |i| "/ghost/arm/L/emg/env/" ++ i };
var scenes = ["sandbox", "tension-spectrum", "struck-body", "struck-pulse", "pendulum", "automaton", "ecosystem", "ghost", "slow-tide", "rising"];
LayerDefs.define;
me.sendMsg('/features/names', *names);
me.sendMsg('/features/values', 0.0, *(0.3 ! names.size));
SystemClock.sched(0.3, {
	scenes.do { |name|
		var scene = (root +/+ "sc/scenes" +/+ (name ++ ".scd")).load;
		assert.(scene.isKindOf(Scene), name ++ " returns a Scene");
		scene.enter(rad, nil, 0.01);
		assert.(scene.layers.size > 0 or: { scene.state.size > 0 }, name ++ " builds layers or state");
		scene.update(0.5);
		scene.exit(0.1);
	};
	nil
});
SystemClock.sched(1.0, { if (failed) { 1.exit } { 0.exit }; nil });
)
