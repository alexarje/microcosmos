// One sound layer: a SynthDef instance, its feature mappings, and its radiator synth.
Layer {
	var <name, <defName, <args, <mappings, <arrayMappings, <scene, <synth, <radSynth, <outBus, <dirBuses, <mappers, <paramBuses, <group;
	var <az = 0, <el = 0, <spread = 0.5, <amp = 1;

	*new { |name, defName, args|
		^super.newCopyArgs(name, defName, args ? []).init
	}

	init {
		mappings = [];
		arrayMappings = [];
		mappers = [];
		paramBuses = [];
	}

	map { |param, feature, lo = 0, hi = 1, curve = 0, invert = false, lag = 0.05|
		mappings = mappings.add((param: param.asSymbol, feature: feature, lo: lo, hi: hi, curve: curve, invert: invert, lag: lag));
	}

	mapArray { |param, features, lo = 0, hi = 1, curve = 0, invert = false, lag = 0.05|
		arrayMappings = arrayMappings.add((param: param.asSymbol, features: features, lo: lo, hi: hi, curve: curve, invert: invert, lag: lag));
	}

	dir { |az_ = 0, el_ = 0, spread_ = 0.5, amp_ = 1|
		az = az_; el = el_; spread = spread_; amp = amp_;
	}

	play { |scene_|
		var server, fb, extra = [], target;
		scene = scene_;
		server = scene.server;
		fb = scene.fb;
		group = Group(scene.group, \addToTail);
		outBus = Bus.audio(server, 1);
		dirBuses = (az: Bus.control(server, 1), el: Bus.control(server, 1), spread: Bus.control(server, 1), amp: Bus.control(server, 1));
		dirBuses[\az].set(az); dirBuses[\el].set(el); dirBuses[\spread].set(spread); dirBuses[\amp].set(amp);
		arrayMappings.do { |m|
			var pb = Bus.control(server, m.features.size);
			m.features.do { |f, i|
				mappers = mappers.add(Synth(\mc_map, [\in, fb.bus(f), \out, pb.index + i, \lo, m.lo, \hi, m.hi, \curve, m.curve,
					\invert, m.invert.binaryValue, \lag, m.lag], group, \addToTail));
			};
			paramBuses = paramBuses.add(pb);
			extra = extra ++ [m.param, pb.index];
		};
		synth = Synth(defName, [\out, outBus] ++ args ++ extra, group, \addToTail);
		radSynth = scene.radiator.synth(outBus, dirBuses[\az], dirBuses[\el], dirBuses[\spread], dirBuses[\amp], scene.attack, scene.radGroup);
		mappings.do { |m|
			var pb = Bus.control(server, 1);
			mappers = mappers.add(Synth(\mc_map, [\in, fb.bus(m.feature), \out, pb, \lo, m.lo, \hi, m.hi, \curve, m.curve,
				\invert, m.invert.binaryValue, \lag, m.lag], group, \addToHead));
			paramBuses = paramBuses.add(pb);
			target = if (#[az, el, spread, amp].includes(m.param)) { radSynth } { synth };
			target.map(m.param, pb);
		};
	}

	set { |...pairs|
		if (synth.notNil) { synth.set(*pairs) };
	}

	setDir { |az_, el_, spread_, amp_|
		if (dirBuses.isNil) { ^this };
		az_ !? { dirBuses[\az].set(az_) };
		el_ !? { dirBuses[\el].set(el_) };
		spread_ !? { dirBuses[\spread].set(spread_) };
		amp_ !? { dirBuses[\amp].set(amp_) };
	}

	release { |fade = 1|
		if (radSynth.notNil) { radSynth.set(\release, fade, \gate, 0) };
	}

	freeBuses {
		if (outBus.notNil) { outBus.free };
		dirBuses !? { dirBuses.do(_.free) };
		paramBuses.do(_.free);
	}
}
