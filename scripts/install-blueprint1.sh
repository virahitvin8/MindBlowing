#!/usr/bin/env bash
set -euo pipefail

# MindBlowing: Blueprint 1 Installer (Fast Daily Mint / Ubuntu Laptop Stack)
# Usage: ./scripts/install-blueprint1.sh [--dry-run] [--skip-pkgs]

DRY_RUN=false
SKIP_PKGS=false
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=true ;;
    --skip-pkgs) SKIP_PKGS=true ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

run() {
  if $DRY_RUN; then
    echo "[dry-run] $*"
  else
    "$@"
  fi
}

echo "=== MindBlowing Blueprint 1: Fast Daily Laptop Stack ==="
echo "Repo root: $ROOT_DIR"

# 1. Ensure git submodules are initialized
if [[ ! -f "$ROOT_DIR/repos/iwalton3-default-shader-pack/pack.json" ]]; then
  echo "Initializing git submodules..."
  run git -C "$ROOT_DIR" submodule update --init --recursive --depth 1
fi

# 2. System packages (Ubuntu 24.04+ / Linux Mint 22+ / Winux)
if ! $SKIP_PKGS; then
  echo ""
  echo "[1/5] Checking core packages (mpv, cava, qpwgraph, pipx, flatpak)..."
  MISSING_APT=()
  for pkg in mpv cava qpwgraph pipx curl; do
    if ! dpkg -s "$pkg" >/dev/null 2>&1; then
      MISSING_APT+=("$pkg")
    fi
  done
  if (( ${#MISSING_APT[@]} > 0 )); then
    echo "Installing apt packages: ${MISSING_APT[*]}"
    run sudo apt-get update
    run sudo apt-get install -y "${MISSING_APT[@]}"
  else
    echo "All core apt packages already installed."
  fi

  # Install yt-dlp outside apt (Conflict-Avoidance Rule #5)
  echo ""
  echo "[2/5] Installing/updating yt-dlp via pipx (outside apt)..."
  if command -v pipx >/dev/null 2>&1; then
    run pipx ensurepath || true
    if pipx list | grep -q "yt-dlp"; then
      run pipx upgrade yt-dlp || true
    else
      run pipx install "yt-dlp[default,curl-cffi]"
    fi
  else
    echo "pipx not found; skipping yt-dlp pipx install."
  fi

  # Install EasyEffects 8.x via Flatpak (bundles LV2/LADSPA plugins)
  echo ""
  echo "[3/5] Checking EasyEffects Flatpak..."
  if command -v flatpak >/dev/null 2>&1; then
    if ! flatpak list --app | grep -q "com.github.wwmm.easyeffects"; then
      echo "Installing com.github.wwmm.easyeffects from Flathub..."
      run flatpak install -y flathub com.github.wwmm.easyeffects
    else
      echo "EasyEffects Flatpak already installed."
    fi
  else
    echo "flatpak not found; skipping EasyEffects Flatpak install."
  fi
fi

# 4. Deploy EasyEffects 8.0+ presets (Conflict-Avoidance Rule #3)
echo ""
echo "[4/5] Deploying EasyEffects 8.0+ presets..."
EE_FLATPAK_DIR="$HOME/.var/app/com.github.wwmm.easyeffects/data/easyeffects/output"
EE_NATIVE_DIR="$HOME/.local/share/easyeffects/output"
EE_IRS_FLATPAK_DIR="$HOME/.var/app/com.github.wwmm.easyeffects/data/easyeffects/irs"
EE_IRS_NATIVE_DIR="$HOME/.local/share/easyeffects/irs"

for target_dir in "$EE_FLATPAK_DIR" "$EE_NATIVE_DIR"; do
  run mkdir -p "$target_dir"
  run cp -f "$ROOT_DIR/repos/Digitalone1-EasyEffects-Presets/LoudnessEqualizer.json" "$target_dir/"
  run cp -f "$ROOT_DIR/repos/Digitalone1-EasyEffects-Presets/LoudnessCrystalEqualizer.json" "$target_dir/"
  if ls "$ROOT_DIR/repos/M0Rf30-easyeffects-presets/"*.json >/dev/null 2>&1; then
    run cp -f "$ROOT_DIR/repos/M0Rf30-easyeffects-presets/"*.json "$target_dir/"
  fi
done

for irs_dir in "$EE_IRS_FLATPAK_DIR" "$EE_IRS_NATIVE_DIR"; do
  if [[ -d "$ROOT_DIR/repos/M0Rf30-easyeffects-presets/irs" ]]; then
    run mkdir -p "$irs_dir"
    run cp -rn "$ROOT_DIR/repos/M0Rf30-easyeffects-presets/irs/." "$irs_dir/" || true
  fi
done

# 5. Deploy mpv shaders, scripts, and configs + cava config
echo ""
echo "[5/5] Deploying mpv and cava configurations..."
MPV_DIR="$HOME/.config/mpv"
run mkdir -p "$MPV_DIR/shaders" "$MPV_DIR/scripts"
run cp -f "$ROOT_DIR/configs/mpv/mpv.conf" "$MPV_DIR/mpv.conf"
run cp -f "$ROOT_DIR/configs/mpv/input.conf" "$MPV_DIR/input.conf"
run cp -f "$ROOT_DIR/repos/iwalton3-default-shader-pack/shaders/"* "$MPV_DIR/shaders/"
run cp -f "$ROOT_DIR/repos/mfcc64-mpv-scripts/visualizer.lua" "$MPV_DIR/scripts/"

CAVA_DIR="$HOME/.config/cava"
run mkdir -p "$CAVA_DIR"
run cp -f "$ROOT_DIR/configs/cava/config" "$CAVA_DIR/config"

echo ""
echo "=== Blueprint 1 deployment complete! ==="
echo "Next steps:"
echo "  1. Run ./scripts/check-conflicts.sh to verify your PipeWire & display environment."
echo "  2. Launch EasyEffects and select 'LoudnessCrystalEqualizer' (never set EasyEffects virtual sink as OS default!)."
echo "  3. Test mpv on a YouTube URL: mpv 'https://www.youtube.com/watch?v=dQw4w9WgXcQ' (Ctrl+Y / Ctrl+A / Ctrl+F / Ctrl+C for shaders)."
echo "  4. Run 'cava' in a terminal for PipeWire audio bars."
echo "  5. For browser visuals, load unpacked extension from repos/ArthurTent-ShaderAmp in Chrome/Firefox."
