// Verifies the real boot-fallback path with a booted server. Not named test_*.scd, so
// sc/test/run.sh does not run it (it needs real audio hardware/JACK and takes ~10-15s).
// Run directly: source sc/sc-env.sh && sclang -l <conf> sc/test/boot_fallback.scd
(
var failed = false;
var assert = { |cond, msg| if (cond) { ("PASS " ++ msg).postln } { ("FAIL " ++ msg).postln; failed = true } };
var root = "MICROCOSMOS_ROOT".getenv;
var s = Server.default;
var hub = NetAddr("127.0.0.1", 57132);
var cfg = "{\"numOutputs\": 6, \"output\": \"hemisphere\", \"device\": \"no-such-device-xyz\", \"geometry\": \"config/speaker-hemisphere.json\", \"masterLevel\": 0.7}".parseJSON;
var blockerPath = "/tmp/mc_test_portblock.py";

// The requested "no-such-device-xyz" device does not, by itself, fail to boot on this
// sandbox's PipeWire/JACK backend: JACK accepts any string as a client name, so a bad
// device alone would boot fine with 6 outputs in hemisphere mode and never exercise the
// fallback. To genuinely test the fallback path end to end, this also occupies the
// server's UDP port for a few seconds so the *first* boot attempt (with the wrong
// device/mode/output count above) really fails, then frees it before the fallback
// retries with the corrected (stereo, 2-output, default device) settings.
File.use(blockerPath, "w", { |f|
	f.write("import socket, sys, time\n");
	f.write("s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n");
	f.write("s.bind(('127.0.0.1', int(sys.argv[1])))\n");
	f.write("time.sleep(9)\n");
});
unixCmd("python3 " ++ blockerPath ++ " " ++ s.addr.port.asString);

SystemClock.sched(0.3, {
	Boot.start(cfg, root, hub, { |srv, radiator, loader, fellBack|
		assert.(fellBack, "boot fell back after the first attempt failed");
		assert.(srv.serverRunning, "server ended up running");
		assert.(radiator.class == Stereo, "fallback radiator is Stereo");
		assert.(radiator.numOutputs == 2, "fallback radiator has 2 outputs");
		if (failed) { 1.exit } { 0.exit };
	}, 10);
	nil;
});

SystemClock.sched(25, {
	"FAIL server never reached ready state within 25 s".postln;
	1.exit;
	nil;
});
)
