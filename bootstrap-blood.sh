#!/usr/bin/env bash
# Sets up the FCB1010 rig and GuitarMood in Blood on a fresh Linux box (PipeWire + JACK). No Python, and it downloads nothing itself:
# what isn't here is named, with where it comes from, before anything is changed. bootstrap.sh is the same for the Python rig.
#
#   ./bootstrap-blood.sh [path/to/TONE3000-*-linux-x64.tar.gz]   (default: the pinned one in ~/Downloads)
#
# 1. Looks for the compiler, wgpu-native, clang 19 or newer and TONE3000, and refuses while the rig or GuitarMood runs.
# 2. Builds GuitarMood and what stands beside it (blood/build-app) as ~/.local/bin/guitarmood, or $GUITARMOOD_OUT.
# 3. Installs the pinned TONE3000 and opens and closes it once, so it writes its settings.
# 4. `guitarmood tone3000 configure` and `build`: audio, MIDI and calibration for this rig, then every rigs/*.json preset.
# 5. `guitarmood rig build`: the session (`rig up` writes rigd's config). Then rigd itself, with the crates that are on this laptop.
#
# It chooses nothing for you: the launcher (`guitarmood install`), the host (`rig host blood`) and the router (`rig router blood`) are
# yours to switch, and so is the FCB1010's own memory (`guitarmood rig send --port NAME`).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
OPT="$HOME/.local/opt"
APP="${GUITARMOOD_OUT:-$HOME/.local/bin/guitarmood}"
T3K_BIN="$HOME/.local/bin/TONE3000"
SETTINGS="$HOME/.config/TONE3000/TONE3000.settings"
# The versions the rig is built and measured against (bootstrap.sh, docs/blood-port.md)
T3K_VERSION="v0.0.12"
T3K_SHA256="c45ea5d64e6eef991b14f1883a4249ed1a883253db1a9d9f0605e0540aba5fc7"
BLOOD_VERSION="0.0.23"
BLOOD_SHA256="22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a"
WGPU_VERSION="29.0.1.1"
WGPU="$OPT/wgpu-native-$WGPU_VERSION"
export BLOOD="${BLOOD:-$OPT/blood-$BLOOD_VERSION/blood}" RIG_REPO="$HERE"

say() { printf '\n==> %s\n' "$*"; }

running() {
  local who
  for who in rigd qtractor; do pgrep -x "$who" >/dev/null && { echo "$who"; return 0; }; done
  pgrep -f '[g]uitarmood( |$)' >/dev/null && { echo GuitarMood; return 0; }
  return 1
}

close_tone3000() {
  pgrep -x TONE3000 >/dev/null || return 0
  if command -v hyprctl >/dev/null; then
    hyprctl clients | awk '/^Window /{at = $2} $1 == "class:" && $2 == "TONE3000" {print "0x" at}' |
      while read -r addr; do
        hyprctl dispatch "hl.dsp.window.close({ window = \"address:$addr\" })" >/dev/null ||
          hyprctl dispatch closewindow "address:$addr" >/dev/null || true
      done
  else
    echo "Close the TONE3000 window (it saves its state on exit)..."
  fi
  for _ in $(seq 60); do pgrep -x TONE3000 >/dev/null || return 0; sleep 0.5; done
  echo "TONE3000 is still running: close it and run this again." >&2
  exit 1
}

# 1. what must be here first
if who="$(running)"; then
  echo "$who is running, and a build would disturb it. Close it and run this again." >&2
  exit 1
fi
missing=()
if [[ ! -x "$BLOOD" ]]; then
  missing+=("Blood $BLOOD_VERSION, unpacked as $OPT/blood-$BLOOD_VERSION:
    https://github.com/anomalyco/blood/releases/download/v$BLOOD_VERSION/blood-$BLOOD_VERSION-linux-x86_64.tar.gz
    sha256 $BLOOD_SHA256")
elif [[ "$("$BLOOD" --version)" != "blood $BLOOD_VERSION "* ]]; then
  missing+=("Blood $BLOOD_VERSION: $BLOOD is $("$BLOOD" --version)")
fi
if [[ -z "${BLOOD_CC:-}" && ! -d "$WGPU/lib" ]]; then
  missing+=("wgpu-native $WGPU_VERSION, unpacked as $WGPU:
    https://github.com/gfx-rs/wgpu-native/releases/download/v$WGPU_VERSION/wgpu-linux-x86_64-release.zip")
fi
clang="$(clang -dumpversion 2>/dev/null || echo 0)"
if ((${clang%%.*} < 19)); then missing+=("clang 19 or newer (sudo pacman -S clang)"); fi
tarball=""
if [[ ! -x "$T3K_BIN" ]] || ! grep -aq "${T3K_VERSION#v}" "$T3K_BIN"; then
  tarball="${1:-$HOME/Downloads/TONE3000-$T3K_VERSION-linux-x64.tar.gz}"
  if [[ ! -f "$tarball" ]]; then
    missing+=("TONE3000 $T3K_VERSION, as $tarball:
    https://github.com/tone-3000/tone3000-plugin/releases/download/$T3K_VERSION/TONE3000-$T3K_VERSION-linux-x64.tar.gz")
  elif [[ -z "${1:-}" ]] && ! echo "$T3K_SHA256  $tarball" | sha256sum -c --quiet >/dev/null 2>&1; then
    missing+=("a whole TONE3000 $T3K_VERSION: the checksum of $tarball is wrong, so delete it and fetch it again")
  fi
fi
# build-app puts four programs there: never over somebody else's
if [[ -e "$APP" && ! -e "$APP-guard" ]]; then missing+=("a free place for the app: $APP is something else (GUITARMOOD_OUT names another)"); fi
if ((${#missing[@]})); then
  echo "Nothing is changed yet. Missing:" >&2
  printf '  - %s\n' "${missing[@]}" >&2
  exit 1
fi

# 2. the app
if [[ -z "${BLOOD_CC:-}" && ! -x "$WGPU/clang-wgpu" ]]; then
  cat >"$WGPU/clang-wgpu" <<END
#!/bin/sh
prefix='$WGPU'
exec clang -DUI_LINUX_HAS_WGPU=1 -I"\$prefix/include" -L"\$prefix/lib" -Wl,-rpath,"\$prefix/lib" "\$@"
END
  chmod +x "$WGPU/clang-wgpu"
fi
say "Building GuitarMood: a few minutes the first time"
mkdir -p "$(dirname "$APP")"
"$HERE/blood/build-app" "$APP"

# 3. TONE3000, and its first run: it only writes its settings on a clean exit
if [[ -n "$tarball" ]]; then
  close_tone3000
  say "Installing TONE3000 from $tarball"
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  tar xzf "$tarball" -C "$tmp"
  (cd "$tmp"/TONE3000-*-linux-x64 && ./install.sh)
fi
if ! grep -q 'name="filterState"' "$SETTINGS" 2>/dev/null; then
  say "First run of TONE3000 to create its settings"
  setsid "$T3K_BIN" >/dev/null 2>&1 </dev/null &
  sleep "${T3K_FIRST_RUN_S:-10}"
fi
close_tone3000

# 4. this rig's settings and presets
say "Configuring TONE3000 for this rig"
"$APP" tone3000 configure
say "Building presets from rigs/*.json"
"$APP" tone3000 build

# 5. the session, and its host
say "Generating the rig session"
"$APP" rig build
CARGO="$(command -v cargo || echo "$HOME/.cargo/bin/cargo")"
rigd=yes
if [[ ! -x "$CARGO" ]]; then
  rigd=no
  echo "Not built: rigd. No Rust here (sudo pacman -S rustup && rustup default stable), then: cd $HERE/rig-host && cargo build --release"
else
  say "Building rigd, the rig's audio host"
  if ! (cd "$HERE/rig-host" && "$CARGO" build --release --offline); then
    rigd=no
    echo "Not built: rigd. If its crates aren't on this laptop, this fetches them: cd $HERE/rig-host && cargo build --release"
  fi
fi

if [[ $rigd = no ]]; then
  say "Done but for rigd: the rig can't start without it."
  exit 1
fi
say "Done. Next: \`$APP install\` puts GuitarMood in the launcher, or \`$APP rig up\` starts the rig by hand."
