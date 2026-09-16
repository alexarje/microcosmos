# microcosmos

A performance environment for human micromotion: one performer standing still, body-worn and room sensors, a set list of scenes rendered on
stereo or a six-driver hemispherical speaker.

Design: `docs/superpowers/specs/2026-09-15-microcosmos-design.md`. Plan: `docs/superpowers/plans/2026-09-15-microcosmos-core.md`.

## Setup

    sudo apt install supercollider sc3-plugins      # sound engine
    python3 -m venv --system-site-packages .venv
    .venv/bin/pip install -e . "https://github.com/DominiqueMakowski/OpenMuse/zipball/main"

The SiFi bridge binary lives in `tools/sifibridge` (download from https://github.com/SiFiLabs/sifi-bridge-pub/releases).

## Run

Terminal 1, sound engine: `sc/run.sh`
Terminal 2, hub with live sensors: `.venv/bin/python -m microcosmos_hub run`
Control page: http://localhost:8765/

Without hardware: `.venv/bin/python -m microcosmos_hub synth recordings/synthetic --duration 120` then
`.venv/bin/python -m microcosmos_hub run --replay recordings/synthetic --no-record`.

Calibrate from the control page or start with `--calibrate`: 30 s rest (stand still), 10 s gentle deliberate swaying, 5 s maximal clench
per arm, then 10 s of the two-arm trigger clench performed three times. Rest sets the floor, every other phase sets the ceiling -- the
swaying phase is what gives the quantity-of-motion and camera features a real scale. The newest file in `calibration/` is loaded
automatically.

The control page takes key presses while it has focus: right arrow, page down or `n` for the next scene, left arrow, page up or `p` for the
previous one, and space to pause. A USB pedal that sends page down and page up therefore works as a scene pedal; click the page once so it
has keyboard focus.

## First morning

A checklist for the first session with the bands on, in order.

1. Start the sound engine first (`sc/run.sh`), then the hub (`.venv/bin/python -m microcosmos_hub run`). The hub reloads the current scene
   when SuperCollider's heartbeat comes back, so restarting the engine mid-session is safe, but starting it first saves a scene reload.
2. Open the control page and check the sensor chips are green. The page binds to 0.0.0.0, so it is reachable from anywhere on the LAN --
   fine at home, worth knowing in a venue.
3. Units check, before calibrating anything: with the bands on, load the sandbox scene and watch the EMG meters. They should sit well below
   1.0 at rest and move when you clench. Meters pinned at 1.0 or dead at 0.0 mean the scale is wrong, not the body.
4. Run the calibration once, from an empty `calibration/` directory. Follow the phases on the page: stand still, sway gently, clench each
   arm, then the two-arm trigger clench three times.
5. Check the trigger meter needs both arms: clench one arm hard and it should not move; clench both and it fills in two seconds.
6. For the hemisphere, set `device` and `"output": "hemisphere"` in `config/sc.json`, using the device name that `spikes/sc_6ch.scd` prints,
   and fill `config/speaker-hemisphere.json` with the real driver order and angles.

## Structure

- `hub/` Python sensor hub: sensors, features, calibration, set list, control page, session logs.
- `sc/` SuperCollider: `microcosmos.scd` boot, `lib/` classes, `scenes/` one file per scene.
- `config/` hub config, SC config, speaker geometry. `setlists/` set lists. `recordings/` session logs (ignored by git).
- `spikes/` hardware checks to run with the devices on.

## Tests

    .venv/bin/python -m pytest -q      # hub
    sc/test/run.sh                     # SuperCollider, language side, no audio server
    sc/test/boot_fallback.scd          # manual check of the real device/output-count fallback on a booted server
    sc/test/smoke.sh                   # full run with a real audio server and the hub replaying a synthetic session

## SuperCollider without root

`sc/sc-env.sh` makes `sclang`/`scsynth` available without a system install or root access. Source it (`source sc/sc-env.sh`) before
running any SC script by hand; `sc/run.sh`, `sc/test/run.sh` and `sc/test/smoke.sh` already do this. It prefers a system SuperCollider
install when one is on `PATH`, and otherwise falls back to a local unpacked copy under `tools/sc/`, adding it to `PATH`,
`LD_LIBRARY_PATH` and `SC_PLUGIN_PATH`. It also exports `MICROCOSMOS_ROOT`, `QT_QPA_PLATFORM=offscreen` (headless GUI backend for
sclang's Qt), and a `mc_write_sclang_conf` shell function that writes an `sclang_conf.yaml` including `sc/lib` plus whatever local
class-library paths are in use.

`tools/sc/` holds that local, non-root SuperCollider build, assembled by downloading `.deb` packages and unpacking them with `dpkg -x`
(no install, no root) rather than installing them system-wide:

- Ubuntu packages `supercollider-common`, `supercollider-language`, `supercollider-server`, `libscsynth1t64`, `sc3-plugins-server`,
  `sc3-plugins-language`, `pipewire-jack` and `libstk-4.6.2`, fetched with `apt-get download`.
- A handful of Qt/media libraries sclang links against that are not on Ubuntu's minimal image: `libqt5webenginewidgets5`,
  `libqt5webenginecore5`, `libicu72`, `libjpeg62-turbo`, `libvpx7`, `libre2-9`, fetched from Debian bookworm at deb.debian.org (Ubuntu's
  own repos don't carry these versions).
- `tools/sc/plugins-scsynth/` is a directory of symlinks into the unpacked plugin tree, one per plugin except the `*_supernova.so`
  variants (scsynth, not supernova, is what's run here) and the `Stk*` UGens (their `libstk` dependency is unpacked but not always
  resolvable at the plugin's expected path). `SC_PLUGIN_PATH` points at this directory so scsynth only loads the plugins that work.

## Feature bus

The hub sends `/features/names` and `/features/values` at 50 Hz to port 57120, events as their own addresses, and `/scene/*` commands.
Addresses are listed in the spec, section 5. SuperCollider answers with `/sc/heartbeat` and `/state/*` on 57130.

## Adding a scene

Create `sc/scenes/<name>.scd` returning `Scene(\name, { |scene| ... })`, add it to a set list in `setlists/`, and restart nothing: the loader
reads the file each time the scene is loaded.

## Not yet done

Camera pose landmarks, the projected visuals, the Mind Monitor OSC fallback, the hardware spikes in `spikes/README.md`, and calibration
of real EMG/IMU scales (the thresholds shipped here were all set on synthetic data, not a real body). Also missing, from the spec's
feature list and layer list:

- `/arm/<side>/imu/quat`: the quaternion is read from the band but not published; only tilt, heading and QoM are.
- `/hub/scene/name`, `/hub/scene/index` and `/hub/scene/elapsed`: only `/hub/scene/progress` reaches the feature bus. The rest is on the
  control page's WebSocket state.
- `/body/still_time` is published in raw seconds, not also normalised over 0 to 300 s as the spec asks.
- The `MassSpring` layer of spec section 7. `PendulumChain` covers the physical-system paradigm for now.
- The IMU spike threshold is set on synthetic data; it needs a pass on real accelerometer units before it can be trusted.
