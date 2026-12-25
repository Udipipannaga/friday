"""Private portable OpenUltron + local model runtime launcher for Windows."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
sys.path.insert(0, str(Path(__file__).resolve().parent))
from owned_process_job import OwnedProcessJob

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "windows" / "local-ai-runtime.json"
MODEL = "qwen2.5:1.5b"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
URL = "http://127.0.0.1:11434"
ENV_ALLOW = {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH", "PATHEXT",
             "COMSPEC", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "SYSTEMDRIVE",
             "HOMEDRIVE", "HOMEPATH", "PROGRAMFILES", "PROGRAMFILES(X86)"}


def trusted_file(path, expected_name, expected_sha256):
    p = Path(path).resolve(strict=True)
    if p.name.lower() != expected_name.lower() or not p.is_file():
        raise RuntimeError("Configured local executable or model is missing.")
    with p.open("rb") as file:
        actual = hashlib.file_digest(file, "sha256").hexdigest()
    if actual.lower() != expected_sha256.lower():
        raise RuntimeError("Configured local file does not match its verified checksum.")
    return p


def port_available(port_number):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as port:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            port.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            port.bind(("127.0.0.1", port_number))
            return True
        except OSError:
            return False


def stop(proc):
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=8)


def launch():
    if os.name != "nt":
        raise RuntimeError("This launcher is for the private Windows preview.")
    if not port_available(8000):
        raise RuntimeError("FRIDAY port 8000 is occupied. No Ollama process was started.")
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    env = os.environ.copy()
    env.update({
        "FRIDAY_PROVIDER": "openultron", "FRIDAY_MODEL": MODEL,
        "FRIDAY_OLLAMA_URL": URL,
        "FRIDAY_FREEFALL_EXECUTION_POINTER_ENABLED": "true",
        "FRIDAY_FREEFALL_TEACH_ENABLED": "true",
        "FRIDAY_OPENULTRON_QUICK_TOOLS_ENABLED": "true",
        "FRIDAY_OPENULTRON_VOICE_ENABLED": "true",
        "FRIDAY_OPENULTRON_PILOT_ENABLED": "true",
    })
    voice = config.get("voice")
    if voice:
        cli = trusted_file(voice["cli"], "whisper-cli.exe", voice["cli_sha256"])
        model = trusted_file(voice["model"], Path(voice["model"]).name, voice["model_sha256"])
        env.update({"FRIDAY_LOCAL_VOICE_ENABLED": "true",
                    "FRIDAY_WHISPER_CLI": str(cli), "FRIDAY_WHISPER_MODEL": str(model)})
        print("Verified local Whisper dictation files.", flush=True)
    proc = None
    log = None
    job = None
    try:
        ollama = config.get("ollama")
        if ollama:
            exe = trusted_file(ollama["exe"], "ollama.exe", ollama["sha256"])
            models = Path(ollama["models"]).resolve(strict=True)
            if not models.is_dir():
                raise RuntimeError("Local Ollama model directory missing.")
            if not port_available(11434):
                raise RuntimeError("Port 11434 is already in use. Close the other local Ollama instance before this launcher starts.")
            local_env = {k:v for k,v in os.environ.items() if k.upper() in ENV_ALLOW}
            profile = Path(ollama["profile"]).resolve(strict=True)
            tmp = Path(ollama["temp"]).resolve(strict=True)
            if not profile.is_dir() or not tmp.is_dir():
                raise RuntimeError("Local Ollama profile or temporary directory missing.")
            local_env.update({
                "USERPROFILE": str(profile), "HOME": str(profile),
                "OLLAMA_TMPDIR": str(tmp), "TEMP": str(tmp), "TMP": str(tmp),
                "OLLAMA_DEBUG_LOG_REQUESTS": "0", "OLLAMA_NOHISTORY": "1",
                "HIP_VISIBLE_DEVICES": "-1",
                "OLLAMA_HOST": "127.0.0.1:11434", "OLLAMA_MODELS": str(models),
                "OLLAMA_NO_CLOUD": "1", "OLLAMA_CREATE_REMOTE": "0", "OLLAMA_KEEP_ALIVE": "0",
                "NO_PROXY": "127.0.0.1,localhost",
                "OLLAMA_NUM_PARALLEL": "1", "OLLAMA_MAX_LOADED_MODELS": "1",
                "OLLAMA_CONTEXT_LENGTH": "2048", "OLLAMA_VULKAN": "0",
                "GGML_VK_VISIBLE_DEVICES": "-1", "CUDA_VISIBLE_DEVICES": "-1",
                "ROCR_VISIBLE_DEVICES": "-1", "OLLAMA_ORIGINS": "http://localhost:8000",
            })
            # No background service registration. Only this FRIDAY session owns this server.
            job = OwnedProcessJob()
            log = open(ROOT / "local-ollama-launch.log", "wb")
            proc = subprocess.Popen([str(exe), "serve"], cwd=exe.parent, env=local_env,
                                    stdout=log, stderr=subprocess.STDOUT,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            job.add(proc)
            deadline = time.monotonic()+45
            while time.monotonic()<deadline:
                if proc.poll() is not None:
                    raise RuntimeError("Local Ollama server stopped during startup.")
                try:
                    with OPENER.open(URL+"/api/tags", timeout=2) as response:
                        tags = json.load(response)
                    if not any(x.get("name")==MODEL for x in tags.get("models",[])):
                        raise RuntimeError("Local qwen2.5:1.5b model not present. No automatic download or cloud fallback.")
                    break
                except OSError:
                    time.sleep(.5)
            else:
                raise RuntimeError("Local Ollama service did not become ready.")
            print("Local Ollama ready. No cloud inference.", flush=True)
        else:
            print("Ollama is not configured; text generation unavailable until installed.", flush=True)
        return subprocess.call([sys.executable, str(ROOT/"windows"/"launch.py")],
                               cwd=ROOT, env=env)
    finally:
        stop(proc)
        if job:
            job.close()
        if log:
            log.close()


if __name__ == "__main__":
    try:
        raise SystemExit(launch())
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print("FRIDAY local AI setup:", exc, file=sys.stderr)
        raise SystemExit(1)
