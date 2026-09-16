// Shared server-boot logic with a device/output-count fallback.
// Used by sc/microcosmos.scd and by sc/test/boot_fallback.scd.
Boot {
	*start { |cfg, root, hub, onReady, fallbackWait = 10|
		var numOut = cfg["numOutputs"].asString.asInteger.max(2);
		var mode = cfg["output"].asString;
		var device = cfg["device"];
		var s = Server.default;
		var fellBack = false;
		var start;

		s.options.numInputBusChannels = 2;
		s.options.memSize = 2 ** 18;
		s.options.maxNodes = 4096;

		start = {
			s.options.numOutputBusChannels = numOut;
			if (device.notNil and: { device.asString != "null" } and: { device.asString.size > 0 }) {
				s.options.device = device.asString;
			} {
				s.options.device = nil;
			};
			s.boot;
		};

		s.doWhenBooted {
			var fb, radiator, loader;
			fb = FeatureBus(s);
			radiator = Radiator.load(s, mode, root +/+ cfg["geometry"].asString, cfg["masterLevel"].asString.asFloat);
			LayerDefs.define;
			s.sync;
			loader = SceneLoader(root +/+ "sc/scenes", radiator, hub);
			Routine { loop { hub.sendMsg('/sc/heartbeat', radiator.class.name.asString); 1.wait } }.play(SystemClock);
			onReady.value(s, radiator, loader, fellBack);
		};

		SystemClock.sched(fallbackWait, {
			if (s.serverRunning.not and: { fellBack.not }) {
				"server did not boot with the configured device; falling back to stereo on the default device".warn;
				fellBack = true;
				device = nil;
				numOut = 2;
				mode = "stereo";
				s.quit;
				start.value;
			};
			nil
		});

		start.value;
	}
}
