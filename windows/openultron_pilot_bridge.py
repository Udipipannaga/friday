"""Parse only the pinned OpenUltron Pilot language. No upstream run() or tools."""
from pathlib import Path
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "third_party" / "openultron" / "src"))
from ultron.server import pilot_mode

OPEN = re.compile(r'open\s+(?:"(Calculator|Notepad|VS Code)"|(Calculator|Notepad|VS Code))', re.I)
TYPE = re.compile(r'type\s+"([^"\\]{1,300})"', re.I)
APPS = {"calculator": "calculator", "notepad": "notepad", "vs code": "vscode"}

def make_plan(commands: str) -> list[dict]:
    if not isinstance(commands, str) or len(commands) > 1500:
        raise ValueError("Enter up to 1500 characters.")
    lines = commands.splitlines()
    if not 1 <= len(lines) <= 5:
        raise ValueError("Enter one to five Pilot command lines.")
    steps = []
    for line in lines:
        line = line.strip()
        if not line or any(ord(ch) < 32 for ch in line):
            raise ValueError("Use one plain command per line.")
        parsed = pilot_mode.parse(line)
        if not parsed:
            raise ValueError("Unrecognised Pilot command.")
        verb, args = parsed
        if verb == "open" and OPEN.fullmatch(line):
            name = args.get("text", "").lower()
            if name not in APPS:
                raise ValueError("This application is not allowed.")
            steps.append({"app": APPS[name], "text": ""})
        elif verb == "type" and TYPE.fullmatch(line):
            if not steps or steps[-1]["app"] != "notepad" or steps[-1]["text"] or args.get("id") is not None:
                raise ValueError('Type is allowed only directly after open Notepad.')
            value = args.get("text", "")
            if not value or len(value) > 300 or any(ord(ch) < 32 for ch in value):
                raise ValueError("Note must be one plain line up to 300 characters.")
            # Never inject keys or read the foreground window: new scratch file only.
            steps[-1]["text"] = value
        else:
            raise ValueError('Only open Calculator, open Notepad, open VS Code, and type "text" after open Notepad are allowed.')
    return steps

if __name__ == "__main__":
    try:
        if sys.argv[1:] != ["preview"]:
            raise ValueError("Unknown operation.")
        payload = json.load(sys.stdin)
        steps = make_plan(payload["commands"])
        print(json.dumps({"engine": "OpenUltron Pilot", "steps": steps,
                          "mode": "explicit_preview", "executed": False}))
    except (ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}))
        sys.exit(1)
