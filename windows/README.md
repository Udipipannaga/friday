# FRIDAY Windows portable preview (64-bit)

For the private owner, Windows 11 x64 and 8 GB of RAM. This is an extracted-folder app package, not an MSI or a signed Windows installer. It contains the existing full FRIDAY React interface, FastAPI backend, database migrations, worker, Python runtime and pinned Windows packages. No Node.js or separate Python installation is required for the packaged preview. The app starts in an Edge/Chrome standalone window when available. No GPU purchase needed for initial CPU-only testing.

1. Extract the entire ZIP to a normal writable folder. Do not run from inside the ZIP.
2. Double-click **Start-FRIDAY.cmd**. First run prompts you to set your new local FRIDAY password; it is not sent to a cloud service. Your local account/database is distinct from frieday.tech.
3. Sign in in the opened FRIDAY window. Keep the launcher console open. Ctrl+C stops both local processes.
4. For AI responses, install Ollama from https://ollama.com/download/windows and run `ollama pull qwen2.5:1.5b` once. Model download is about 1 GB. Keep Ollama running. The packaged configuration is local-only; no cloud API credentials or models included. Chat and explicit memory are persisted locally. Internet/search/cloud generation need separate setup.
5. Optional previews for native Windows commands and Whisper dictation are off by default. Read docs/native-desktop.md and docs/local-voice.md before enabling; both need real device testing. Media Studio needs separately authorized cloud credentials and can incur costs.

The launcher binds only to 127.0.0.1:8000. It refuses a changed database/origin or occupied port rather than connecting to an unknown service. It never resets a local account or overwrites an existing config. Your local data is in backend/friday.db; back up that file and backend/.env privately before updating or moving the app. No simultaneous access from the Android app yet.

**Verification:** the bundled GUI and dependencies are assembled for Windows x64. On December 25, 2026, the same launcher/server startup passed an isolated Linux smoke test: fresh SQLite migrations, private owner creation, sign-in, owner session, protected endpoint rejection, built frontend, running worker and cleanup. No model call was made. Actual execution of the bundled Windows runtime, Windows launching, Ollama response speed, microphone, desktop input and hardware features must be checked on the owner's Windows device. No cloud deployment is included.
