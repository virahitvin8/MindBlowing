#!/usr/bin/env bash
set -euo pipefail

# MindBlowing: 7-Point Conflict-Avoidance Checklist (Ubuntu 24.04 / Linux Mint 22+)

PASS=0
WARN=0

ok()   { echo "[OK]   $1"; PASS=$((PASS + 1)); }
warn() { echo "[WARN] $1"; WARN=$((WARN + 1)); }

echo "=== MindBlowing Conflict-Avoidance Check ==="

# 1. Multiple system-wide PipeWire DSPs active
ACTIVE_DSPS=()
pgrep -x easyeffects >/dev/null 2>&1 && ACTIVE_DSPS+=("easyeffects")
pgrep -x jamesdsp    >/dev/null 2>&1 && ACTIVE_DSPS+=("jamesdsp")
pgrep -x saucefx     >/dev/null 2>&1 && ACTIVE_DSPS+=("saucefx")
pgrep -x camilladsp  >/dev/null 2>&1 && ACTIVE_DSPS+=("camilladsp")

if (( ${#ACTIVE_DSPS[@]} > 1 )); then
  warn "Rule 1: Multiple system-wide DSPs running (${ACTIVE_DSPS[*]}). Run only ONE at a time."
elif (( ${#ACTIVE_DSPS[@]} == 1 )); then
  ok "Rule 1: Single active PipeWire DSP (${ACTIVE_DSPS[0]})."
else
  ok "Rule 1: No conflicting system-wide PipeWire DSPs running."
fi

# 2. EasyEffects virtual sink must NOT be default OS output
if command -v pactl >/dev/null 2>&1; then
  DEFAULT_SINK="$(pactl get-default-sink 2>/dev/null || true)"
  if [[ "$DEFAULT_SINK" == *"easyeffects"* ]]; then
    warn "Rule 2: Default sink is '$DEFAULT_SINK'. Never set EasyEffects virtual sink as OS default!"
  elif [[ -n "$DEFAULT_SINK" ]]; then
    ok "Rule 2: Default sink is hardware/non-EasyEffects ('$DEFAULT_SINK')."
  fi
fi

# 3. EasyEffects 8.0+ preset directory check
EE_OUT="$HOME/.var/app/com.github.wwmm.easyeffects/data/easyeffects/output"
if [[ -d "$EE_OUT" ]] && ls "$EE_OUT"/*.json >/dev/null 2>&1; then
  ok "Rule 3: EasyEffects 8.0+ Flatpak preset directory populated ($EE_OUT)."
else
  warn "Rule 3: No presets found in EasyEffects 8.0+ Flatpak output dir ($EE_OUT)."
fi

# 4. PipeWire server check
if pgrep -x pipewire >/dev/null 2>&1; then
  ok "Rule 4: PipeWire daemon is running."
else
  warn "Rule 4: PipeWire daemon not detected."
fi

# 5. yt-dlp outside apt
YTDLP_PATH="$(command -v yt-dlp || true)"
if [[ "$YTDLP_PATH" == "/usr/bin/yt-dlp" ]]; then
  warn "Rule 5: yt-dlp is installed via apt (/usr/bin/yt-dlp), which goes stale. Use pipx or ~/.local/bin/yt-dlp."
elif [[ -n "$YTDLP_PATH" ]]; then
  ok "Rule 5: yt-dlp is outside apt ($YTDLP_PATH)."
else
  warn "Rule 5: yt-dlp not found in PATH."
fi

# 6. Display server check (X11 vs Wayland)
SESSION_TYPE="${XDG_SESSION_TYPE:-unknown}"
ok "Rule 6: Detected display server: $SESSION_TYPE (glava = X11 only; vibe = Wayland wlr-layer-shell only; cava/vgalizer/frontend-qt = both)."

# 7. Kernel version vs v4l2loopback
KVER="$(uname -r)"
KMAJ="${KVER%%.*}"
if (( KMAJ >= 7 )); then
  if dpkg -s v4l2loopback-dkms >/dev/null 2>&1; then
    warn "Rule 7: Kernel $KVER >= 7.0 and apt v4l2loopback-dkms is installed (0.12.7 fails on HWE 7.0; build 0.15.4+ from GitHub)."
  else
    ok "Rule 7: Kernel $KVER >= 7.0 and stale apt v4l2loopback-dkms is not installed."
  fi
else
  ok "Rule 7: Kernel $KVER (< 7.0)."
fi

echo ""
echo "Summary: $PASS passed, $WARN warnings."
