Scene(\_test, { |scene|
	// Counted in the interpreter environment, not in scene.state: a reload
	// makes a new Scene, so the test needs a number that outlives it.
	~mcTestBuilds = (~mcTestBuilds ? 0) + 1;
	scene.state[\built] = ~mcTestBuilds;
	scene.onEvent('/x/ping', { |args| scene.state[\ping] = args });
	scene.onUpdate { |p| scene.state[\p] = p };
	// Asked for before the hub announces it; the loader must rebuild the scene
	// once the name arrives, instead of leaving it on the zero bus.
	scene.state[\late] = scene.fb.bus("/x/late");
})
