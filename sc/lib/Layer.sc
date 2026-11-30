// One sound layer: a SynthDef instance, its feature mappings, and its radiator synth.
Layer {
	var <name, <defName, <args, <mappings, <arrayMappings, <scene, <synth, <radSynth, <outBus, <dirBuses, <mappers, <paramBuses, <group;
	var dirAz = 0, dirEl = 0, dirSpread = 0.5, dirAmp = 1;
	var busByParam;

	*new { |name, defName, args|
		^super.newCopyArgs(name, defName, args ? []).init
	}

	az { ^dirAz }
	el { ^dirEl }
	spread { ^dirSpread }
	amp { ^dirAmp }

	init {
		mappings = [];
		arrayMappings = [];
		mappers = [];
		paramBuses = [];
	}

	map { |param, feature, lo = 0, hi = 1, curve = 0, invert = false, lag = 0.05|
		mappings = mappings.add((param: param.asSymbol, feature: feature, lo: lo, hi: hi, curve: curve, inverted: invert, lag: lag));
	}

	mapArray { |param, features, lo = 0, hi = 1, curve = 0, invert = false, lag = 0.05|
		arrayMappings = arrayMappings.add((param: param.asSymbol, features: features, lo: lo, hi: hi, curve: curve, inverted: invert, lag: lag));
	}

	dir { |az, el, spread, amp|
		az !? { dirAz = az };
		el !? { dirEl = el };
		spread !? { dirSpread = spread };
		amp !? { dirAmp = amp };
		^this
	}

	play { |scene_|
		var server, fb, extra = [], target;
		scene = scene_;
		server = scene.server;
		fb = scene.fb;
		group = Group(scene.group, \addToTail);
		outBus = Bus.audio(server, 1);
		dirBuses = (az: Bus.control(server, 1), el: Bus.control(server, 1), spread: Bus.control(server, 1), amp: Bus.control(server, 1));
		dirBuses[\az].set(dirAz); dirBuses[\el].set(dirEl); dirBuses[\spread].set(dirSpread); dirBuses[\amp].set(dirAmp);
		arrayMappings.do { |m|
			var pb = Bus.control(server, m.features.size);
			m.features.do { |f, i|
				mappers = mappers.add(this.prMapper(fb.bus(f), pb.index + i, m, \addToTail));
			};
			paramBuses = paramBuses.add(pb);
			extra = extra ++ [m.param, pb.index];
		};
		synth = Synth(defName, [\out, outBus] ++ args ++ extra, group, \addToTail);
		radSynth = scene.radiator.synth(outBus, dirBuses[\az], dirBuses[\el], dirBuses[\spread], dirBuses[\amp], scene.attack, scene.radGroup);
		mappings.do { |m|
			var pb = Bus.control(server, 1);
			mappers = mappers.add(this.prMapper(fb.bus(m.feature), pb, m, \addToHead));
			paramBuses = paramBuses.add(pb);
			busByParam = (busByParam ? ()).put(m.param, pb);
			target = if (#[az, el, spread, amp].includes(m.param)) { radSynth } { synth };
			target.map(m.param, pb);
		};
	}

	prMapper { |inBus, outIndex, m, addAction|
		^Synth(\mc_map, [\in, inBus, \out, outIndex, \lo, m.lo, \hi, m.hi, \curve, m.curve,
			\invert, m.inverted.binaryValue, \lag, m.lag], group, addAction)
	}

	// The control bus a mapped parameter reads from, or nil when the parameter is not mapped.
	paramBus { |param| ^busByParam !? { busByParam[param.asSymbol] } }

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
