# OpenUltron preview

The complete Apache-2.0 OpenUltron source is pinned in `third_party/openultron` (LICENSE and NOTICE retained). FRIDAY can call its original OllamaEngine text component through a private Windows subprocess. Use `Start-FRIDAY-OpenUltron.cmd` instead of the normal launcher after installing Ollama and pulling qwen2.5:1.5b. This is opt-in, uses a fixed localhost endpoint, has no automatic cloud fallback, and accepts text only. No microphone, screen capture, voice identification, tool execution or remote control is enabled.

The source component imports on the packaged Python 3.14 runtime; upstream's full package explicitly requires Python 3.11-3.13. This is not an installation of the complete upstream desktop runtime. The offline self-test uses its real OllamaEngine and an HTTP fixture (no real model or network). Actual local generation requires Ollama and the model, which are not included. Use the normal launcher to revert to FRIDAY's original provider.
