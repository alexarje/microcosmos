# Microcosmos: a performance environment for human micromotion

Design spec, 2026-09-15. Status: approved in conversation, awaiting written review.

## 1. Purpose

A real-time system for one performer standing still. Body-worn and room-based sensors feed a
set of sound layers that make the micromotion of standstill audible, and later visible, in an
artistic setting. The system must be intuitive to rehearse with and complex in what it can do:
both direct control (a muscle twitch is heard at once) and indirect control (brain state or
heart rate shift a sound world over minutes). It must sound good, be multilayered, and work
with any subset of the sensors.

Vocabulary follows *Sound Actions* (MIT Press, 2022) and the *Still Standing* manuscript:
inverse sonic microinteraction, excitation and resonance, states and actions, micro and macro,
and the Sonic Cube's distinction between sonification and musification.

## 2. Decisions taken

| Question | Decision |
|---|---|
| Sound engine | SuperCollider (sclang + scsynth) for sound; Python hub for sensing |
| Performance structure | Named scenes stepped through from a set list |
| Scene advance | Timer per scene, plus a pedal or clicker, plus a deliberate bodily trigger |
| Speaker | One hemispherical enclosure with six drivers near the performer, or stereo |
| Audio interface | The user's existing USB interface with six or more outputs (model to be supplied) |
| Visuals | Designed now, built after the sound works |
| Sound material | Synthesis only. Physical models, evolutionary systems, emergence from simple rules. Sample playback is optional and not in the first version |
| Timeline | A minimal performable version within about a month |

## 3. Sensors

| Device | Data | Rate | Path into the hub |
|---|---|---|---|
| SiFiBand, left and right arm | 8-channel EMG, IMU (quaternion, acceleration) | EMG 2000 Hz, IMU 50 Hz | `sifibridge --lsl`, one bridge per band. Fallback: bridge UDP JSON |
| Muse S Athena | 4-channel EEG, fNIRS, accelerometer and gyro, PPG | EEG 256 Hz, fNIRS 64 Hz, IMU 52 Hz, PPG 64 Hz | OpenMuse `stream` publishing LSL. Fallback: OpenMuse on another machine sending LSL over the network, or Mind Monitor sending OSC |
| Webcam | Frame difference, pose landmarks | 30 Hz | OpenCV and MediaPipe in the hub |
| Microphone | Level, onsets, breath envelope | audio rate, features at 50 Hz | sounddevice in the hub |
| Replay | Any logged session | as recorded | Hub reads its own log format |

The hub treats each device as a plugin with the same interface: `start()`, `stop()`,
`alive` and a callback delivering timestamped samples. A device that is absent or dies leaves its
features at rest; nothing else changes.

## 4. Architecture

Five local processes:

| Process | Responsibility |
|---|---|
| `sifibridge` x2 | Bluetooth to the armbands; EMG and IMU as LSL outlets |
| `OpenMuse stream` | Bluetooth to the Athena; EEG, fNIRS, IMU and PPG as LSL outlets |
| microcosmos hub (Python) | Reads LSL, webcam and microphone. Computes features, calibrates, broadcasts the feature bus over OSC, runs the set list, serves the control page and the visuals page, logs sessions |
| sclang + scsynth | Receives the feature bus, runs the active scene, renders to stereo or six drivers, reports simulation state back to the hub |
| Browser | Control page (laptop) and visuals page (projector), fed by the hub over WebSocket |

The hub never knows what a scene sounds like. SuperCollider never knows what a sensor is. The
only contract between them is the feature bus (Section 5) and the scene commands (Section 8).

Ports and addresses (defaults, configurable in `config/config.yaml` and `config/sc.json`): feature bus OSC to
SuperCollider on UDP 57120; scene state and simulation state from SuperCollider to the hub on
UDP 57130; control and visuals WebSocket on localhost 8765.

Repository layout:

```
microcosmos/
  hub/                    Python package `microcosmos_hub`
    sensors/              sifi.py, muse.py, camera.py, mic.py, replay.py
    features/             emg.py, imu.py, eeg.py, fnirs.py, ppg.py, fusion.py
    bus.py                OSC broadcaster and feature registry
    calibration.py        guided routine and YAML persistence
    setlist.py            scene runner, triggers, progress
    logging.py            session log writer and reader
    control/              web page, WebSocket server
  sc/
    sclang_conf.yaml      include path for sc/lib
    microcosmos.scd       boot: server options, output mode, FeatureBus, scene loader
    lib/                  FeatureBus.sc, Layer.sc and subclasses, Scene.sc, Hemisphere.sc, Stereo.sc
    scenes/               one .scd per scene
  visuals/                browser page and one module per visual mode (built later)
  setlists/               YAML set lists
  calibration/            YAML per session
  recordings/             session logs (git-ignored)
  config/
    config.yaml           hub: ports, sensors, directories
    sc.json               SuperCollider: device, output mode, channel count, master level
    speaker-hemisphere.json  per-driver azimuth, elevation, trim (JSON so sclang can read it)
  docs/superpowers/specs/ this document
```

## 5. The feature bus

The hub sends, at 50 Hz, one `/features/values` message (timestamp followed by every continuous
feature in a fixed order) and, on start, on any change of the feature set, and every 5 s, a
`/features/names` message listing the addresses in that order. Discrete events are sent as their
own address with the timestamp as the first argument. All continuous features are normalised to
0 to 1 against the session calibration. Scenes never see raw units. On the SuperCollider side the
values land in one contiguous block of control buses, one per address.

### 5.1 Three cross-cutting constructs

**Time-scale ladder.** Every motion and tension feature is published at three integration
windows: `fast` (about 100 ms), `mid` (about 2 s), `slow` (about 30 s). Fast is direct control,
slow is indirect. A scene picks its rung.

**Body clocks.** Heart beat from PPG and breath from the head IMU or microphone become a phase
signal (0 to 1, wrapping) and a beat event. Scenes can be clocked by the body.

**Stillness state.** A fused quantity of motion across all present motion sensors, band-limited
0.2 to 5 Hz following the micromotion package, with a hysteresis threshold producing a stillness
flag and a seconds-still counter. This is the inverse microinteraction primitive.

### 5.2 Namespaces

Addresses use `/` separators; the SuperCollider side maps them to bus names with `_`.

Arms, `/arm/L/...` and `/arm/R/...`:
- `emg/env/0..7` rectified, low-passed (about 10 Hz) envelopes, calibrated rest to max
- `emg/total` sum of envelopes; `emg/centroid` circular centroid over the eight channels, 0 to 1
- `emg/onset` event with channel index and magnitude
- `imu/quat` four values; `imu/tilt` pitch and roll; `imu/heading`
- `imu/qom/{fast,mid,slow}` band-limited speed derived from acceleration
- `imu/spike` event for a short postural adjustment

Between arms, `/arms/...`: `asym` (left minus right total tension, centred at 0.5), `coherence`
(windowed correlation of the two mid QoM streams, mapped to 0 to 1).

Head, `/head/...`:
- `imu/qom/{fast,mid,slow}`, `imu/tilt`, `imu/yaw`
- `eeg/band/{delta,theta,alpha,beta,gamma}/{L,R}` relative power; `eeg/alpha_asym`;
  `eeg/quality` 0 to 1
- `fnirs/hbo`, `fnirs/hbr` normalised against a running baseline
- `ppg/hr` normalised heart rate; `ppg/beat` event; `ppg/hrv`; `ppg/phase`

Camera, `/cam/...`: `qom/{fast,mid,slow}` from frame difference; `motion/x`, `motion/y` (centroid
of the difference image). Pose landmarks (`pose/head/{x,y}`, `pose/shoulders/{x,y,width}`,
`pose/sway`) are planned for a later version once a MediaPipe pose model is bundled.

Microphone, `/mic/...`: `level`, `onset` event, `breath` slow envelope, `breath/phase`.

Body, `/body/...`: `qom/{fast,mid,slow}` fused; `still` flag; `still_time` seconds, also
published normalised over 0 to 300 s; `state` one of still, swaying, adjusting, tense;
`state/change` event.

Hub, `/hub/...`: `alive/<sensor>` 0 or 1; `scene/name`, `scene/index`, `scene/progress`
0 to 1, `scene/elapsed` seconds.

### 5.3 Calibration

A guided routine on the control page: thirty seconds of rest, a maximal clench per arm, and
the deliberate trigger action performed three times. It writes `calibration/<date>.yaml` with
rest and max values per feature and the trigger threshold. EEG, fNIRS and heart rate calibrate
continuously against a running baseline because their absolute levels drift.

### 5.4 Logging and replay

The hub writes every session as one file: all raw samples per sensor with LSL timestamps, the
50 Hz feature frames, events, calibration in force, and scene changes. The replay sensor plays
a log back on the same clock so that a scene can be developed and tested without wearing
anything. A performance can be replayed exactly.

## 6. Interaction paradigms

Nine paradigms. Each scene combines two or three.

1. **Transparent sonification.** One feature to one obvious sound dimension. Always available as
   a reference layer.
2. **Inverse microinteraction.** Sound appears with stillness and vanishes with motion, via the
   stillness flag and seconds-still counter. Longer stillness unlocks deeper layers.
3. **Excitation and resonance.** Body events (muscle onset, heartbeat, breath onset, microphone
   onset) excite physical models. Continuous features shape the resonator: tension sets damping
   and stiffness, arm tilt sets strike position, sway detunes. Silence between events.
4. **States and transitions.** The body state from the bus selects a sound world; a transition
   is an audible event. Involuntary events (postural adjustment, swallow, seen as spikes) can be
   the only triggers in a scene.
5. **The body as a physical system.** Sway is the force on a simulated structure (coupled
   pendulums, a mass-spring network) with inertia and its own resonances. The structure's state
   is what sounds. Indirect control with physical logic.
6. **Ecosystem.** A population of sonic agents with small genomes (frequency ratio, rhythm
   period, envelope, radiation direction). Fitness is the agent's fit to the slow features.
   Stillness makes a stable environment and the population converges; motion perturbs it and
   diversity returns.
7. **Emergence from simple rules.** A one-dimensional cellular automaton whose eight cells are
   one arm's EMG channels, clocked by breath or heart; each live cell fires an impulse into a
   resonator on one driver. Flocking where agents are partials and the two arms are attractors.
8. **Biofeedback loop.** Sound that feeds back on physiology: a pulse slightly slower than the
   heart, a drone whose calmness follows alpha power. Requires the Muse.
9. **Memory and the ghost.** The hub replays earlier micromotion (the previous scene or a logged
   standstill) as a second body on the bus, under `/ghost/...` mirroring `/body/...` and
   `/arm/...`. Coherence between then and now is a feature.

**Spatial rule.** The hemisphere is the performer's resonating body. Body orientation (head yaw)
sets radiation direction, tension sets spread from focused to omnidirectional, the left arm
speaks through the left drivers. Stereo receives a downmix of the same directions.

## 7. Sound engine (SuperCollider)

Boot file `sc/microcosmos.scd`: server options with the configured device and channel count,
JACK through PipeWire, class library from `sc/lib` via `sclang_conf.yaml`, output mode from
`config/sc.json`, FeatureBus opened, scene loader listening for scene commands, heartbeat to the
hub every second.

**FeatureBus.** Every feature address gets a server-side control bus on first appearance, so a
synth reads a feature as a bus input. The language keeps the latest values for logic at 20 Hz.
Events dispatch to handlers registered by the active scene.

**Layer.** One synth definition plus a mapping function naming which buses feed which
parameters, at which rung of the ladder, with which polarity and curve. Subclasses, one per
paradigm: `PartialBank`, `ModalBody`, `WaveguideString`, `PendulumChain`, `MassSpring`,
`Ecosystem`, `Automaton`, `Ghost`. Each writes to a radiation bus with direction and spread.

**Scene.** A file in `sc/scenes/` that instantiates layers, registers event handlers, and
defines `enter`, `exit` (with crossfade) and an `update` called with the hub's progress value.
Scenes report simulation state to the hub on `/state/...` at 20 Hz for the visuals.

**Physical models.** SuperCollider's Karplus-Strong (`Pluck`), modal banks (`Klank`,
`DynKlank`), `Spring`, `Ball`, `TBall`; membrane and digital-waveguide plucked and bowed models
from sc3-plugins. Pendulum and mass-spring simulations run in the language at 20 Hz and drive
modal frequencies and excitation. Faust models may be added later.

**Output stage.** `Hemisphere` encodes each radiation bus onto six drivers from a geometry file
(`config/speaker-hemisphere.json`: per-driver azimuth, elevation, trim), using gains from the
cosine of the angle between the radiation direction and the driver axis, widened by spread,
followed by a master limiter. `Stereo` implements the same interface as a panner. Switching is
one setting. If the configured device is absent, the boot file falls back to stereo on the
built-in output and reports it.

## 8. Sequencing and control

**Set list.** `setlists/<name>.yaml`: an ordered list of scenes with `duration`, `crossfade`,
`requires` (sensors), `trigger_allowed`, `visual`. The hub runs it and sends
`/scene/load <name>`, `/scene/exit <crossfade>`, and `/hub/scene/progress`.

**Advancing.** Timer per scene; pedal or clicker delivering key presses (next, previous,
pause); bodily trigger: both-arm clench above the calibrated threshold, held two seconds and
released, locked out during the first twenty seconds of a scene and during calibration. All
three are combinable per set list.

**Control page.** Sensor liveness, feature meters, set list with elapsed and remaining time,
next and previous, calibration routine, record, replay, trigger meter. Not needed during a
performance.

**Failure handling.** A silent sensor is marked dead within one second and its features glide
to rest over two seconds. A missing SuperCollider heartbeat raises a warning on the page. Audio
device fallback to stereo. Everything logged with timestamps.

## 9. Visuals (designed now, built in week 5)

A browser page fullscreen on the projector, fed by the hub with the feature bus at 30 Hz and the
`/state/...` messages. Rule: the screen shows the state the sound is made from, never a
decoration. Slow, dark, mostly monochrome.

One mode per paradigm, selected by the scene's `visual` field: `trace` (sway path drawn over
the scene), `spectrum` (partials as breathing rings), `physical` (pendulum chain or mass-spring
rendered), `population` (agents placed by genome), `automaton` (cell rows scrolling), `dark`
(slow colour shift or nothing).

## 10. First scene set

| Scene | Paradigms | Sensors | Sound |
|---|---|---|---|
| Sandbox | 1 | any | Every feature to a plain sonification; for calibration and learning |
| Tension Spectrum | 1, 2 | arms | Sixteen sine partials over two fundamentals tuned to beat, amplitudes from EMG envelopes, gated by stillness. Port of Stillness Under Tension |
| Struck Body | 3, 4 | arms, mic | Modal bells and plates struck by muscle onsets, breath and voice; tension damps them |
| Pendulum | 5, 2 | arms, cam | Sway drives coupled pendulums sonified as waveguide strings; rings on after motion stops |
| Automaton | 7, 3 | arms, mic | EMG rows seed a cellular automaton clocked by breath, firing impulses through tuned resonators across the six drivers |
| Ecosystem | 6 | arms, head if present | Evolving oscillator population fed by the slow features |
| Ghost | 9, 1 | arms plus a log | Logged micromotion as a second body; coherence as a feature |
| Slow Tide (Muse) | 8, 2 | head | Drone morphing with alpha power and fNIRS; pulse slightly slower than the heart |

## 11. Testing

- Feature extraction: unit tests on synthetic signals with known answers, as in the micromotion
  package. EMG envelope, band-limited QoM, stillness hysteresis, onset and spike detection, body
  clocks.
- Bodily trigger: tests against logged false positives (postural adjustment, single-arm clench).
- Bus: a test that every declared feature appears in a frame and is within 0 to 1.
- Scenes: replay-based smoke test rendering each scene offline against a logged session, no
  audio hardware.
- Output stage: gains for known directions on the geometry file; stereo and hemisphere produce
  equal loudness for a centred source.
- Integration: hub and SuperCollider started together with the replay sensor, set list advances
  on timer, scene commands observed.

## 12. Plan

Three spikes in the first three days:

1. Two SiFiBands into the hub over LSL on Linux; measure packet rate and latency.
2. OpenMuse on Linux over the Intel AX211 adapter. Fallbacks in Section 3.
3. SuperCollider driving the six-output interface through PipeWire. Needs the interface model
   and driver geometry from the user.

| Week | Deliverable |
|---|---|
| 1 | Spikes. Hub skeleton with replay, feature bus, logging. SuperCollider boot, FeatureBus, stereo output. Sandbox scene |
| 2 | Full armband features with calibration. Control page. Tension Spectrum and Struck Body. First rehearsal on stereo |
| 3 | Hemisphere output stage. Set list runner with timer, pedal and bodily trigger. Pendulum and Automaton |
| 4 | Ecosystem and Ghost. Muse features and Slow Tide if spike 2 passed. Full run-through on the hemisphere |
| 5 | Visuals against the finished bus |

Needed from the user: the two bands and the Muse for the spikes; the interface model and the
hemisphere driver geometry; a pedal or clicker if available; about an hour wearing the bands
for the first calibration and logged session.

## 13. Out of scope for the first version

Sample-based layers, Faust models, IMPSY-style prediction, multi-performer use, network
distribution across machines (except as a Muse fallback), and any visual mode beyond the six
listed.
