#!/usr/bin/env bash
# Source this to make SuperCollider available. Prefers a system install; falls back to the
# unpacked packages under tools/sc (see the wiki page "SuperCollider without root").
# Exports: MICROCOSMOS_ROOT, SC_CLASSLIB_PATHS (colon-separated extra include paths for sclang_conf.yaml).
_MC_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export MICROCOSMOS_ROOT="$_MC_ROOT"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"
export SC_CLASSLIB_PATHS=""
# Use the local build when there is no system sclang, or when sclang already resolves to the local
# build (the script is sourced twice when run.sh is called from a shell that sourced it already).
if [ -x "$_MC_ROOT/tools/sc/usr/bin/sclang" ] && { ! command -v sclang >/dev/null 2>&1 || [ "$(command -v sclang)" = "$_MC_ROOT/tools/sc/usr/bin/sclang" ]; }; then
  _SC="$_MC_ROOT/tools/sc"
  case ":$PATH:" in *":$_SC/usr/bin:"*) ;; *) export PATH="$_SC/usr/bin:$PATH";; esac
  _SC_LIBS="$_SC/usr/lib/x86_64-linux-gnu/pipewire-0.3/jack:$_SC/usr/lib/x86_64-linux-gnu:$_SC/usr/lib"
  case ":${LD_LIBRARY_PATH:-}:" in *":$_SC_LIBS:"*) ;; *) export LD_LIBRARY_PATH="$_SC_LIBS${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}";; esac
  # scsynth must not load the *_supernova.so variants; tools/sc/plugins-scsynth holds symlinks to the rest.
  export SC_PLUGIN_PATH="$_SC/plugins-scsynth"
  export SC_CLASSLIB_PATHS="$_SC/usr/share/SuperCollider/SCClassLibrary:$_SC/usr/share/SuperCollider/Extensions"
fi
# A system SuperCollider links against the libjack of jackd2. Where PipeWire is the audio server and no
# JACK server runs, scsynth would then try to start jackd and fight PipeWire for the sound card. Put
# PipeWire's JACK library first instead, which is what pw-jack does.
_PW_JACK="/usr/lib/$(uname -m)-linux-gnu/pipewire-0.3/jack"
if [ -z "${_SC:-}" ] && [ -d "$_PW_JACK" ] && pgrep -x pipewire >/dev/null 2>&1 && ! pgrep -x jackd >/dev/null 2>&1; then
  case ":${LD_LIBRARY_PATH:-}:" in *":$_PW_JACK:"*) ;; *) export LD_LIBRARY_PATH="$_PW_JACK${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}";; esac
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
