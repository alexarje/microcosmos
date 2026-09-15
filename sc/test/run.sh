#!/usr/bin/env bash
# Runs the language-side SuperCollider tests. No audio server is needed.
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
source "$ROOT/sc/sc-env.sh"
if ! command -v sclang >/dev/null 2>&1; then echo "sclang not found; SuperCollider tests skipped"; exit 2; fi
CONF="$ROOT/sc/sclang_conf.yaml"
mc_write_sclang_conf "$CONF"
rc=0
for t in "$ROOT"/sc/test/test_*.scd; do
  echo "== $(basename "$t")"
  timeout 90 sclang -l "$CONF" "$t" > /tmp/mc_sc_test.log 2>&1
  code=$?
  grep -E "^(PASS|FAIL)|ERROR" /tmp/mc_sc_test.log
  if [ $code -ne 0 ]; then echo "exit code $code"; rc=1; fi
done
exit $rc
