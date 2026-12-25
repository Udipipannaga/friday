"""Explicit owner-only FRIDAY/OpenUltron local text-to-speech bridge."""
import io
import os
from pathlib import Path
import subprocess
import threading
import wave

from .native_desktop import is_local

ROOT = Path(__file__).resolve().parents[2]
PYTHON = ROOT / "runtime" / "python.exe"
BRIDGE = ROOT / "windows" / "openultron_voice_bridge.py"
SOURCE = ROOT / "third_party" / "openultron" / "src" / "ultron" / "speech" / "tts.py"
VOICE_IO = SOURCE.with_name("voice_io.py")
MAX_TEXT = 280
MAX_WAV_BYTES = 44 + 2 * 16000 * 60
_LOCK = threading.Lock()


class OpenUltronVoiceError(RuntimeError):
    pass


def readiness(enabled: bool, origin: str, peer: str) -> dict:
    available = is_local(enabled, origin, peer) and all(
        p.is_file() for p in (PYTHON, BRIDGE, SOURCE, VOICE_IO))
    return {"enabled": bool(enabled), "available": bool(available),
            "engine": "OpenUltron TTS interface / Windows local voice",
            "local_only": True, "mic_capture": False, "auto_play": False,
            "max_text": MAX_TEXT, "language": "Windows default voice; Telugu not verified"}


def synthesize(enabled: bool, origin: str, peer: str, text: str) -> bytes:
    if not readiness(enabled, origin, peer)["available"]:
        raise OpenUltronVoiceError("OpenUltron speech preview unavailable. Enable local Windows speech first.")
    if (not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT
            or any(ord(c) < 32 and c not in "\r\n\t" for c in text)):
        raise OpenUltronVoiceError("Enter 1–280 characters of plain text.")
    if not _LOCK.acquire(blocking=False):
        raise OpenUltronVoiceError("Another local speech request is running.")
    try:
        allowed = {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH", "PATHEXT",
                   "COMSPEC", "USERPROFILE", "LOCALAPPDATA", "APPDATA",
                   "SYSTEMDRIVE", "HOMEDRIVE", "HOMEPATH"}
        env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
        result = subprocess.run([str(PYTHON), "-I", "-B", str(BRIDGE)],
                                input=text.encode("utf-8"), capture_output=True,
                                timeout=45, check=False, shell=False, env=env,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        wav = result.stdout
        if result.returncode or not 44 < len(wav) <= MAX_WAV_BYTES:
            raise ValueError("Invalid local synthesis")
        with wave.open(io.BytesIO(wav)) as verify:
            count = verify.getnframes()
            if (verify.getnchannels(), verify.getsampwidth(), verify.getframerate()) != (1, 2, 16000):
                raise ValueError("Unexpected WAV format")
            if not 0 < count <= 16000 * 60 or len(verify.readframes(count)) != count * 2:
                raise ValueError("Unexpected WAV length")
        return wav
    except (OSError, subprocess.TimeoutExpired, ValueError, wave.Error, EOFError) as exc:
        raise OpenUltronVoiceError("Local Windows speech failed; no cloud fallback used.") from exc
    finally:
        _LOCK.release()
