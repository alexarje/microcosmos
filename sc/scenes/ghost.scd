// Ghost: your logged micromotion as a second body. Two partial banks, one live and one from the log; a drone opens with coherence.
Scene(\ghost, { |scene|
	var live = PartialBank(\live, 110, (0..7).collect { |i| "/arm/L/emg/env/" ++ i } ++ (0..7).collect { |i| "/arm/R/emg/env/" ++ i }, 0.25);
	var ghost = PartialBank(\ghost, 110.6, (0..7).collect { |i| "/ghost/arm/L/emg/env/" ++ i } ++ (0..7).collect { |i| "/ghost/arm/R/emg/env/" ++ i }, 0.25);
	var drone = Drone(\coh, 55, 0.12);
	live.map(\amp, "/body/qom/mid", 0, 1, 2, true, 0.5);
	live.dir(-0.15, 0.2, 0.4);
	ghost.map(\amp, "/ghost/body/qom/mid", 0, 1, 2, true, 0.5);
	ghost.dir(0.15, 0.2, 0.4);
	drone.map(\calm, "/ghost/coherence", 0, 1);
	drone.map(\amp, "/ghost/coherence", 0, 1, 3);
	drone.dir(0, 0.9, 1);
	scene.add(live); scene.add(ghost); scene.add(drone);
})
