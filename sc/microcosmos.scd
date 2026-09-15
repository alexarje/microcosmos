// Microcosmos sound engine boot. Start with sc/run.sh (sets MICROCOSMOS_ROOT and the class path).
(
var root = "MICROCOSMOS_ROOT".getenv ?? { thisProcess.nowExecutingPath.dirname.dirname };
var cfg = File.readAllString(root +/+ "config/sc.json").parseJSON;
var hub = NetAddr("127.0.0.1", cfg["hubPort"].asString.asInteger);

Boot.start(cfg, root, hub, { |s, radiator, loader, fellBack|
	"microcosmos ready: % outputs, % radiator%".format(radiator.numOutputs, radiator.class.name, if (fellBack) { " (fallback)" } { "" }).postln;
});
)
