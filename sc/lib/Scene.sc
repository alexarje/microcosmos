// A scene: a set of layers, event handlers and routines, entered and exited as a whole.
Scene {
	var <name, <buildFunc, <group, <radGroup, <layers, <radiator, <server, <routines, <updateFunc, <state, <progress, <fb, <hub, <attack, <exitFuncs;

	*new { |name, buildFunc|
		^super.newCopyArgs(name.asSymbol, buildFunc).init
	}

	init {
		layers = [];
		routines = [];
		state = ();
		progress = 0;
		fb = FeatureBus.instance;
		exitFuncs = [];
	}

	enter { |radiator_, hubAddr, attack_ = 0.01|
		radiator = radiator_;
		server = radiator.server;
		hub = hubAddr;
		attack = attack_;
		group = Group(radiator.layerGroup, \addToTail);
		radGroup = Group(radiator.radGroup, \addToTail);
		buildFunc.value(this);
	}

	add { |layer|
		layer.play(this);
		layers = layers.add(layer);
		^layer
	}

	onEvent { |address, func|
		fb.onEvent(address, func);
	}

	every { |seconds, func|
		var r = Routine { loop { func.value; seconds.wait } }.play(SystemClock);
		routines = routines.add(r);
		^r
	}

	onUpdate { |func|
		updateFunc = func;
	}

	update { |p|
		progress = p;
		updateFunc.value(p);
	}

	report { |key ...values|
		hub !? { hub.sendMsg("/state/" ++ name ++ "/" ++ key, *values) };
	}

	onExit { |func|
		exitFuncs = exitFuncs.add(func);
	}

	exit { |fade = 4|
		exitFuncs.do(_.value); exitFuncs = [];
		routines.do(_.stop);
		routines = [];
		fb.clearEvents;
		layers.do { |l| l.release(fade) };
		// At least two seconds: a simulation layer's own release (a ringing
		// string, a decaying bank) runs 1 to 2 s past the crossfade, and
		// freeing the group under it cuts it off.
		SystemClock.sched(max(fade, 2) + 0.5, {
			group.free;
			radGroup.free;
			layers.do(_.freeBuses);
			nil
		});
	}
}

// Loads scene files on command from the hub.
SceneLoader {
	var <dir, <radiator, <hub, <current, <currentFile, <pending, <lastFade = 0.01, fb, oscFuncs, dependant;

	*new { |dir, radiator, hub|
		^super.newCopyArgs(dir, radiator, hub).init
	}

	init {
		fb = FeatureBus.instance;
		oscFuncs = [
			OSCFunc({ |msg| { this.load(msg[1].asString) }.defer }, '/scene/load'),
			OSCFunc({ |msg| { this.exit(msg[1].asFloat) }.defer }, '/scene/exit'),
			OSCFunc({ |msg| current !? { current.update(msg[1].asFloat) } }, '/scene/progress'),
			OSCFunc({ |msg| radiator.level_(msg[1].asFloat) }, '/scene/volume')
		];
		dependant = { |obj, what, arrived|
			if (what == \names) {
				if (pending.notNil) {
					{ this.load(pending) }.defer
				} {
					// A feature the scene asked for has just appeared: it is
					// bound to the zero bus until the scene is built again.
					if (current.notNil and: { arrived.notNil } and: { arrived.isEmpty.not }) {
						("SceneLoader: features arrived (" ++ arrived.join(", ")
							++ "), reloading " ++ currentFile).postln;
						{ this.exit(1); this.load(currentFile) }.defer;
					};
				};
			};
		};
		fb.addDependant(dependant);
	}

	load { |name|
		var path = dir +/+ (name ++ ".scd"), scene;
		if (File.exists(path).not) { ("SceneLoader: scene not found: " ++ path).warn; ^this };
		if (fb.ready.not) { pending = name; ("SceneLoader: waiting for features before loading " ++ name).postln; ^this };
		pending = nil;
		scene = path.load;
		if (scene.isKindOf(Scene).not) { ("SceneLoader: " ++ path ++ " did not return a Scene").warn; ^this };
		if (current.notNil) { this.exit(lastFade) };
		current = scene;
		currentFile = name;
		scene.enter(radiator, hub, lastFade);
		("scene: " ++ name).postln;
	}

	exit { |fade = 4|
		lastFade = fade;
		current !? { current.exit(fade) };
		current = nil;
	}

	free {
		oscFuncs.do(_.free);
		fb.removeDependant(dependant);
	}
}
