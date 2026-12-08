#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ANDROID_DIR="$ROOT_DIR/android"
DIST_DIR="$ROOT_DIR/dist"
BUILD_DIR="$ROOT_DIR/build/android"

ANDROID_HOME="${ANDROID_HOME:-$HOME/Android}"
BUILD_TOOLS="${ANDROID_BUILD_TOOLS:-$ANDROID_HOME/build-tools/35.0.0}"
PLATFORM_JAR="${ANDROID_PLATFORM_JAR:-$ANDROID_HOME/platforms/android-35/android.jar}"
KEYSTORE="$ANDROID_DIR/mindblowing-release.keystore"
OUT_APK="$DIST_DIR/MindBlowing-Studio.apk"

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR/gen" "$BUILD_DIR/obj" "$BUILD_DIR/dex" "$BUILD_DIR/res_compiled" "$DIST_DIR"

echo "1. Compiling Android resources with aapt2..."
"$BUILD_TOOLS/aapt2" compile --dir "$ANDROID_DIR/res" -o "$BUILD_DIR/res_compiled/res.zip"
"$BUILD_TOOLS/aapt2" link \
  -o "$BUILD_DIR/unaligned.apk" \
  -I "$PLATFORM_JAR" \
  --manifest "$ANDROID_DIR/AndroidManifest.xml" \
  -A "$ANDROID_DIR/assets" \
  --java "$BUILD_DIR/gen" \
  "$BUILD_DIR/res_compiled/res.zip"

echo "2. Compiling Java sources..."
javac --release 11 \
  -classpath "$PLATFORM_JAR" \
  -d "$BUILD_DIR/obj" \
  "$BUILD_DIR/gen/com/mindblowing/studio/R.java" \
  "$ANDROID_DIR/src/com/mindblowing/studio/MainActivity.java" \
  "$ANDROID_DIR/src/com/mindblowing/studio/MindBlowingAudioService.java" \
  "$ANDROID_DIR/src/com/mindblowing/studio/ApkContentProvider.java"

echo "3. Converting class files to DEX with d8..."
"$BUILD_TOOLS/d8" \
  --lib "$PLATFORM_JAR" \
  --min-api 24 \
  --output "$BUILD_DIR/dex" \
  $(find "$BUILD_DIR/obj" -name '*.class')

echo "4. Packaging classes.dex into APK..."
(cd "$BUILD_DIR/dex" && zip -q "$BUILD_DIR/unaligned.apk" classes.dex)

echo "5. Aligning & signing APK..."
"$BUILD_TOOLS/zipalign" -f 4 "$BUILD_DIR/unaligned.apk" "$BUILD_DIR/aligned.apk"

if [[ ! -f "$KEYSTORE" ]]; then
  keytool -genkeypair -v -keystore "$KEYSTORE" \
    -alias mindblowing -keyalg RSA -keysize 2048 -validity 10000 \
    -storepass mindblowing123 -keypass mindblowing123 \
    -dname "CN=MindBlowing Studio,O=MindBlowing,C=US" >/dev/null 2>&1
fi

"$BUILD_TOOLS/apksigner" sign \
  --ks "$KEYSTORE" \
  --ks-pass pass:mindblowing123 \
  --key-pass pass:mindblowing123 \
  --out "$OUT_APK" \
  "$BUILD_DIR/aligned.apk"

"$BUILD_TOOLS/apksigner" verify "$OUT_APK"
echo "Built & verified APK: $OUT_APK"
