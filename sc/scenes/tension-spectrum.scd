// Tension Spectrum: sixteen partials per arm over two fundamentals tuned to beat; amplitudes from the EMG envelopes;
// the whole spectrum only appears with stillness and grows with time spent still (inverse microinteraction).
Scene(\tension_spectrum, { |scene|
	#[\L, \R].do { |side, i|
		var feats = (0..7).collect { |c| "/arm/" ++ side ++ "/emg/env/" ++ c };
		var bank = PartialBank(("bank" ++ side).asSymbol, [55, 55.4][i], feats ++ feats, 0.25);
		bank.map(\amp, "/body/qom/mid", 0, 1, 2, invert: true, lag: 0.5);
		bank.map(\gain, "/body/still_time", 0.05, 0.35, -2, lag: 2);
		bank.map(\detune, "/arm/" ++ side ++ "/imu/qom/mid", 0, 1, 0, false, 0.3);
		// Pitch from arm height (Alexander, 30 November 2026), as in Slow Tide: arms down at the old fundamentals,
		// arms up an octave and a half higher, gliding over a second; the two banks keep their beating ratio.
		bank.map(\freq, "/body/arms/height", [55, 55.4][i], [165, 166.2][i], 0, false, 1);
		bank.map(\az, "/head/imu/yaw", [-0.7, -0.3][i], [0.3, 0.7][i]);
		// Spatial rule: tension opens the radiation from focused to omnidirectional.
		bank.map(\spread, "/arm/" ++ side ++ "/emg/total/mid", 0.2, 1, 0, false, 0.5);
		bank.dir(el: 0.2, spread: 0.2);
		scene.add(bank);
	};
})
