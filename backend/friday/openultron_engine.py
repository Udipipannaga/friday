"""Opt-in private Windows OpenUltron provider bridge."""
import json
import os
from pathlib import Path
import platform
import subprocess
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
PYTHON = ROOT / "runtime" / "python.exe"
BRIDGE = ROOT / "windows" / "openultron_bridge.py"
SOURCE = ROOT / "third_party" / "openultron" / "src" / "ultron" / "engine" / "ollama.py"
MODEL = "qwen2.5:1.5b"

def available(origin, model):
    return (platform.system() == "Windows" and urlsplit(origin).hostname in
            {"localhost", "127.0.0.1", "::1"} and model == MODEL
            and all(p.is_file() for p in (PYTHON, BRIDGE, SOURCE)))

def complete(messages):
    allowed = {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH", "PATHEXT",
               "COMSPEC", "USERPROFILE", "LOCALAPPDATA", "APPDATA",
               "SYSTEMDRIVE", "HOMEDRIVE", "HOMEPATH"}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    env["OLLAMA_HOST"] = "http://127.0.0.1:11434"
    try:
        result = subprocess.run([str(PYTHON), "-I", "-B", str(BRIDGE), "chat"],
            input=json.dumps(messages), text=True, encoding="utf-8",
            errors="replace", capture_output=True, cwd=ROOT, env=env,
            timeout=75, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode or len(result.stdout) > 100000:
            raise ValueError("Unsuccessful engine result")
        data = json.loads(result.stdout)
        if (data.get("fixture") is not False or data.get("engine") != "OpenUltron"
                or data.get("model") != MODEL or not isinstance(data.get("text"), str)
                or not data["text"].strip()):
            raise ValueError("Invalid engine result")
        return data
    except (OSError, subprocess.TimeoutExpired, ValueError, TypeError, AttributeError) as exc:
        raise RuntimeError("OpenUltron local text engine unavailable. Start Ollama with qwen2.5:1.5b.") from exc
