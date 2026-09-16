(
var failed = false, root = "MICROCOSMOS_ROOT".getenv;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
var drivers = Radiator.readGeometry(root +/+ "config/speaker-hemisphere.json");
var g;
assert.(drivers.size == 6, "six drivers read");
assert.(drivers[5].el == 90, "top driver elevation read as number");
assert.(drivers[0][\az] == 0.0, "geometry record az key reads back the stored value");
assert.(drivers[0][\trim] == 0.0, "geometry record trim key reads back the stored value");
assert.(Radiator.readGeometry("/nonexistent/geometry.json").size == 6, "missing geometry falls back to six drivers");
g = Hemisphere.gains(0, 0, 0, drivers);
assert.(g.maxIndex == 0, "front source drives the front driver most");
assert.((g.squared.sum - 1).abs < 1e-3, "gains are power normalised");
g = Hemisphere.gains(0.5, 0, 0, drivers);
assert.(g[0] < 0.01, "back source is silent in the front driver");
g = Hemisphere.gains(0, 0, 1, drivers);
assert.((g.maxItem - g.minItem).abs < 1e-6, "full spread is omnidirectional");
g = Hemisphere.gains(0, 1, 0, drivers);
assert.(g.maxIndex == 5, "upward source drives the top driver");
assert.(Radiator.load(Server.default, "stereo", root +/+ "config/speaker-hemisphere.json", 0.7).class == Stereo, "stereo mode loads Stereo");
assert.(Radiator.load(Server.default, "hemisphere", root +/+ "config/speaker-hemisphere.json", 0.7).class == Hemisphere, "hemisphere mode loads Hemisphere");
assert.(try { Hemisphere(Server.default, drivers.copyRange(0, 3), 0.7); false } { |e| e.errorString.containsi("six drivers") },
	"Hemisphere refuses a geometry that is not six drivers");
if (failed) { 1.exit } { 0.exit };
)
