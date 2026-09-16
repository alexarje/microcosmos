(
var failed = false;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
var bank, body, str;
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
if (failed) { 1.exit } { 0.exit };
)
