"""FRIDAY's private text-only bridge to the pinned OpenUltron engine.

Only the Ollama source component is used. Full desktop package not installed.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "third_party" / "openultron" / "src"))

import httpx
from ultron.core.types import Message, Role
from ultron.engine.ollama import OllamaEngine

HOST = "http://127.0.0.1:11434"
MODEL = "qwen2.5:1.5b"


def generate(messages, *, fixture=False):
    if not isinstance(messages, list) or not 1 <= len(messages) <= 32:
        raise ValueError("Invalid conversation")
    if any(not isinstance(m, dict) or set(m) != {"role", "content"}
           or m["role"] not in ("system", "user", "assistant")
           or not isinstance(m["content"], str) for m in messages):
        raise ValueError("Only text chat is supported")
    if sum(len(m["content"]) for m in messages) > 8000:
        raise ValueError("Local context is too long")
    engine = OllamaEngine(host=HOST, timeout=60)
    engine._client.close()

    def validate(response):
        if response.status_code != 200:
            return
        response.read()
        data = response.json()
        message = data.get("message") or {}
        if (data.get("done") is not True or data.get("done_reason") == "length"
                or data.get("error") or message.get("tool_calls")
                or data.get("model") != MODEL):
            raise ValueError("Incomplete or non-text response")

    def fixture_response(request):
        body = json.loads(request.content)
        assert str(request.url) == HOST + "/api/chat"
        assert body["model"] == MODEL and body["stream"] is False
        assert body["options"]["num_ctx"] == 2048
        assert body["options"]["num_predict"] == 512
        assert not body.get("tools")
        return httpx.Response(200, json={"model": MODEL, "done": True,
            "message": {"content": "OpenUltron engine fixture passed."},
            "prompt_eval_count": 3, "eval_count": 6})

    engine._client = httpx.Client(base_url=HOST, timeout=60,
        trust_env=False, follow_redirects=False,
        event_hooks={"response": [validate]},
        transport=httpx.MockTransport(fixture_response) if fixture else None)
    try:
        result = engine.generate([Message(role=Role(m["role"]), content=m["content"])
                                  for m in messages], model=MODEL, max_tokens=512,
                                 num_ctx=2048)
    finally:
        engine.close()
    text = result.get("content")
    if not isinstance(text, str) or not text.strip() or len(text) > 80000:
        raise ValueError("Invalid text response")
    return {"text": text, "model": MODEL, "engine": "OpenUltron",
            "fixture": fixture, "usage": result.get("usage") or {}}


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["selftest"]:
            result = generate([{"role": "user", "content": "Check engine."}], fixture=True)
        elif sys.argv[1:] == ["chat"]:
            result = generate(json.load(sys.stdin))
        else:
            raise ValueError("Unknown operation")
        print(json.dumps(result))
    except Exception:
        print(json.dumps({"error": "OpenUltron text engine unavailable; check local Ollama and model."}))
        sys.exit(1)
