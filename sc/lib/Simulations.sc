// Language-side simulations that drive layers: a pendulum chain, a cellular automaton and an evolving population.

PendulumChain {
	var <scene, <n, <baseFreq, <lengths, <strings, <theta, <omega, <force, <lastSign;
	var <>k = 2.0, <>damping = 0.15, <>g = 9.81;

	*new { |scene, n = 5, baseFreq = 110, lengths|
		^super.new.init(scene, n, baseFreq, lengths)
	}

	init { |scene_, n_, baseFreq_, lengths_|
		scene = scene_; n = n_; baseFreq = baseFreq_;
		lengths = lengths_ ?? { n.collect { |i| 0.6 + (i * 0.25) } };
		theta = 0.0 ! n; omega = 0.0 ! n; force = 0.0 ! n; lastSign = 0 ! n;
		strings = n.collect { |i|
			var s = WaveguideString(("pend" ++ i).asSymbol, baseFreq * (lengths[0] / lengths[i]).sqrt * #[1, 1.5, 2, 2.5, 3, 4, 5, 6].wrapAt(i), 0.3);
			s.dir(az: (i / n) - 0.5, el: 0.2, spread: 0.3);
			scene.add(s);
		};
	}

	setForce { |arr|
		force = arr.wrapExtend(n);
	}

	step { |dt = 0.05|
		var sub = 4, h = dt / sub;
		sub.do {
			var acc = n.collect { |i|
				var coupling = 0.0;
				if (i > 0) { coupling = coupling + (k * (theta[i - 1] - theta[i])) };
				if (i < (n - 1)) { coupling = coupling + (k * (theta[i + 1] - theta[i])) };
				(g / lengths[i] * sin(theta[i])).neg - (damping * omega[i]) + coupling + force[i]
			};
			n.do { |i|
				omega[i] = omega[i] + (acc[i] * h);
				theta[i] = theta[i] + (omega[i] * h);
			};
		};
		n.do { |i|
			var sign = theta[i].sign;
			if ((sign != lastSign[i]) and: { omega[i].abs > 0.3 }) { strings[i].pluck(omega[i].abs.clip(0.3, 3) / 3) };
			lastSign[i] = sign;
		};
		scene.report(\pendulum, *theta);
	}
}

Automaton {
	var <scene, <n, <>rule, <root, <scale, <cells, <>seedFunc, <>decay = 0.6, outBuses, dirs, rads;

	*new { |scene, n = 16, rule = 110, root = 55, scale|
		^super.new.init(scene, n, rule, root, scale)
	}

	init { |scene_, n_, rule_, root_, scale_|
		var server;
		scene = scene_; n = n_; rule = rule_; root = root_;
		server = scene.server;
		scale = scale_ ?? { [0, 2, 4, 7, 9, 12, 14, 16, 19, 21, 24, 26, 28, 31, 33, 36] };
		cells = 0 ! n; cells[n div: 2] = 1;
		seedFunc = { 0 ! n };
		outBuses = 6.collect { Bus.audio(server, 1) };
		dirs = 6.collect { |i|
			var d = (az: Bus.control(server, 1), el: Bus.control(server, 1), spread: Bus.control(server, 1), amp: Bus.control(server, 1));
			d[\az].set(i / 6); d[\el].set(0.1); d[\spread].set(0.2); d[\amp].set(1);
			d
		};
		rads = 6.collect { |i| scene.radiator.synth(outBuses[i], dirs[i][\az], dirs[i][\el], dirs[i][\spread], dirs[i][\amp], scene.attack, scene.radGroup) };
		scene.onExit { this.free };
	}

	step {
		var next = n.collect { |i|
			var l = cells.wrapAt(i - 1), c = cells[i], r = cells.wrapAt(i + 1);
			(rule >> ((l * 4) + (c * 2) + r)) & 1
		};
		var seed = seedFunc.value.wrapExtend(n);
		cells = n.collect { |i| max(next[i], seed[i]) };
		cells.do { |c, i|
			if (c == 1) {
				Synth(\mc_impulse, [\out, outBuses[i % 6], \freq, (root.cpsmidi + scale.wrapAt(i)).midicps, \decay, decay, \gain, 0.3], scene.group, \addToTail);
			};
		};
		scene.report(\automaton, *cells);
	}

	setAmp { |amp|
		dirs.do { |d| d[\amp].set(amp) };
	}

	free {
		rads.do { |r| r.set(\release, 1, \gate, 0) };
		SystemClock.sched(2, { outBuses.do(_.free); dirs.do { |d| d.do(_.free) }; nil });
	}
}

Ecosystem {
	var <scene, <size, <root, <pop, <generationCount = 0, <mutation = 0.1, <targetPeriod = 1.0, <targetRatio = 0.5;

	*new { |scene, size = 12, root = 110|
		^super.new.init(scene, size, root)
	}

	init { |scene_, size_, root_|
		scene = scene_; size = size_; root = root_;
		pop = size.collect { this.spawn(this.randomGenome) };
		scene.onExit { this.free };
	}

	randomGenome {
		^(ratio: rrand(1, 12), period: exprand(0.3, 4.0), decay: exprand(0.1, 2.0), wave: 1.0.rand, az: 1.0.rand)
	}

	spawn { |genome|
		var server = scene.server;
		var out = Bus.audio(server, 1);
		var dirs = (az: Bus.control(server, 1), el: Bus.control(server, 1), spread: Bus.control(server, 1), amp: Bus.control(server, 1));
		var synth, rad;
		dirs[\az].set(genome.az); dirs[\el].set(0.2); dirs[\spread].set(0.4); dirs[\amp].set(1);
		synth = Synth(\mc_agent, [\out, out, \freq, root * genome.ratio / 2, \period, genome.period, \decay, genome.decay,
			\shape, genome.wave, \gain, 0.08], scene.group, \addToTail);
		rad = scene.radiator.synth(out, dirs[\az], dirs[\el], dirs[\spread], dirs[\amp], 1.0, scene.radGroup);
		^(genome: genome, voice: synth, rad: rad, out: out, dirs: dirs, age: 0, fitness: 0)
	}

	kill { |agent|
		agent.voice.set(\gate, 0);
		agent.rad.set(\release, 2, \gate, 0);
		SystemClock.sched(3, { agent.out.free; agent.dirs.do(_.free); nil });
	}

	fitness { |agent|
		var g = agent.genome;
		^(1 - ((g.period - targetPeriod).abs / targetPeriod).min(1)) + (0.5 * (1 - ((g.ratio / 12) - targetRatio).abs))
	}

	mutate { |g|
		^(ratio: (g.ratio + (mutation * 12 * 1.0.rand2)).round.clip(1, 16),
			period: (g.period * (1 + (mutation * 2 * 1.0.rand2))).clip(0.2, 6),
			decay: (g.decay * (1 + (mutation * 1.0.rand2))).clip(0.05, 4),
			wave: (g.wave + (mutation * 1.0.rand2)).clip(0, 1),
			az: (g.az + (mutation * 0.5.rand2)).wrap(0, 1))
	}

	setEnvironment { |period, ratio, mut|
		targetPeriod = period.max(0.2); targetRatio = ratio.clip(0, 1); mutation = mut.clip(0.005, 0.8);
	}

	generation {
		var sorted, nKill;
		pop.do { |a| a.fitness = this.fitness(a); a.age = a.age + 1 };
		sorted = pop.copy.sort { |a, b| a.fitness > b.fitness };
		nKill = (size / 3).asInteger.max(1);
		sorted.copyRange(size - nKill, size - 1).do { |a| this.kill(a) };
		pop = sorted.copyRange(0, size - nKill - 1);
		nKill.do { |i| pop = pop.add(this.spawn(this.mutate(pop[i % pop.size].genome))) };
		generationCount = generationCount + 1;
		scene.report(\ecosystem, generationCount, *pop.collect { |a| [a.genome.ratio, a.genome.period, a.genome.az] }.flat);
	}

	free {
		pop.do { |a| this.kill(a) };
		pop = [];
	}
}
