#!/usr/bin/env bash
# Source this to make SuperCollider available. Prefers a system install; falls back to the
# unpacked packages under tools/sc (see README, "SuperCollider without root").
# Exports: MICROCOSMOS_ROOT, SC_CLASSLIB_PATHS (colon-separated extra include paths for sclang_conf.yaml).
_MC_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export MICROCOSMOS_ROOT="$_MC_ROOT"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"
export SC_CLASSLIB_PATHS=""
if ! command -v sclang >/dev/null 2>&1 && [ -x "$_MC_ROOT/tools/sc/usr/bin/sclang" ]; then
  _SC="$_MC_ROOT/tools/sc"
  export PATH="$_SC/usr/bin:$PATH"
  export LD_LIBRARY_PATH="$_SC/usr/lib/x86_64-linux-gnu/pipewire-0.3/jack:$_SC/usr/lib/x86_64-linux-gnu:$_SC/usr/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  # scsynth must not load the *_supernova.so variants; tools/sc/plugins-scsynth holds symlinks to the rest.
  export SC_PLUGIN_PATH="$_SC/plugins-scsynth${SC_PLUGIN_PATH:+:$SC_PLUGIN_PATH}"
  export SC_CLASSLIB_PATHS="$_SC/usr/share/SuperCollider/SCClassLibrary:$_SC/usr/share/SuperCollider/Extensions"
fi
# Writes an sclang_conf.yaml at $1 that includes sc/lib plus any local class library paths.
mc_write_sclang_conf() {
  local conf="$1"
  {
    echo "includePaths:"
    echo "    - $_MC_ROOT/sc/lib"
    local IFS=':'
    for p in $SC_CLASSLIB_PATHS; do [ -n "$p" ] && echo "    - $p"; done
    echo "excludePaths: []"
    echo "postInlineWarnings: false"
  } > "$conf"
}
