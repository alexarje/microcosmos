// Ecosystem: a population of pulsing agents evolves under the slow features. Stillness converges it; motion diversifies it.
Scene(\ecosystem, { |scene|
	var eco = Ecosystem(scene, 12, 110);
	var fb = scene.fb;
	scene.state[\ecosystem] = eco;
	scene.every(10, {
		var period = 1.0, headAlive = fb.value("/hub/alive/head") > 0.5, micAlive = fb.value("/hub/alive/mic") > 0.5;
		if (headAlive) { period = 60 / fb.value("/head/ppg/hr").linlin(0, 1, 40, 140) };
		if (headAlive.not and: micAlive) { period = 4.0 };
		eco.setEnvironment(period, fb.value("/arms/asym"), fb.value("/body/qom/slow").linlin(0, 1, 0.02, 0.4));
		eco.generation;
	});
})
