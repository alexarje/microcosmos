import json, socket, time
import numpy as np
import pylsl
from microcosmos_hub.sensors.sifi import SifiUdpSensor, SifiLslSensor

def test_udp_sensor_parses_emg_and_imu_packets():
    got = []
    s = SifiUdpSensor("arm_L", port=0)
    s.start(got.append)
    port = s.port
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    emg = {"packet_type": "emg_armband", "sample_rate": 2000.0, "timestamps": [0, 1, 2],
           "data": {f"emg{7-i}": [0.1 * i] * 3 for i in range(8)}}
    imu = {"packet_type": "imu", "sample_rate": 50.0, "timestamps": [0],
           "data": {"ax": [0.0], "ay": [0.0], "az": [1.0], "qw": [1.0], "qx": [0.0], "qy": [0.0], "qz": [0.0]}}
    sock.sendto((json.dumps(emg) + "\n").encode(), ("127.0.0.1", port))
    sock.sendto(json.dumps(imu).encode(), ("127.0.0.1", port))
    sock.sendto(json.dumps({"packet_type": "status", "data": {}}).encode(), ("127.0.0.1", port))
    time.sleep(0.3)
    sock.close()
    s.stop()
    streams = {g.stream: g for g in got}
    assert set(streams) == {"emg", "imu"}
    assert streams["emg"].data.shape == (3, 8)
    assert abs(streams["emg"].data[0, 7] - 0.0) < 1e-9 and abs(streams["emg"].data[0, 0] - 0.7) < 1e-9
    assert streams["imu"].data.shape == (1, 7) and streams["imu"].data[0, 0] == 1.0 and streams["imu"].data[0, 6] == 1.0
    assert s.alive

def test_lsl_sensor_receives_matching_outlet():
    info = pylsl.StreamInfo("SiFiBand-EMG (TEST1)", "EMG", 8, 2000, pylsl.cf_float32, "test_sifi_emg")
    out = pylsl.StreamOutlet(info)
    got = []
    s = SifiLslSensor("arm_L", match="TEST1")
    s.start(got.append)
    t0 = time.monotonic()
    while not got and time.monotonic() - t0 < 5:
        out.push_chunk(np.random.rand(20, 8).astype(np.float32).tolist())
        time.sleep(0.05)
    s.stop()
    assert got and got[0].stream == "emg" and got[0].data.shape[1] == 8

def test_udp_sensor_recovers_from_malformed_datagram():
    got = []
    s = SifiUdpSensor("arm_L", port=0)
    s.start(got.append)
    port = s.port
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.sendto(b"{not valid json!!!", ("127.0.0.1", port))
    emg = {"packet_type": "emg_armband", "sample_rate": 2000.0, "timestamps": [0],
           "data": {f"emg{i}": [float(i)] for i in range(8)}}
    sock.sendto(json.dumps(emg).encode(), ("127.0.0.1", port))
    time.sleep(0.3)
    sock.close()
    s.stop()
    assert len(got) == 1
    assert got[0].stream == "emg" and got[0].data.shape == (1, 8)
    assert list(got[0].data[0]) == [float(i) for i in range(8)]

def test_lsl_sensor_reorders_channels_by_label():
    info = pylsl.StreamInfo("SiFiBand-EMG (PERM1)", "EMG", 8, 2000, pylsl.cf_float32, "test_sifi_perm")
    chans = info.desc().append_child("channels")
    for i in range(8):
        ch = chans.append_child("channel")
        # physical channel i carries label emg{7-i}: reversed order
        ch.append_child_value("label", f"emg{7 - i}")
    out = pylsl.StreamOutlet(info)
    got = []
    s = SifiLslSensor("arm_L", match="PERM1")
    s.start(got.append)
    t0 = time.monotonic()
    row = list(range(8))
    while not got and time.monotonic() - t0 < 8:
        out.push_chunk([row])
        time.sleep(0.05)
    s.stop()
    assert got and got[0].stream == "emg"
    # emitted columns follow emg0..emg7 (expected order), so they come out
    # as the reverse of the physical-channel values we pushed (0..7)
    assert list(got[0].data[0]) == [7.0, 6.0, 5.0, 4.0, 3.0, 2.0, 1.0, 0.0]

def test_lsl_sensor_drops_a_silent_inlet_and_rediscovers():
    """A bridge that stops sending (or is restarted) must not leave the sensor
    bound to a dead inlet for the rest of the session."""
    info = pylsl.StreamInfo("SiFiBand-EMG (QUIET1)", "EMG", 8, 2000, pylsl.cf_float32, "test_sifi_quiet_a")
    out = pylsl.StreamOutlet(info)
    got = []
    s = SifiLslSensor("arm_L", match="QUIET1")
    s.start(got.append)
    try:
        t0 = time.monotonic()
        while not got and time.monotonic() - t0 < 8:
            out.push_chunk(np.random.rand(10, 8).astype(np.float32).tolist())
            time.sleep(0.05)
        assert got, "sensor never received from the first outlet"
        assert s.inlet_streams == ["emg"]

        got.clear()                      # the outlet goes quiet but stays up
        t0 = time.monotonic()
        while s.inlet_streams and time.monotonic() - t0 < 8:
            time.sleep(0.1)
        assert s.inlet_streams == [], "silent inlet was never dropped"
        assert not got

        # a replacement bridge appears under the same stream name
        info2 = pylsl.StreamInfo("SiFiBand-EMG (QUIET1)", "EMG", 8, 2000, pylsl.cf_float32, "test_sifi_quiet_b")
        out2 = pylsl.StreamOutlet(info2)
        t0 = time.monotonic()
        while not got and time.monotonic() - t0 < 12:
            out2.push_chunk(np.random.rand(10, 8).astype(np.float32).tolist())
            time.sleep(0.05)
        assert got and got[0].stream == "emg", "sensor did not resume after re-discovery"
    finally:
        s.stop()


def test_pretty_printed_datagram_is_one_packet():
    """sifibridge -p sends an object over many lines; a line holding a bare number must not kill the reader."""
    import socket as _socket
    from microcosmos_hub.sensors.sifi import SifiUdpSensor
    got = []
    sensor = SifiUdpSensor("arm_L", 0)
    sensor.start(got.append)
    pkt = {"packet_type": "emg_armband", "sample_rate": 2000, "data": {f"emg{i}": [0.1, 0.2] for i in range(8)}}
    out = _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM)
    out.sendto(json.dumps(pkt, indent=2).encode(), ("127.0.0.1", sensor.port))
    out.sendto(b"0.5\n[1, 2]\n", ("127.0.0.1", sensor.port))
    out.sendto(json.dumps(pkt).encode() + b"\n", ("127.0.0.1", sensor.port))
    time.sleep(0.5)
    alive = sensor._thread.is_alive()
    sensor.stop()
    assert alive
    assert len(got) == 2 and got[0].data.shape == (2, 8)


def test_lost_samples_are_dropped_and_do_not_silence_the_arm():
    """The bridge fills lost samples with null; the rows must go, and the envelope must stay finite."""
    import numpy as np
    from microcosmos_hub.sensors.sifi import packet_to_sample
    from microcosmos_hub.features.emg import EmgFeatures
    data = {f"emg{i}": [1e-5, None, -2e-5, 3e-5] for i in range(8)}
    s = packet_to_sample("arm_L", {"packet_type": "emg_armband", "sample_rate": 1600, "data": data}, 0.0)
    assert s.data.shape == (3, 8) and np.isfinite(s.data).all()
    f = EmgFeatures("L", fs=1600)
    rng = np.random.default_rng(1)
    bad = rng.normal(0, 1e-4, (400, 8)); bad[100:110] = np.nan
    f.push(bad, 0.0)
    f.push(rng.normal(0, 1e-4, (800, 8)), 0.5)
    frame = f.frame(1.0)
    assert np.isfinite(list(frame.values())).all()
    assert frame["/arm/L/emg/env/0"] > 0.05      # volts in, a visible meter out, with no calibration
