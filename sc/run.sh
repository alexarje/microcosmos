#!/usr/bin/env bash
# Starts the Microcosmos sound engine. Usage: sc/run.sh
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CONF="$ROOT/sc/sclang_conf.yaml"
source "$ROOT/sc/sc-env.sh"
mc_write_sclang_conf "$CONF"
cd "$ROOT"
exec sclang -l "$CONF" "$ROOT/sc/microcosmos.scd"
