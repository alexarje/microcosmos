#!/usr/bin/env bash
# Connect the two SiFi armbands and stream them to the hub, one bridge per band.
#
#   bin/bands.sh                 both bands, addresses from config/bands.local
#   bin/bands.sh left            the left band only (or: right)
#   bin/bands.sh LEFT_MAC RIGHT_MAC
#
# config/bands.local is not in the repository (the repository is public); it holds two lines:
#   LEFT=<Bluetooth address of the left band>
#   RIGHT=<Bluetooth address of the right band>
# The left band streams to UDP port 8841 and the right to 8842, as config/config.yaml expects.
# Each bridge logs to logs/band-<side>.log. Ctrl-C stops both bridges and disconnects the bands.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
BRIDGE=tools/sifibridge
[ -x "$BRIDGE" ] || { echo "tools/sifibridge is missing; see the Setup page of the wiki" >&2; exit 1; }
LEFT="" RIGHT=""
[ -f config/bands.local ] && . config/bands.local
WHICH="both"
case "${1:-}" in
  left|right) WHICH="$1" ;;
  "") ;;
  *) LEFT="$1"; RIGHT="${2:-}" ;;
esac
mkdir -p logs
start_band() {   # side, address, port
  local side="$1" mac="$2" port="$3"
  if [ -z "$mac" ]; then echo "no address for the $side band (config/bands.local or an argument)" >&2; return 1; fi
  echo "$side band $mac -> UDP $port, log logs/band-$side.log"
  (
    printf 'connect %s\n' "$mac"
    sleep 4
    printf 'configure sensors --ecg off --emg on --eda off --imu on --ppg off\n'
    sleep 1
    printf 'start\n'
    exec sleep infinity          # keeps the bridge's input open, so it keeps running
  ) | "$BRIDGE" --udp-out "127.0.0.1:$port" --no-stdout-data >>"logs/band-$side.log" 2>&1 &
}
stop_all() {   # the bridges and their input feeders are in this script's process group
  trap - INT TERM EXIT
  echo; echo "stopping the bridges"
  kill 0 2>/dev/null || true
}
trap stop_all INT TERM EXIT
[ "$WHICH" = right ] || start_band left "$LEFT" 8841
[ "$WHICH" = left ]  || start_band right "$RIGHT" 8842
echo "running; Ctrl-C to stop. Check the meters on the control page, or: .venv/bin/python spikes/sifi_udp_probe.py 8841 5"
wait
