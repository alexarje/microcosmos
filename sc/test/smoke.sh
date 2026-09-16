#!/usr/bin/env bash
# Full smoke test with a real audio server and the hub replaying a synthetic session. Needs PipeWire/JACK.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
source "$ROOT/sc/sc-env.sh"
CONF="$ROOT/sc/sclang_conf.yaml"
mc_write_sclang_conf "$CONF"
[ -d recordings/synthetic ] || .venv/bin/python -m microcosmos_hub synth recordings/synthetic --duration 60
.venv/bin/python -m microcosmos_hub run --replay recordings/synthetic --no-record --setlist setlists/default.yaml > /tmp/mc_hub.log 2>&1 &
HUB=$!
trap 'kill $HUB 2>/dev/null || true' EXIT
sleep 2
timeout 150 sclang -l "$CONF" sc/test/smoke.scd 2>&1 | grep -E "^(PASS|FAIL)|ERROR|ready"
