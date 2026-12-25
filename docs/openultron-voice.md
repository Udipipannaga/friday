# OpenUltron voice preview (Windows only)

This is a real text-to-speech component, not OpenUltron's complete desktop voice assistant. It implements the original pinned upstream `ultron.speech.tts.TTSBackend` and returns upstream `TTSResult`, using upstream `voice_io._frames_to_wav` to encode raw 16 kHz mono PCM generated locally by the Windows WinRT SpeechSynthesis engine. The full official OpenUltron source and license remain untouched in `third_party/openultron`.

Only explicit local speech requests of 1–280 plain-text characters are accepted. The synthesized WAV is returned to the requesting FRIDAY page for manual playback; the server does not open a microphone or play sound itself. No audio files are saved, no user text is logged by the bridge, no internet/cloud/paid provider fallback occurs, and no voice identification or background wake word is enabled. The default installed Windows voice is used; Telugu quality and availability are not verified.

The existing OpenWhispr-inspired FRIDAY dictation is independent, needs Whisper CLI and a local model, and has not yet been verified with a real microphone. The upstream OpenUltron neural Edge voice needs internet and Kokoro needs optional dependencies/models; neither is loaded or enabled by this bridge. Full upstream desktop runtime still needs supported Python 3.11–3.13.

To enable, use only the explicit local Windows preview setting `FRIDAY_OPENULTRON_VOICE_ENABLED=true`, with private owner account and loopback-only server. A status result indicates component presence, not microphone readiness or successful synthesis. Actual synthesis must be tested with explicitly supplied text.
