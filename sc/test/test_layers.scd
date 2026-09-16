(
var failed = false;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
var bank, body, str, dirLayer, mapLayer, dirRecord;
LayerDefs.define;
assert.(SynthDescLib.global[\mc_partials].notNil, "mc_partials defined");
assert.(SynthDescLib.global[\mc_modal].controlNames.includes(\t_strike), "mc_modal has a strike trigger");
assert.(SynthDescLib.global[\mc_string].controlNames.includes(\t_pluck), "mc_string has a pluck trigger");
assert.(SynthDescLib.global[\mc_agent].controlNames.includes(\gate), "mc_agent gated");
[\mc_impulse, \mc_drone, \mc_noiseband, \mc_sine].do { |d| assert.(SynthDescLib.global[d].notNil, d.asString ++ " defined") };
bank = PartialBank(\b, 110, (0..7).collect { |i| "/arm/L/emg/env/" ++ i }, 0.2);
assert.(bank.arrayMappings[0].features.size == 16, "partial bank wraps eight features to sixteen");
assert.(bank.defName == \mc_partials, "partial bank uses mc_partials");
body = ModalBody(\m, 220, 0.3);
assert.(body.respondsTo(\strike), "modal body strikes");
str = WaveguideString(\s, 220, 0.3);
assert.(str.respondsTo(\pluck), "string plucks");
dirLayer = Sine(\dirtest, 440, 0.1);
dirLayer.dir(az: 0.8, spread: 0.3);
assert.(dirLayer.az == 0.8, "dir keyword call sets az");
assert.(dirLayer.spread == 0.3, "dir keyword call sets spread");
assert.(dirLayer.el == 0, "dir leaves el at its default when unspecified");

// Event-key collision audit: every key stored in a Layer mapping/arrayMapping/dir record must
// read back the value that was stored, not nil or the result of a same-named real method
// (Event.new.respondsTo(key) confirmed none of these collide; this exercises the real records).
mapLayer = Sine(\maptest, 440, 0.1);
mapLayer.map(\gain, "/body/qom/mid", 0, 1, 2, true, 0.5);
mapLayer.mapArray(\amps, ["/arm/L/emg/env/0"], -1, 1, -3, false, 0.2);
assert.(mapLayer.mappings[0][\param] == \gain, "mapping record param key reads back");
assert.(mapLayer.mappings[0][\feature] == "/body/qom/mid", "mapping record feature key reads back");
assert.(mapLayer.mappings[0][\lo] == 0, "mapping record lo key reads back");
assert.(mapLayer.mappings[0][\hi] == 1, "mapping record hi key reads back");
assert.(mapLayer.mappings[0][\curve] == 2, "mapping record curve key reads back");
assert.(mapLayer.mappings[0][\inverted] == true, "mapping record inverted key reads back true (not a Dictionary:invert swap)");
assert.(mapLayer.mappings[0][\lag] == 0.5, "mapping record lag key reads back");
assert.(mapLayer.arrayMappings[0][\features] == ["/arm/L/emg/env/0"], "arrayMapping record features key reads back");
assert.(mapLayer.arrayMappings[0][\inverted] == false, "arrayMapping record inverted key reads back false");
dirRecord = (az: 0.25, el: 0.5, spread: 0.75, amp: 1.0);
assert.(dirRecord[\az] == 0.25 and: { dirRecord[\el] == 0.5 } and: { dirRecord[\spread] == 0.75 } and: { dirRecord[\amp] == 1.0 },
	"dir-bus record shape (az/el/spread/amp) reads back every key");
if (failed) { 1.exit } { 0.exit };
)
