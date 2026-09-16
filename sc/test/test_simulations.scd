(
var failed = false, root = "MICROCOSMOS_ROOT".getenv;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
var fb = FeatureBus(Server.default);
var rad = Radiator.load(Server.default, "stereo", root +/+ "config/speaker-hemisphere.json", 0.7);
var scene = Scene(\sim, { });
var chain, auto, eco, before, seedCalls = 0, exited = false, agent, genome;
LayerDefs.define;
scene.enter(rad, nil, 0.01);
chain = PendulumChain(scene, 3, 110);
chain.setForce([5, 0, 0]);
10.do { chain.step(0.05) };
assert.(chain.theta[0].abs > 0.01, "forced pendulum moves");
assert.(chain.theta[1].abs > 0.0, "coupling moves the neighbour");
assert.(chain.strings.size == 3, "one string per pendulum");
auto = Automaton(scene, 8, 110, 55);
auto.seedFunc = { seedCalls = seedCalls + 1; [1, 0, 0, 0, 0, 0, 0, 0] };
before = auto.cells.copy;
auto.step;
assert.(auto.cells[0] == 1, "seed is OR-ed into the cells");
assert.(auto.cells != before, "cells changed after a step");
assert.(seedCalls == 1, "seed function called once per step");
eco = Ecosystem(scene, 6, 110);
assert.(eco.pop.size == 6, "population created");
eco.setEnvironment(1.0, 0.5, 0.2);
eco.generation;
assert.(eco.pop.size == 6, "population size kept after a generation");
assert.(eco.generationCount == 1, "generation counted");

// Event-key collision audit: every genome/agent record key must read back the stored value,
// not nil or a same-named real method result (Event.new.respondsTo(key) confirmed no collision
// for any of these; this exercises the real records produced by the running code).
agent = eco.pop[0];
genome = agent[\genome];
assert.(agent[\voice].class == Synth, "agent record voice key reads back a Synth");
assert.(agent[\rad].class == Synth, "agent record rad key reads back a Synth");
assert.(agent[\out].class == Bus, "agent record out key reads back a Bus");
assert.(agent[\dirs].class == Event, "agent record dirs key reads back an Event");
assert.(agent[\age].isNumber, "agent record age key reads back a number");
assert.(agent[\fitness].isNumber, "agent record fitness key reads back a number");
assert.(genome[\ratio].isNumber, "genome record ratio key reads back a number");
assert.(genome[\period].isNumber, "genome record period key reads back a number");
assert.(genome[\decay].isNumber, "genome record decay key reads back a number");
assert.(genome[\wave].isNumber, "genome record wave key reads back a number (not Object:shape's nil)");
assert.(genome[\az].isNumber, "genome record az key reads back a number");
scene.onExit { exited = true };
scene.exit(0.1);
assert.(exited, "onExit hooks run");
if (failed) { 1.exit } { 0.exit };
)
