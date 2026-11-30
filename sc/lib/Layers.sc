// SynthDefs for every layer, plus thin Layer subclasses.
LayerDefs {
	*define {
		SynthDef(\mc_partials, { |out, freq = 110, amps, detune = 0, gain = 0.2|
			var a = Lag.kr(In.kr(amps, 16), 0.1);
			var freqs = (1..16).collect { |i| freq * i * (1 + (detune * 0.002 * i)) };
			var sig = SinOsc.ar(freqs, 0, a / (1..16).sqrt).sum;
			Out.ar(out, sig * gain * 0.25);
		}).add;

		SynthDef(\mc_modal, { |out, t_strike = 0, freq = 220, damp = 0.5, pos = 0.5, bright = 0.5, gain = 0.3|
			var ratios = #[1, 2.0, 2.4, 3.0, 4.5, 5.33, 6.7, 8.1];
			var exc = LPF.ar(WhiteNoise.ar, bright.linexp(0, 1, 800, 8000)) * Decay2.kr(t_strike, 0.001, 0.02);
			var amps = ratios.collect { |r, i| ((pos * pi * (i + 1)).sin).abs.max(0.05) / (i + 1) };
			var rings = ratios.collect { |r| damp.linexp(0, 1, 6, 0.15) / r.sqrt };
			var sig = DynKlank.ar(`[ratios * freq, amps, rings], exc);
			Out.ar(out, sig * gain * 0.3);
		}).add;

		// One strike of a modal body as its own voice: it rings out with the position, damping and brightness it was
		// struck with, so overlapping strikes do not cut each other off. It frees itself when silent, or fades over
		// 0.15 s when the body has too many voices.
		SynthDef(\mc_modal_voice, { |out, vel = 1, freq = 220, damp = 0.5, pos = 0.5, bright = 0.5, gain = 0.3, gate = 1|
			var ratios = #[1, 2.0, 2.4, 3.0, 4.5, 5.33, 6.7, 8.1];
			var exc = LPF.ar(WhiteNoise.ar, bright.linexp(0, 1, 800, 8000)) * EnvGen.ar(Env.perc(0.001, 0.02)) * vel;
			var amps = ratios.collect { |r, i| ((pos * pi * (i + 1)).sin).abs.max(0.05) / (i + 1) };
			var rings = ratios.collect { |r| damp.linexp(0, 1, 6, 0.15) / r.sqrt };
			var sig = Klank.ar(`[ratios * freq, amps, rings], exc);
			var env = EnvGen.kr(Env.asr(0, 1, 0.15), gate, doneAction: 2);
			DetectSilence.ar(sig + Impulse.ar(0), 1e-4, 0.3, doneAction: 2);
			Out.ar(out, sig * gain * 0.3 * env);
		}).add;

		SynthDef(\mc_string, { |out, t_pluck = 0, freq = 220, decay = 4, coef = 0.3, gain = 0.3|
			var vel = Latch.kr(t_pluck, t_pluck).max(0.05);
			var sig = Pluck.ar(PinkNoise.ar(vel), T2A.ar(t_pluck), 0.2, 1 / freq.max(20), decay, coef);
			Out.ar(out, sig * gain);
		}).add;

		SynthDef(\mc_impulse, { |out, freq = 440, decay = 0.5, gain = 0.2|
			var sig = Ringz.ar(Impulse.ar(0), freq, decay) * 0.1;
			Line.kr(0, 1, decay + 0.2, doneAction: 2);
			Out.ar(out, sig * gain);
		}).add;

		SynthDef(\mc_agent, { |out, freq = 220, period = 1, decay = 0.3, shape = 0.5, gain = 0.1, gate = 1|
			var trig = Impulse.kr(1 / period.max(0.05));
			var env = Decay2.kr(trig, 0.005, decay);
			var sig = XFade2.ar(SinOsc.ar(freq), LFTri.ar(freq) * 0.6, shape * 2 - 1) * env;
			sig = sig * EnvGen.kr(Env.asr(1, 1, 2), gate, doneAction: 2);
			Out.ar(out, sig * gain);
		}).add;

		SynthDef(\mc_drone, { |out, freq = 55, calm = 0.5, gain = 0.2|
			var ratios = #[1, 1.5, 2, 3, 4, 6];
			var levels = #[1, 0.4, 0.6, 0.3, 0.2, 0.1];
			var det = 6.collect { |i| 1 + (LFNoise1.kr(0.05 + (i * 0.01)) * 0.003 * (1 - calm)) };
			var sig = Mix(SinOsc.ar(freq * ratios * det) * levels);
			sig = LPF.ar(sig, calm.linexp(0, 1, 3000, 300));
			Out.ar(out, sig * gain * 0.2);
		}).add;

		SynthDef(\mc_noiseband, { |out, freq = 500, q = 0.05, gain = 0.2|
			Out.ar(out, BPF.ar(PinkNoise.ar, Lag.kr(freq, 0.1), q.max(0.01)) * Lag.kr(gain, 0.05));
		}).add;

		SynthDef(\mc_sine, { |out, freq = 440, gain = 0.1|
			Out.ar(out, SinOsc.ar(Lag.kr(freq, 0.1)) * Lag.kr(gain, 0.05));
		}).add;
	}
}

PartialBank : Layer {
	*new { |name, freq = 110, features, gain = 0.2|
		var l = super.new(name, \mc_partials, [\freq, freq, \gain, gain]);
		l.mapArray(\amps, features.wrapExtend(16));
		^l
	}
}

ModalBody : Layer {
	// maxVoices 0 (the default) strikes the one resonator, as before: a new strike re-excites it and its new position
	// and damping apply to the ringing at once. maxVoices > 0 gives each strike its own voice that rings out, up to that
	// many at a time per body; the oldest fades when one more is needed (Rising, 30 November 2026).
	var <>maxVoices = 0, voices;
	*new { |name, freq = 220, gain = 0.3|
		^super.new(name, \mc_modal, [\freq, freq, \gain, gain])
	}
	strike { |pos = 0.5, vel = 1|
		var v, ctl;
		if (maxVoices <= 0 or: { outBus.isNil }) { ^this.set(\pos, pos, \t_strike, vel.clip(0.05, 1)) };
		voices = (voices ? []).select(_.isPlaying);
		while { voices.size >= maxVoices } { voices.removeAt(0).set(\gate, 0) };
		ctl = [\out, outBus, \vel, vel.clip(0.05, 1), \pos, pos] ++ args;
		v = Synth(\mc_modal_voice, ctl, group, \addToTail);
		NodeWatcher.register(v, true);
		// The voice reads damping and brightness from the same mapped buses as the resonator.
		#[\damp, \bright].do { |p| this.paramBus(p) !? { |b| v.map(p, b) } };
		voices = voices.add(v);
	}
}

WaveguideString : Layer {
	*new { |name, freq = 220, gain = 0.3|
		^super.new(name, \mc_string, [\freq, freq, \gain, gain])
	}
	pluck { |vel = 1|
		this.set(\t_pluck, vel.clip(0.05, 1));
	}
}

Drone : Layer {
	*new { |name, freq = 55, gain = 0.2|
		^super.new(name, \mc_drone, [\freq, freq, \gain, gain])
	}
}

NoiseBand : Layer {
	*new { |name, freq = 500, q = 0.05, gain = 0.2|
		^super.new(name, \mc_noiseband, [\freq, freq, \q, q, \gain, gain])
	}
}

Sine : Layer {
	*new { |name, freq = 440, gain = 0.1|
		^super.new(name, \mc_sine, [\freq, freq, \gain, gain])
	}
}
