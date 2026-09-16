// Automaton: the sixteen EMG channels seed a cellular automaton clocked by breath (or heart, or a slow fallback clock);
// every live cell fires an impulse through a tuned resonator on one of the six drivers.
Scene(\automaton, { |scene|
	var auto = Automaton(scene, 16, 110, 55);
	var fb = scene.fb;
	var lastClock = 0, fallback = 4.0;
	var tick = { lastClock = SystemClock.seconds; auto.step };
	scene.state[\automaton] = auto;
	auto.seedFunc = {
		(0..7).collect { |i| (fb.value("/arm/L/emg/env/" ++ i) > 0.5).binaryValue }
		++ (0..7).collect { |i| (fb.value("/arm/R/emg/env/" ++ i) > 0.5).binaryValue }
	};
	scene.onEvent('/mic/breath/in', { tick.value });
	scene.onEvent('/head/ppg/beat', { if (fb.value("/hub/alive/mic") < 0.5) { tick.value } });
	scene.every(0.25, {
		if (SystemClock.seconds - lastClock > (fallback * 2)) { tick.value };
		auto.setAmp(fb.value("/body/qom/mid").linlin(0, 1, 1, 0.2));
	});
	scene.onUpdate { |p| auto.rule = [110, 30, 90, 150].wrapAt((p * 4).floor) };
})
