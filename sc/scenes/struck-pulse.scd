// Struck Pulse: the three modal bodies of Struck Body on a shared, breathing pulse. Three coupled
// oscillators beat 1, 2 and 3 times per cycle; stillness couples them into one pulse and motion lets
// them drift apart. Muscle tension is the mallet: relaxed arms leave the pulse silent, a clench makes
// it sound. A muscle onset strikes at once, takes the lead of the pulse and bounces like a dropped ball.
Scene(\struck_pulse, { |scene|
	var plate = ModalBody(\plate, 82, 0.35);
	var bell = ModalBody(\bell, 247, 0.3);
	var bowl = ModalBody(\bowl, 660, 0.25);
	var bodies = [plate, bowl, bell];
	var field = PulseField(scene, [1.0, 0.94, 1.07], [1, 2, 3]);
	var fb = scene.fb;
	var level = { |i|
		var l = fb.value("/arm/L/emg/total/mid"), r = fb.value("/arm/R/emg/total/mid");
		[l, r, (l + r) / 2][i]
	};
	plate.map(\damp, "/arm/L/emg/total/slow", 0.15, 0.7);
	bowl.map(\damp, "/arm/R/emg/total/slow", 0.15, 0.7);
	bell.map(\damp, "/arms/asym", 0.2, 0.8);
	bodies.do { |b, i|
		b.map(\bright, "/body/qom/slow", 0.2, 0.8);
		b.map(\az, "/head/imu/yaw", -0.5, 0.5);
		b.dir(el: [0.1, 0.8, 0.4][i], spread: [0.3, 0.7, 0.5][i]);
		scene.add(b);
	};
	// The pulse: accents on the first beat of each cycle, the position on the body moving with the beat.
	field.onBeat = { |i, index|
		var vel = level.(i).linlin(0.06, 0.7, 0, 1) * if (index == 0) { 1 } { 0.55 };
		if (vel > 0.05) { bodies[i].strike(0.2 + (index * 0.23), vel) };
	};
	scene.every(0.05, {
		// A resting pulse near 66 per minute, faster with motion; stillness pulls the three together.
		field.tempo = fb.value("/body/qom/slow").linlin(0, 1, 1.1, 1.9);
		field.coupling = fb.value("/body/still").linlin(0, 1, 0.0, 0.9);
		field.step(0.05);
	});
	// Onsets: strike now, take the lead, and bounce. A tense arm damps the rebounds.
	scene.onEvent('/arm/L/emg/onset', { |a|
		plate.strike(a[1] / 8, a[2]);
		field.kick(0);
		field.bounce({ |v| plate.strike(a[1] / 8, v) }, a[2], 0.3, fb.value("/arm/L/emg/total/slow").linlin(0, 1, 0.8, 0.5));
	});
	scene.onEvent('/arm/R/emg/onset', { |a|
		bowl.strike(a[1] / 8, a[2]);
		field.kick(1);
		field.bounce({ |v| bowl.strike(a[1] / 8, v) }, a[2], 0.18, fb.value("/arm/R/emg/total/slow").linlin(0, 1, 0.8, 0.5));
	});
	scene.onEvent('/arm/L/imu/spike', { |a| bell.strike(0.2, a[1]); field.kick(2) });
	scene.onEvent('/arm/R/imu/spike', { |a| bell.strike(0.8, a[1]); field.kick(2) });
	scene.onEvent('/mic/onset', { |a| field.bounce({ |v| bell.strike(0.5, v) }, a[1], 0.22, 0.72) });
})
