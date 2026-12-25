#!/usr/bin/env bash
# Android 35 local preview. Required SDK build-tools and platform paths.
set -euo pipefail
cd "$(dirname "$0")"
: "${ANDROID_BUILD_TOOLS:?Set path to Android SDK build-tools/35.0.0}"
: "${ANDROID_PLATFORM:?Set path to Android SDK platforms/android-35}"
: "${FRIDAY_PREVIEW_KEYSTORE:?Provide an existing private preview keystore}"
: "${FRIDAY_PREVIEW_KS_PASS:?Set keystore password in environment}"
: "${FRIDAY_PREVIEW_KEY_PASS:?Set key password in environment}"
b="$ANDROID_BUILD_TOOLS"
jar="$ANDROID_PLATFORM/android.jar"
mkdir -p build/{classes,dex,test}
"$b/aapt2" compile --dir app/src/main/res -o build/resources.zip
"$b/aapt2" link -I "$jar" --manifest app/src/main/AndroidManifest.xml \
  -o build/resources.apk build/resources.zip
mapfile -t sources < <(find app/src/main/java -name '*.java')
if [[ -n "${ECJ_JAR:-}" ]]; then
  java -jar "$ECJ_JAR" -source 8 -target 8 -bootclasspath "$jar" -d build/classes "${sources[@]}"
  java -jar "$ECJ_JAR" -17 -d build/test app/src/main/java/tech/frieday/mobile/NavigationPolicy.java tests/NavigationPolicyTest.java
else
  javac -source 8 -target 8 -bootclasspath "$jar" -d build/classes "${sources[@]}"
  javac -d build/test app/src/main/java/tech/frieday/mobile/NavigationPolicy.java tests/NavigationPolicyTest.java
fi
java -cp build/test tech.frieday.mobile.NavigationPolicyTest
mapfile -t classes < <(find build/classes -name '*.class')
"$b/d8" --min-api 26 --lib "$jar" --output build/dex "${classes[@]}"
cp build/resources.apk build/unsigned.apk
python3 - <<'PY'
import zipfile
with zipfile.ZipFile('build/unsigned.apk','a') as z:
    z.write('build/dex/classes.dex','classes.dex',zipfile.ZIP_DEFLATED)
PY
"$b/zipalign" -f 4 build/unsigned.apk build/aligned.apk
"$b/apksigner" sign --ks "$FRIDAY_PREVIEW_KEYSTORE" --ks-key-alias friday-preview \
  --ks-pass env:FRIDAY_PREVIEW_KS_PASS --key-pass env:FRIDAY_PREVIEW_KEY_PASS \
  --out build/FRIDAY-Android-Preview.apk build/aligned.apk
"$b/apksigner" verify --verbose --print-certs build/FRIDAY-Android-Preview.apk
"$b/aapt2" dump badging build/FRIDAY-Android-Preview.apk
sha256sum build/FRIDAY-Android-Preview.apk
