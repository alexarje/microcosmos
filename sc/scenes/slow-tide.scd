// Slow Tide: a drone whose calm follows alpha power and whose pitch drifts with oxygenation; a pulse slightly slower than the heart.
Scene(\slow_tide, { |scene|
	var drone = Drone(\tide, 48, 0.2);
	var pulse = Layer(\pulse, \mc_agent, [\freq, 96, \period, 1.0, \decay, 0.4, \shape, 0.2, \gain, 0.08]);
	var fb = scene.fb;
	drone.map(\calm, "/head/eeg/band/alpha/L", 0, 1, 0, false, 5);
	drone.map(\freq, "/head/fnirs/hbo", 44, 52, 0, false, 10);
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
