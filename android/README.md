# FRIDAY Android private preview

This Android 8+ (API 26) installable companion uses the **existing** hosted FRIDAY instance, https://frieday.tech/, inside a native Android activity. It is not a local AI engine: chat, accounts, memory and background jobs use the server's current deployed functionality, not the unpublished PR. It does not expose the local Windows API or synchronize a local database.

- FRIDAY icon, native toolbar, reload confirmation, connection/error screen and browser escape hatch.
- HTTPS with exact host and default HTTPS port allowlist; invalid TLS certificates rejected. No JS bridge, file/content access, cleartext requests, third-party cookies, microphone/camera permissions or background capture.
- Existing sign-in remains on the FRIDAY web app. No account password, provider key or personal data is bundled.
- External HTTPS links initiated by the user can open the browser; native report download and file uploads are deliberately not implemented, and mobile speech recognition is not verified.

## Private APK build

Android SDK platform 35, build-tools 35.0.0, Java JDK and Python 3 are required. Use the official [Android SDK tools](https://developer.android.com/build/building-cmdline). The script also supports Eclipse ECJ 3.40.0 via `ECJ_JAR`. Generate a private preview key with alias `friday-preview`, store it outside Git, and export `FRIDAY_PREVIEW_KEYSTORE`, `FRIDAY_PREVIEW_KS_PASS`, `FRIDAY_PREVIEW_KEY_PASS` locally. Set `ANDROID_PLATFORM` and `ANDROID_BUILD_TOOLS` to the installed folders and run `bash build-preview.sh`. Never publish the keystore or passwords. A later public app requires an owner-controlled release signing key. The private preview has a separate package ID; a replacement with a different signing key cannot update it in place.

## Verification, December 25, 2026

- Compiled resources and Java against Android 35, converted classes to DEX, aligned and signed APK; verified APK v2/v3 signature and manifest/launcher.
- 18 JVM navigation-policy checks passed; these are not Android UI tests.
- APK requests only Internet permission. It is a private, non-debuggable, self-signed preview build.
- APK SHA-256: `230df97a7eaafc0a2d20d02ecce7a93aab88e4803854cb3608bb0ee613833152`.
- No handset/emulator was available to verify actual installation, interface, login or request execution. The hosted site returned a connection failure from the build environment, also in the cloud browser. This is not proof that it is unreachable from all networks.

Next: install on the owner's Android phone; test connection, sign-in, chat, source links, back/reload and sign-out. Do not enter credentials on an unexpected domain. No Play Store submission or VPS change has been made.
