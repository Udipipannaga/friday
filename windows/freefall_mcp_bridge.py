"""FRIDAY's private connection to the pinned Freefall MCP runtime.

No real screen, microphone, network provider or OS input in this fixture.
Uses the real upstream MCP server, Session, planner and policy.
"""
import asyncio
from io import BytesIO
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from freefall.config import Config
from freefall.mcp import build
from freefall.server.session import Session
from freefall.types import Frame
from mcp.shared.memory import create_connected_server_and_client_session

class SimulatedClient:
    def __init__(self):
        self.events = []
        self.commands = []
        self.session = None
    async def send(self, data):
        if isinstance(data, str):
            event = json.loads(data)
            if event["type"] == "computer.commands":
                for command in event['data']['cmds']:
                    if command.get('mode') != 'dry-run' or self.session.mode != 'dry-run':
                        raise RuntimeError('Simulated client refuses all non-dry-run commands')
                    # This is the entire client: it acknowledges simulated lines,
                    # and never imports or calls a Windows input API.
                    self.commands.append(command['line'])
                    self.session.resolve(command['cmd_id'], {'cmd_id':command['cmd_id'],
                        'ok':True, 'at':self.session.clock.now()})
                    self.session.ring.push(Frame(self.image, 640, 360, self.session.clock.now(),
                        label='FRIDAY simulated desktop'))
            self.events.append(event["type"])

def unpack(result):
    if result.isError:
        raise RuntimeError("Freefall MCP request failed")
    if result.structuredContent is not None:
        return result.structuredContent
    return json.loads(result.content[0].text)

async def main(operation):
    if operation not in {"check", "demo"}:
        raise ValueError("Unsupported operation")
    with TemporaryDirectory(prefix="friday-freefall-demo-") as data:
        cfg = Config(provider="fake:demo", decider="local", stt="fake:search",
                     dry_run=True, confirmations=True, drive_allowed=False,
                     log_sessions=False, app_notes=False, pointer="", grounder="",
                     max_seconds=15, data_dir=data, runs_dir=str(Path(data) / "runs"))
        wire = SimulatedClient()
        session = Session(cfg, ws=wire)
        wire.session = session
        session.mode = "dry-run"
        session.modes = {"dry-run"}
        session.platform = "windows"
        picture = BytesIO()
        Image.new("RGB", (640, 360), "white").save(picture, "JPEG")
        wire.image = picture.getvalue()
        session.ring.push(Frame(wire.image, 640, 360, session.clock.now(),
                                label="FRIDAY simulated desktop"))
        try:
            async with create_connected_server_and_client_session(build(session)) as client:
                tools = sorted(t.name for t in (await client.list_tools()).tools)
                result = {"connected": True, "engine": "Freefall v0.3.1", "tools": tools,
                          "mode": "dry-run", "synthetic_frame": True,
                          "screen_capture": False, "provider": "fake:demo", "input_executed": False}
                if operation == "demo":
                    payload = unpack(await client.call_tool("freefall_run_task",
                        {"text":"FRIDAY offline desktop demonstration", "mode":"dry-run",
                         "provider":"fake:demo", "decider":"local"}))
                    task_id = payload.get("id", payload.get("task_id"))
                    if task_id is None:
                        raise RuntimeError("Freefall did not return a task ID")
                    async with asyncio.timeout(18):
                        while True:
                            last = unpack(await client.call_tool("freefall_task_status", {"id":task_id}))
                            if last.get("outcome") in {"completed","stopped","needs_input"}:
                                break
                            await asyncio.sleep(0.1)
                    result.update(task=last, completed=last.get("outcome")=="completed",
                                  events=len(wire.events), planned_lines=wire.commands, input_executed=False)
                    if not result["completed"]:
                        raise RuntimeError("Dry-run fixture did not complete")
                return result
        finally:
            await session.close()

if __name__ == "__main__":
    try:
        print(json.dumps(asyncio.run(main(sys.argv[1])), ensure_ascii=True), flush=True)
    except Exception as exc:
        print(json.dumps({"connected":False,"error":str(exc)[:250]}), flush=True)
        raise SystemExit(1)
