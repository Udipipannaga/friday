"""Owner-approved local Pilot preview, using upstream parser, never its live runner.

The API must enforce the authenticated owner and loopback-only Windows guard.
"""
from pathlib import Path
import json
import os
import platform
import secrets
import subprocess
import threading
import time

from . import native_desktop

ROOT = Path(__file__).resolve().parents[2]
PYTHON = ROOT / "runtime" / "python.exe"
BRIDGE = ROOT / "windows" / "openultron_pilot_bridge.py"
SOURCE = ROOT / "third_party" / "openultron" / "src" / "ultron" / "server" / "pilot_mode.py"
_TTL = 60
_pending = {}
_lock = threading.Lock()
_run_lock = threading.Lock()


class PilotError(Exception):
    pass


def status():
    return {"available": platform.system() == "Windows" and all(p.is_file() for p in (PYTHON, BRIDGE, SOURCE)),
            "engine": "OpenUltron Pilot parser", "mode": "explicit_preview",
            "live_screen": False, "model_planning": False,
            "commands": ['open Calculator', 'open Notepad\ntype "Hello from FRIDAY"', 'open VS Code']}


def _parse(commands):
    if not status()["available"]:
        raise PilotError("The pinned Windows Pilot component is unavailable.")
    if not isinstance(commands, str) or len(commands) > 1500:
        raise PilotError("Enter up to 1500 characters.")
    allowed = {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH", "PATHEXT", "COMSPEC",
               "USERPROFILE", "LOCALAPPDATA", "APPDATA", "SYSTEMDRIVE", "HOMEDRIVE", "HOMEPATH"}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    try:
        p = subprocess.run([str(PYTHON), "-I", "-B", str(BRIDGE), "preview"],
                           input=json.dumps({"commands": commands}), encoding="utf-8",
                           errors="replace", capture_output=True, env=env, cwd=ROOT,
                           timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if len(p.stdout) > 20000:
            raise ValueError("Too much output")
        data = json.loads(p.stdout)
        if p.returncode:
            if isinstance(data, dict) and isinstance(data.get("error"), str):
                raise PilotError(data["error"][:300])
            raise ValueError("Parse failed")
        raw = data["steps"]
        if (data.get("engine") != "OpenUltron Pilot" or data.get("executed") is not False
                or not isinstance(raw, list) or not 1 <= len(raw) <= 5):
            raise ValueError("Unexpected parser response")
        plans = []
        # Independent backend validation before any execution.
        for item in raw:
            if not isinstance(item, dict) or set(item) != {"app", "text"}:
                raise ValueError("Unexpected step")
            app, text = item["app"], item["text"]
            if (app not in ("calculator", "notepad", "vscode")
                    or not isinstance(text, str) or len(text) > 300
                    or any(ord(ch) < 32 for ch in text)
                    or (app != "notepad" and text)):
                raise ValueError("Unsafe step")
            plans.append(native_desktop.Plan(app, text))
        return tuple(plans)
    except PilotError:
        raise
    except (OSError, subprocess.TimeoutExpired, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise PilotError("Could not validate the Pilot plan.") from exc


def preview(owner: str, commands: str):
    plans = _parse(commands)
    now = time.monotonic()
    token = secrets.token_urlsafe(32)
    with _lock:
        for key, item in list(_pending.items()):
            if item[0] == owner or item[1] <= now:
                del _pending[key]
        if len(_pending) >= 128:
            raise PilotError("Too many pending previews.")
        _pending[token] = (owner, now + _TTL, plans)
    return {"token": token, "expires_in": _TTL, "engine": "OpenUltron Pilot",
            "mode": "explicit_preview", "executed": False,
            "steps": [p.as_dict() for p in plans]}


def cancel(owner: str, token: str):
    with _lock:
        item = _pending.get(token)
        if not item or item[0] != owner:
            raise PilotError("Preview expired or unavailable.")
        del _pending[token]
    return {"cancelled": True}


def confirm(owner: str, token: str):
    with _lock:
        item = _pending.get(token)
        if not item or item[0] != owner or item[1] <= time.monotonic():
            raise PilotError("Preview expired or unavailable; review again.")
        del _pending[token]
    if not _run_lock.acquire(blocking=False):
        raise PilotError("Another Pilot plan is running; review again.")
    results = []
    try:
        # Serialize with native desktop actions, without acquiring their token table.
        if not native_desktop._run_lock.acquire(blocking=False):
            raise PilotError("Another native desktop action is running; review again.")
        try:
            for plan in item[2]:
                try:
                    result = native_desktop.execute(plan)
                    results.append(result)
                    if not result.get("launch_requested"):
                        return {"status": "partial", "results": results, "executed": True,
                                "error": "The app launch was not confirmed; later steps stopped."}
                except (native_desktop.NativeDesktopError, OSError) as exc:
                    return {"status": "partial" if results else "failed", "results": results,
                            "executed": bool(results), "error": str(exc)[:300]}
        finally:
            native_desktop._run_lock.release()
        return {"status": "dispatched", "executed": True, "results": results,
                "verified_app_output": False}
    finally:
        _run_lock.release()
