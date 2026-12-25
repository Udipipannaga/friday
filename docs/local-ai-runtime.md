# Local AI runtime for the private Windows FRIDAY preview

Use the separate `Start-FRIDAY-OpenUltron.cmd` launcher. It reads the optional private `windows/local-ai-runtime.json` file; do not commit this machine-specific file. The original FRIDAY launcher is unchanged.

Example structure (replace all paths and hashes with the locally verified values):
```json
{
  "voice": {
    "cli": "D:\\LocalVoice\\Release\\whisper-cli.exe",
    "cli_sha256": "<verified executable SHA256>",
    "model": "D:\\LocalVoice\\ggml-base-q5_1.bin",
    "model_sha256": "<publisher model SHA256>"
  },
  "ollama": {
    "exe": "D:\\LocalAI\\ollama.exe",
    "sha256": "<verified executable SHA256>",
    "models": "D:\\LocalAI\\models",
    "profile": "D:\\LocalAI\\profile",
    "temp": "D:\\LocalAI\\temp"
  }
}
```

Use the official whisper.cpp Windows CPU package and multilingual Q5_1 model, and the official portable Ollama package with `qwen2.5:1.5b` already downloaded. The launcher checks executable/model hashes, starts Ollama only on loopback port 11434 with cloud disabled and a small context, one concurrent model/request, and CPU settings. It keeps Ollama's private profile and temp/model stores separate from the user's normal profile. It never installs or downloads models automatically, never changes firewall settings, and stops only the service process it starts. If another process already occupies port 11434, close or inspect it first. No cloud fallback is configured.

FRIDAY has local speech generation and explicit offline dictation in Chat and Desktop. Pilot dictation fills a draft; review the text, preview the allowlisted plan, then confirm it. No automatic action or background listening. Microphone permission is granted by the owner only. English synthetic audio tests do not establish real microphone or Telugu recognition quality. A 1.5B CPU model is limited; don't treat it as equivalent to a large cloud model.
