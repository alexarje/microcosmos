// Lists audio devices, boots with config/sc.json, and plays a tone on each output in turn.
(
var root = "MICROCOSMOS_ROOT".getenv ?? { thisProcess.nowExecutingPath.dirname.dirname };
var cfg = File.readAllString(root +/+ "config/sc.json").parseJSON;
var n = cfg["numOutputs"].asString.asInteger;
"devices:".postln; ServerOptions.devices.do(_.postln);
Server.default.options.numOutputBusChannels = n;
if (cfg["device"].notNil and: { cfg["device"].asString != "null" }) { Server.default.options.device = cfg["device"].asString };
Server.default.waitForBoot {
	Routine {
		n.do { |i|
			("output " ++ i).postln;
			{ Out.ar(i, SinOsc.ar(220 * (i + 1)) * EnvGen.kr(Env.perc(0.01, 0.8), doneAction: 2) * 0.3) }.play;
			1.wait;
		};
		"done".postln;
		0.exit;
	}.play;
};
)
