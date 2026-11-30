// Output stage. Layers write mono into a bus with a direction; the radiator puts it on the speakers.
Radiator {
	var <server, <drivers, <masterLevel, <layerGroup, <radGroup, <masterGroup, <numOutputs, master;

	*load { |server, mode, geometryPath, masterLevel = 0.7|
		var drivers = this.readGeometry(geometryPath);
		^if (mode.asString == "hemisphere") {
			Hemisphere(server, drivers, masterLevel)
		} {
			Stereo(server, drivers, masterLevel)
		}
	}

	*readGeometry { |path|
		var raw, list;
		if (File.exists(path).not) {
			("Radiator: geometry file not found: " ++ path ++ ", using default six-driver geometry").warn;
			^this.prDefaultGeometry
		};
		raw = File.readAllString(path).parseJSON;
		list = raw["drivers"];
		if (list.isNil) {
			("Radiator: geometry file has no drivers: " ++ path ++ ", using default six-driver geometry").warn;
			^this.prDefaultGeometry
		};
		^list.collect { |d|
			(az: d["az"].asString.asFloat, el: d["el"].asString.asFloat, trim: (d["trim"] ? "0").asString.asFloat)
		}
	}

	*prDefaultGeometry {
		^[
			(az: 0.0, el: 15.0, trim: 0.0),
			(az: 72.0, el: 15.0, trim: 0.0),
			(az: 144.0, el: 15.0, trim: 0.0),
			(az: 216.0, el: 15.0, trim: 0.0),
			(az: 288.0, el: 15.0, trim: 0.0),
			(az: 0.0, el: 90.0, trim: 0.0)
		]
	}

	*new { |server, drivers, masterLevel = 0.7|
		^super.newCopyArgs(server, drivers, masterLevel).init
	}

	init {
		numOutputs = this.numChannels;
		this.defineSynthDefs;
		layerGroup = Group(server);
		radGroup = Group.after(layerGroup);
		masterGroup = Group.after(radGroup);
		if (server.serverRunning) {
			server.sync;
			master = Synth(\mc_master, [\level, masterLevel], masterGroup);
		};
	}

	numChannels { ^2 }
	defName { ^\mc_rad2 }

	defineSynthDefs {
		var n = numOutputs;
		SynthDef(\mc_master, { |level = 0.7|
			var sig = In.ar(0, n);
			ReplaceOut.ar(0, Limiter.ar(sig * level, 0.95, 0.01));
		}).add;
		SynthDef(\mc_map, { |in, out, lo = 0, hi = 1, curve = 0, invert = 0, lag = 0.05|
			var x = In.kr(in);
			var lin, grow, a, b, cur;
			x = Select.kr(invert, [x, 1 - x]);
			lin = x.linlin(0, 1, lo, hi);
			grow = curve.exp;
			a = (hi - lo) / (1 - grow + 1e-6);
			b = lo + a;
			cur = b - (a * (grow ** x));
			x = Select.kr(curve.abs < 0.001, [cur, lin]);
			Out.kr(out, Lag.kr(x, lag));
		}).add;
		this.defineRadiator;
	}

	defineRadiator {
		SynthDef(\mc_rad2, { |in, az = 0, el = 0, spread = 0.5, amp = 1, gate = 1, attack = 0.01, release = 1|
			var sig = In.ar(in) * amp * EnvGen.kr(Env.asr(attack, 1, release), gate, doneAction: 2);
			Out.ar(0, Pan2.ar(sig, sin(az * 2pi) * (1 - spread)));
		}).add;
	}

	synth { |inBus, az, el, spread, amp, attack = 0.01, target|
		if (master.isNil and: { server.serverRunning }) { master = Synth(\mc_master, [\level, masterLevel], masterGroup) };
		^Synth(this.defName, [\in, inBus, \az, az.asMap, \el, el.asMap, \spread, spread.asMap, \amp, amp.asMap, \attack, attack]
			++ this.extraArgs, target ? radGroup, \addToTail)
	}

	// The overall level, from the control page's volume slider. The limiter after it stops clipping.
	level_ { |value|
		masterLevel = value.clip(0, 4);
		master !? { master.set(\level, masterLevel) };
	}

	extraArgs { ^[] }

	free {
		[layerGroup, radGroup, masterGroup].do(_.free);
	}
}

Stereo : Radiator {
}

Hemisphere : Radiator {
	numChannels { ^6 }
	defName { ^\mc_rad6 }

	init {
		if (drivers.size != 6) {
			Error("Hemisphere needs exactly six drivers, got " ++ drivers.size
				++ ". Fix the drivers list in the geometry file, or set \"output\": \"stereo\" in config/sc.json.").throw;
		};
		^super.init
	}

	*gains { |az, el, spread, drivers|
		var azr = az * 2pi, elr = el * 0.5pi;
		var r = [sin(azr) * cos(elr), cos(azr) * cos(elr), sin(elr)];
		var p = spread.linlin(0, 1, 4, 0);
		var g = drivers.collect { |d|
			var da = d.az.degrad, de = d.el.degrad;
			var dot = (r[0] * sin(da) * cos(de)) + (r[1] * cos(da) * cos(de)) + (r[2] * sin(de));
			max(dot, 0) ** p
		};
		var norm = max(g.squared.sum.sqrt, 0.001);
		^g.collect { |v, i| v / norm * drivers[i].trim.dbamp }
	}

	defineRadiator {
		SynthDef(\mc_rad6, { |in, az = 0, el = 0, spread = 0.5, amp = 1, gate = 1, attack = 0.01, release = 1,
			dAz = #[0, 0, 0, 0, 0, 0], dEl = #[0, 0, 0, 0, 0, 0], trim = #[1, 1, 1, 1, 1, 1]|
			var sig = In.ar(in) * amp * EnvGen.kr(Env.asr(attack, 1, release), gate, doneAction: 2);
			var azr = az * 2pi, elr = el * 0.5pi;
			var r = [sin(azr) * cos(elr), cos(azr) * cos(elr), sin(elr)];
			var p = spread.linlin(0, 1, 4, 0);
			var g = 6.collect { |i|
				var dot = (r[0] * sin(dAz[i]) * cos(dEl[i])) + (r[1] * cos(dAz[i]) * cos(dEl[i])) + (r[2] * sin(dEl[i]));
				max(dot, 0) ** p
			};
			var norm = max(g.squared.sum.sqrt, 0.001);
			g = g / norm * trim;
			Out.ar(0, sig * g);
		}).add;
	}

	extraArgs {
		^[\dAz, drivers.collect { |d| d.az.degrad }, \dEl, drivers.collect { |d| d.el.degrad }, \trim, drivers.collect { |d| d.trim.dbamp }]
	}
}
