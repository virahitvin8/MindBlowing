#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST_DIR="$ROOT_DIR/dist"
APPDIR="$DIST_DIR/MindBlowing.AppDir"
OUT_APPIMAGE="$DIST_DIR/MindBlowing-Studio-x86_64.AppImage"
APPIMAGETOOL="/tmp/appimagetool-x86_64.AppImage"

rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/mindblowing" "$DIST_DIR"

# Copy application files
cp -r "$ROOT_DIR/app" "$APPDIR/usr/share/mindblowing/"
cp -r "$ROOT_DIR/web" "$APPDIR/usr/share/mindblowing/"
cp -r "$ROOT_DIR/configs" "$APPDIR/usr/share/mindblowing/"
cp -r "$ROOT_DIR/scripts" "$APPDIR/usr/share/mindblowing/"
cp -r "$ROOT_DIR/assets" "$APPDIR/usr/share/mindblowing/"
cp "$ROOT_DIR/VERSION" "$APPDIR/usr/share/mindblowing/"

# Bundle lightweight shader/script/preset submodules inside AppDir (excluding .git)
mkdir -p "$APPDIR/usr/share/mindblowing/repos"
for sub in iwalton3-default-shader-pack Th-Underscore-Anime4K-Ultra mfcc64-mpv-scripts kasper93-mpv360 Digitalone1-EasyEffects-Presets JackHack96-EasyEffects-Presets M0Rf30-easyeffects-presets EvanSunde-pipewire-immersive; do
  if [[ -d "$ROOT_DIR/repos/$sub" ]]; then
    rsync -a --exclude='.git' "$ROOT_DIR/repos/$sub" "$APPDIR/usr/share/mindblowing/repos/" 2>/dev/null || \
      cp -r "$ROOT_DIR/repos/$sub" "$APPDIR/usr/share/mindblowing/repos/"
  fi
done

# AppRun entrypoint
cat > "$APPDIR/AppRun" <<'EOF'
#!/usr/bin/env bash
HERE="$(dirname "$(readlink -f "$0")")"
exec python3 "$HERE/usr/share/mindblowing/app/server.py" "$@"
EOF
chmod +x "$APPDIR/AppRun"

# Desktop entry & icon at AppDir root (required by appimagetool)
cat > "$APPDIR/mindblowing.desktop" <<'EOF'
[Desktop Entry]
Version=1.0
Type=Application
Name=MindBlowing Studio
Comment=Linux Audio-Visual Enhancer, Shaders, PipeWire DSP & Visualizers
Exec=AppRun
Icon=mindblowing
Terminal=false
Categories=AudioVideo;Audio;Video;Player;
EOF

cp "$ROOT_DIR/assets/mindblowing.png" "$APPDIR/mindblowing.png"
cp "$ROOT_DIR/assets/mindblowing.png" "$APPDIR/.DirIcon"

# Download appimagetool if missing
if [[ ! -x "$APPIMAGETOOL" ]]; then
  echo "Downloading appimagetool..."
  curl -sL "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage" -o "$APPIMAGETOOL"
  chmod +x "$APPIMAGETOOL"
fi

ARCH=x86_64 "$APPIMAGETOOL" --appimage-extract-and-run "$APPDIR" "$OUT_APPIMAGE"
chmod +x "$OUT_APPIMAGE"
echo "Built AppImage: $OUT_APPIMAGE"
