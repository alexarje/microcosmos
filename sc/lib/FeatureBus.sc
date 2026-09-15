// Receives the hub's feature bus and exposes it as server control buses and a language-side cache.
FeatureBus {
	classvar <instance;
	var <server, <names, <index, <values, <block, <zero, <handlers, <ready, <lastT, recvFunc;

	*new { |server|
		^super.new.init(server)
	}

	init { |srv|
		server = srv ? Server.default;
		names = [];
		index = IdentityDictionary.new;
		values = [];
		handlers = IdentityDictionary.new;
		ready = false;
		lastT = 0;
		zero = Bus.control(server, 1);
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
		var syms = list.collect(_.asSymbol);
		if (syms != names) {
			names = syms;
			index = IdentityDictionary.new;
			names.do { |n, i| index[n] = i };
			if (block.notNil) { block.free };
			block = Bus.control(server, max(names.size, 1));
			ready = true;
			this.changed(\names);
		};
	}

	prValues { |list|
		if (ready.not) { ^this };
		lastT = list[0];
		values = list[1..];
		if (values.size == names.size and: { server.serverRunning }) {
			server.sendMsg(\c_setn, block.index, values.size, *values);
		};
	}

	bus { |name|
		var i = index[name.asSymbol];
		if (i.isNil) {
			("FeatureBus: unknown feature " ++ name ++ ", using zero").warn;
			^zero
		};
		^Bus(\control, block.index + i, 1, server)
	}

	value { |name|
		var i = index[name.asSymbol];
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
