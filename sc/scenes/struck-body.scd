// Struck Body: three modal bodies struck by muscle onsets, postural spikes, breath and voice. Tension damps them. Silence between events.
Scene(\struck_body, { |scene|
	var plate = ModalBody(\plate, 82, 0.35);
	var bell = ModalBody(\bell, 247, 0.3);
	var bowl = ModalBody(\bowl, 660, 0.25);
	plate.map(\damp, "/arm/L/emg/total/mid", 0.1, 0.9);
	bell.map(\damp, "/arms/asym", 0.2, 0.8);
	bowl.map(\damp, "/arm/R/emg/total/mid", 0.1, 0.9);
	[plate, bell, bowl].do { |b, i|
		b.map(\bright, "/body/qom/slow", 0.2, 0.8);
		b.map(\az, "/head/imu/yaw", -0.5, 0.5);
		b.dir(el: [0.1, 0.4, 0.8][i], spread: [0.3, 0.5, 0.7][i]);
		scene.add(b);
	};
	scene.onEvent('/arm/L/emg/onset', { |a| plate.strike(a[1] / 8, a[2]) });
	scene.onEvent('/arm/R/emg/onset', { |a| bowl.strike(a[1] / 8, a[2]) });
	scene.onEvent('/arm/L/imu/spike', { |a| bell.strike(0.2, a[1]) });
	scene.onEvent('/arm/R/imu/spike', { |a| bell.strike(0.8, a[1]) });
	scene.onEvent('/mic/onset', { |a| bell.strike(0.5, a[1]) });
	scene.onEvent('/mic/breath/in', { |a| plate.strike(0.5, 0.2) });
	scene.onEvent('/body/state/change', { |a| bowl.strike(0.5, 0.4) });
})
