// Pendulum: sway is the force on a chain of coupled pendulums; their swings pluck strings and keep ringing after the body stops.
Scene(\pendulum, { |scene|
	var chain = PendulumChain(scene, 5, 110);
	var drone = Drone(\drone, 55, 0.15);
	var fb = scene.fb;
	drone.map(\calm, "/body/qom/slow", 0, 1, 0, true, 2);
	drone.map(\amp, "/body/still_time", 0.2, 1, -2, false, 2);
	drone.dir(spread: 1);
	scene.add(drone);
	scene.every(0.05, {
		var l = fb.value("/arm/L/imu/tilt/roll") - 0.5, r = fb.value("/arm/R/imu/tilt/roll") - 0.5;
		var q = fb.value("/body/qom/fast");
		chain.setForce([l * 12, q * 6, (l + r) * 4, q * 6, r * 12]);
		chain.step(0.05);
	});
})
