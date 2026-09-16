// Sandbox: every sensor family audible on its own, for calibration and learning.
Scene(\sandbox, { |scene|
	var bell = ModalBody(\bell, 330, 0.3);
	var motion = NoiseBand(\motion, 400, 0.1, 0);
	#[\L, \R].do { |side, i|
		var s = Sine(("sine" ++ side).asSymbol, 220, 0);
		s.map(\freq, "/arm/" ++ side ++ "/imu/tilt/pitch", 110, 880, 2);
		s.map(\gain, "/arm/" ++ side ++ "/emg/total/fast", 0, 0.25);
		s.dir(az: [0.8, 0.2][i], el: 0.1, spread: 0.3);
		scene.add(s);
	};
	motion.map(\gain, "/body/qom/fast", 0, 0.4);
	motion.map(\freq, "/head/imu/yaw", 200, 2000, 3);
	motion.dir(spread: 1);
	scene.add(motion);
	bell.dir(el: 0.8, spread: 0.6);
	scene.add(bell);
	scene.onEvent('/arm/L/emg/onset', { |a| bell.strike(0.3, a[2]) });
	scene.onEvent('/arm/R/emg/onset', { |a| bell.strike(0.7, a[2]) });
	scene.onEvent('/mic/onset', { |a| bell.strike(0.5, a[1]) });
	scene.onEvent('/head/ppg/beat', { |a| bell.strike(0.5, 0.15) });
})
