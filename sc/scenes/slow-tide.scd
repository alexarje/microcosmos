// Slow Tide: a drone whose calm follows alpha power and whose pitch follows arm height; a pulse slightly slower than the heart.
Scene(\slow_tide, { |scene|
	var drone = Drone(\tide, 48, 0.2);
	var pulse = Layer(\pulse, \mc_agent, [\freq, 96, \period, 1.0, \decay, 0.4, \shape, 0.2, \gain, 0.08]);
	var fb = scene.fb;
	drone.map(\calm, "/head/eeg/band/alpha/L", 0, 1, 0, false, 5);
	// Pitch from arm height (Alexander, 30 November 2026): arms down low, arms up an octave and a half higher.
	// It glides over about a second, so a slow arm movement bends the drone. (It followed fNIRS oxygenation before.)
	drone.map(\freq, "/body/arms/height", 44, 132, 0, false, 1);
	drone.map(\amp, "/body/qom/slow", 0.3, 1, 0, true, 5);
	drone.dir(spread: 1);
	scene.add(drone);
	pulse.map(\amp, "/body/still", 0, 1, 0, false, 3);
	pulse.dir(el: 0.5, spread: 0.8);
	scene.add(pulse);
	scene.every(2, {
		var hr = fb.value("/head/ppg/hr").linlin(0, 1, 40, 140);
		pulse.set(\period, 60 / hr * 1.1);
	});
})
