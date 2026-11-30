// Rising: one control, arm height (/body/arms/height, 0 arms down to 1 arms up). Arms down, the drone of Slow Tide,
// soft and dark; rising, the partials of Tension Spectrum enter and grow, their spectrum shaped by muscle tension; arms
// up, the struck bodies of Struck Pulse enter one by one on their breathing pulse, struck harder by tension. Every
// crossfade is continuous in arm height, so a slow arm gives a slow transformation. No head features.
// The presence gate is applied by the hub on the master level, for every scene that asks for it; the scene's own gating
// below no longer triggers, since the hub keeps /hub/scene/presence_gate at 0.
Scene(\rising, { |scene|
	var h = "/body/arms/height";
	var fb = scene.fb;
	var drone = Drone(\tide, 48, 0.16);
	var pulse = Layer(\pulse, \mc_agent, [\freq, 96, \period, 1.0, \decay, 0.4, \shape, 0.2, \gain, 0]);
	var plate = ModalBody(\plate, 82, 0.35);
	var bell = ModalBody(\bell, 247, 0.3);
	var bowl = ModalBody(\bowl, 660, 0.25);
	var bodies = [plate, bowl, bell];
	var field = PulseField(scene, [1.0, 0.94, 1.07], [1, 2, 3]);
	// The height at which each body starts to sound; it reaches full strength with the arms fully up.
	var starts = [0.4, 0.55, 0.7];
	var weight = { |i| fb.value(h).linlin(starts[i], 1.0, 0, 1) };
	var tension = { |i|
		var l = fb.value("/arm/L/emg/total/mid"), r = fb.value("/arm/R/emg/total/mid");
		[l, r, (l + r) / 2][i].linlin(0.06, 0.7, 0, 1)
	};
	// The hub raises /hub/scene/presence_gate only when the set list entry asks for it, the control page's
	// switch is on and camera frames arrive; otherwise the scene plays at full level.
	var beat = 0, layers = [drone], level, gated = { fb.value("/hub/scene/presence_gate") > 0.5 };

	// Arms down: the drone of Slow Tide, calm and dark with the arms low, brighter as they rise; its level stays,
	// so the other layers add to it and the whole grows gently from soft at the bottom.
	drone.map(\calm, h, 0.35, 1, 0, true, 1);
	drone.dir(spread: 1);
	scene.add(drone);

	// The heartbeat of Slow Tide, in the lower register only: it enters when the hands press, strongest with the arms
	// down, gone by half height.
	// Slightly slower than the heart when the headband is on; a resting 60 per minute without it.
	pulse.dir(el: 0.5, spread: 0.8);
	scene.add(pulse);
	layers = layers.add(pulse);

	// Rising: the two partial banks of Tension Spectrum, entering late and growing with height; the EMG envelopes
	// set the partials, and tension opens the radiation, as in that scene.
	#[\L, \R].do { |side, i|
		var feats = (0..7).collect { |c| "/arm/" ++ side ++ "/emg/env/" ++ c };
		var bank = PartialBank(("bank" ++ side).asSymbol, [55, 55.4][i], feats ++ feats, 0.25);
		bank.map(\gain, h, 0, 0.35, 1.5, false, 0.5);
		bank.map(\detune, "/arm/" ++ side ++ "/imu/qom/mid", 0, 1, 0, false, 0.3);
		bank.map(\spread, "/arm/" ++ side ++ "/emg/total/mid", 0.2, 1, 0, false, 0.5);
		bank.dir(az: [-0.5, 0.5][i], el: 0.2, spread: 0.2);
		scene.add(bank);
		layers = layers.add(bank);
	};

	// Arms up: the bodies of Struck Pulse.
	// Each strike rings out as its own voice, so the pulses and the bounces overlap instead of cutting each other off.
	bodies.do { |b| b.maxVoices = 8 };
	plate.map(\damp, "/arm/L/emg/total/slow", 0.15, 0.7);
	bowl.map(\damp, "/arm/R/emg/total/slow", 0.15, 0.7);
	bell.map(\damp, "/arms/asym", 0.2, 0.8);
	bodies.do { |b, i|
		b.map(\bright, "/body/qom/slow", 0.2, 0.8);
		b.dir(az: [-0.4, 0.4, 0][i], el: [0.1, 0.8, 0.4][i], spread: [0.3, 0.7, 0.5][i]);
		scene.add(b);
		layers = layers.add(b);
	};
	// The pulse: each body sounds once the arms pass its start height, louder the higher they are and the more
	// tense the muscles; relaxed arms still give a soft pulse, so raising the arms alone brings in the rhythm.
	field.onBeat = { |i, index|
		var vel = weight.(i) * (0.3 + (0.7 * tension.(i))) * if (index == 0) { 1 } { 0.55 };
		if (vel > 0.05) { bodies[i].strike(0.2 + (index * 0.23), vel) };
	};
	// Onsets strike at once and bounce, as in Struck Pulse, scaled by how far the arms are up.
	scene.onEvent('/arm/L/emg/onset', { |a|
		var w = weight.(0);
		if (w > 0.05) {
			plate.strike(a[1] / 8, a[2] * w);
			field.kick(0);
			field.bounce({ |v| plate.strike(a[1] / 8, v) }, a[2] * w, 0.3, fb.value("/arm/L/emg/total/slow").linlin(0, 1, 0.8, 0.5));
		};
	});
	scene.onEvent('/arm/R/emg/onset', { |a|
		var w = weight.(1);
		if (w > 0.05) {
			bowl.strike(a[1] / 8, a[2] * w);
			field.kick(1);
			field.bounce({ |v| bowl.strike(a[1] / 8, v) }, a[2] * w, 0.18, fb.value("/arm/R/emg/total/slow").linlin(0, 1, 0.8, 0.5));
		};
	});
	scene.onEvent('/arm/L/imu/spike', { |a| var w = weight.(2); if (w > 0.05) { bell.strike(0.2, a[1] * w); field.kick(2) } });
	scene.onEvent('/arm/R/imu/spike', { |a| var w = weight.(2); if (w > 0.05) { bell.strike(0.8, a[1] * w); field.kick(2) } });

	// Master level: a slow fade towards 1, or towards /cam/presence while the gate is active.
	level = if (gated.value) { 0 } { 1 };
	layers.do { |l| l.setDir(nil, nil, nil, level) };
	scene.every(0.05, {
		var target = if (gated.value) { fb.value("/cam/presence") } { 1 };
		var next = if (target > level) { (level + (0.05 / 3)).min(target) } { (level - (0.05 / 5)).max(target) };
		if (next != level) { level = next; layers.do { |l| l.setDir(nil, nil, nil, level) } };
		// A resting pulse near 66 per minute, faster with motion; stillness pulls the three together,
		// raised arms let them drift apart into a more complex pattern.
		field.tempo = fb.value("/body/qom/slow").linlin(0, 1, 1.1, 1.9);
		field.coupling = fb.value("/body/still").linlin(0, 1, 0.0, 0.9) * fb.value(h).linlin(0, 1, 1, 0.4);
		field.step(0.05);
		scene.report(\height, fb.value(h), level);
		// The heartbeat enters when the hands press (muscle tension in either arm), in the lower register; it
		// rises over about half a second and fades over about two when the hands relax.
		beat = beat + (((fb.value("/arm/L/emg/total/mid").max(fb.value("/arm/R/emg/total/mid"))).linlin(0.06, 0.5, 0, 1)
			- beat) * if (beat < 1) { 0.1 } { 0.025 });
		pulse.set(\gain, 0.08 * beat * fb.value(h).linlin(0, 0.5, 1, 0));
		pulse.set(\period, if (fb.value("/hub/alive/head") > 0.5) { 60 / fb.value("/head/ppg/hr").linlin(0, 1, 40, 140) * 1.1 } { 1.0 });
	});
})
