"""Restricted local Freefall MCP bridge for FRIDAY, not a general tool proxy."""
from __future__ import annotations
import json
import os
from pathlib import Path
import platform
import subprocess

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / "freefall-runtime" / "Scripts" / "python.exe"
BRIDGE = ROOT / "windows" / "freefall_mcp_bridge.py"
SOURCE = ROOT / "third_party" / "freefall" / "src" / "freefall" / "mcp" / "__init__.py"

class FreefallUnavailable(Exception):
    pass

def readiness(enabled: bool) -> dict:
    return {"enabled": enabled and platform.system() == "Windows",
            "runtime_installed": RUNTIME.is_file(), "source_available": SOURCE.is_file(),
            "bridge_available": BRIDGE.is_file(), "mode": "synthetic_dry_run",
            "live_control": False, "screen_capture": False, "paid_calls": False}

def run(operation: str) -> dict:
    if operation not in {"check", "demo"}:
        raise FreefallUnavailable("Only MCP discovery and the offline demo are supported.")
    if platform.system() != "Windows" or not all(p.is_file() for p in (RUNTIME, BRIDGE, SOURCE)):
        raise FreefallUnavailable("Freefall runtime or pinned source is missing on this Windows PC.")
    # No provider keys, proxy URLs, user-authored model commands or configurable executables.
    names = {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH", "PATHEXT", "COMSPEC",
             "USERPROFILE", "LOCALAPPDATA", "APPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)",
             "SYSTEMDRIVE", "HOMEDRIVE", "HOMEPATH", "NUMBER_OF_PROCESSORS"}
    env = {name: value for name, value in os.environ.items() if name.upper() in names}
    try:
        proc = subprocess.run([str(RUNTIME), "-I", "-B", str(BRIDGE), operation],
                              cwd=ROOT, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=35,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise FreefallUnavailable("Freefall could not finish the local fixture.") from exc
    if proc.returncode or len(proc.stdout) > 65536:
        raise FreefallUnavailable("Freefall MCP fixture failed. No live action was requested.")
    try:
        result = json.loads(proc.stdout.strip())
    except (json.JSONDecodeError, AttributeError) as exc:
        raise FreefallUnavailable("Unexpected Freefall response.") from exc
    if (not isinstance(result, dict) or not result.get("connected")
            or result.get("mode") != "dry-run" or result.get("provider") != "fake:demo"
            or result.get("synthetic_frame") is not True or result.get("screen_capture") is not False
            or result.get("input_executed") is not False
            or (operation == "demo" and result.get("completed") is not True)):
        raise FreefallUnavailable("Freefall did not verify the synthetic dry-run boundary.")
    return result
