// Receives the hub's feature bus and exposes it as server control buses and a language-side cache.
//
// The bus block is allocated once and never moves: a feature keeps the same control bus for the
// whole session, however often the hub's name set changes. Extractors appear as sensors come up,
// so names arrive in waves; reallocating the block would shift the buses under every running
// mc_map synth, and scenes built before a name existed would read the wrong feature (or silence).
FeatureBus {
	classvar <instance;
	classvar <blockSize = 1024;
	var <server, <names, <index, <pos, <values, <block, <zero, <handlers, <ready, <lastT, <missing;
	var nextIndex, warned, recvFunc;

	*new { |server|
		^super.new.init(server)
	}

	init { |srv|
		server = srv ? Server.default;
		names = [];
		index = IdentityDictionary.new;   // feature name -> offset in the block, assigned once
		pos = IdentityDictionary.new;     // feature name -> position in the latest values message
		values = [];
		handlers = IdentityDictionary.new;
		missing = IdentitySet.new;        // asked for via .bus before the hub announced it
		ready = false;
		lastT = 0;
		nextIndex = 0;
		warned = false;
		zero = Bus.control(server, 1);
		block = Bus.control(server, blockSize);
		recvFunc = { |msg, time, addr, port| this.prReceive(msg) };
		thisProcess.addOSCRecvFunc(recvFunc);
		instance = this;
	}

	prReceive { |msg|
		var addr = msg[0];
		case
		{ addr == '/features/names' } { this.prNames(msg[1..]) }
		{ addr == '/features/values' } { this.prValues(msg[1..]) }
		{ handlers[addr].notNil } { handlers[addr].do { |f| f.value(msg[1..]) } };
	}

	prNames { |list|
		var syms = list.collect(_.asSymbol), arrived;
		if (syms == names) { ^this };
		names = syms;
		pos = IdentityDictionary.new;
		names.do { |n, i|
			pos[n] = i;
			if (index[n].isNil) {
				if (nextIndex < blockSize) {
					index[n] = nextIndex;
					nextIndex = nextIndex + 1;
				} {
					if (warned.not) {
						warned = true;
						("FeatureBus: more than " ++ blockSize ++ " feature names; "
							++ n ++ " and any later ones have no bus").warn;
					};
				};
			};
		};
		ready = true;
		// Features that a scene asked for before the hub had them: tell the
		// dependants which ones turned up, so a scene can be rebuilt on them.
		arrived = missing.select { |n| index[n].notNil }.asArray;
		arrived.do { |n| missing.remove(n) };
		this.changed(\names, arrived);
	}

	prValues { |list|
		var pairs = [];
		if (ready.not) { ^this };
		lastT = list[0];
		values = list[1..];
		if (values.size == names.size and: { server.serverRunning }) {
			names.do { |n, i|
				var b = index[n];
				if (b.notNil) { pairs = pairs.add(block.index + b).add(values[i]) };
			};
			// Index/value pairs, never c_setn: the block is shared and each
			// feature sits at its own fixed offset, not at its position here.
			pairs.clump(256).do { |c| server.sendMsg(\c_set, *c) };
		};
	}

	bus { |name|
		var n = name.asSymbol, i = index[n];
		if (i.isNil) {
			missing.add(n);
			("FeatureBus: unknown feature " ++ name ++ ", using zero until the hub announces it").warn;
			^zero
		};
		^Bus(\control, block.index + i, 1, server)
	}

	value { |name|
		var i = pos[name.asSymbol];
		^if (i.isNil or: { values.size <= i }) { 0.0 } { values[i] }
	}

	onEvent { |address, func|
		var a = address.asSymbol;
		handlers[a] = handlers[a].add(func);
	}

	clearEvents {
		handlers = IdentityDictionary.new;
	}

	free {
		thisProcess.removeOSCRecvFunc(recvFunc);
		if (block.notNil) { block.free };
		zero.free;
		if (instance == this) { instance = nil };
	}
}
