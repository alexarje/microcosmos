# Hardware spikes

Run these with the hardware switched on. Each answers one question and should take under fifteen minutes.

## 1. Two SiFiBands into the hub

Path A, UDP JSON (deterministic, documented schema). One bridge per band, each on its own port:

    tools/sifibridge --udp-out 127.0.0.1:8841 --no-stdout-data -p
    >>> list ble
    >>> create left
    >>> connect <MAC of left band>
    >>> configure channels off on off on off
    >>> start

Then in another terminal: `.venv/bin/python spikes/sifi_udp_probe.py 8841 20`. Repeat with port 8842 for the right band.
Expected: `emg_armband` near 2000 samples/s and `imu` near 50 samples/s. The hub's default config uses these ports.

Path B, LSL: start the bridge with `--lsl` instead and run `.venv/bin/python spikes/lsl_probe.py 20 --match SiFi`. Note the stream names printed;
put the distinguishing text into `config/config.yaml` as `arm_L: {type: sifi_lsl, match: <text>}`.

## 2. Muse S Athena on Linux

    .venv/bin/OpenMuse find
    .venv/bin/OpenMuse stream --address <MAC>
    .venv/bin/python spikes/lsl_probe.py 20 --match Muse

Expected: `Muse-EEG` at 256 Hz, `Muse-ACCGYRO` at 52 Hz, `Muse-OPTICS` at 64 Hz. If Bluetooth pairing fails on Linux, run OpenMuse on
another machine on the same network; LSL streams cross the network and the hub is unchanged. Alternative: the Mind Monitor app streaming OSC
(a small adapter in the hub would be needed; not written yet).

## 3. Six outputs through PipeWire

Set `config/sc.json`: `"output": "hemisphere"`, `"numOutputs": 6`, and `"device"` to the interface name shown by the script.

    source sc/sc-env.sh && mc_write_sclang_conf sc/sclang_conf.yaml && sclang -l sc/sclang_conf.yaml spikes/sc_6ch.scd

If scsynth cannot open the device, start it through PipeWire's JACK layer: `pw-jack sclang ...`, or set `"device": null` and pick the interface as
the PipeWire default. Fill `config/speaker-hemisphere.json` with the real driver order and angles.
