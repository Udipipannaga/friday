# FRIDAY Voice: local dictation preview

Adapted from OpenWhispr's `src/utils/audioContainer.ts`, revision `58b4c8a60e56e3e1340295bcd886e287a84ec62c` ([upstream](https://github.com/OpenWhispr/openwhispr)); copyright (c) 2024 OpenWhispr Team, MIT [notice](third-party/OpenWhispr-LICENSE.txt). FRIDAY implements its own local recording and preview, not the whole upstream Electron app. Whisper.cpp is a separate runtime.

1. Obtain CPU Windows whisper.cpp from [official releases](https://github.com/ggml-org/whisper.cpp/releases); extract trusted `whisper-cli.exe`. Obtain multilingual `ggml-base.bin` (not base.en) from the [official model collection](https://huggingface.co/ggerganov/whisper.cpp). Verify download integrity when provided.
2. Set `FRIDAY_LOCAL_VOICE_ENABLED=true`, `FRIDAY_WHISPER_CLI` and `FRIDAY_WHISPER_MODEL` to absolute trusted paths in local `backend/.env`. Rebuild/restart local FRIDAY via `Start-Friday.ps1`; do not expose this endpoint outside loopback.
3. In Chat or Native Desktop choose Offline dictation (default when configured), language English/Telugu/auto, Record locally, Stop, review, Use transcript. This fills a draft only. Browser speech and TTS are still available by switching modes. No automatic cloud voice fallback.
4. CPU inference uses two threads, one 15-second clip at a time and a two-minute limit. Temp files are deleted on normal/error exits, but abrupt process termination can leave them. Cancel discards browser response; inference can continue up to the limit. Audio is not persisted to the database or sent to a cloud provider. Text may leave the machine only if subsequently submitted to a configured cloud model.

No always-on mic, wake word, meeting recording, global hotkey, auto-paste, or translation added. Model speed, Telugu accuracy and microphone permissions need real Windows testing. Fixture tests don't establish transcription quality.
