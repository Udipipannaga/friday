import json
from types import SimpleNamespace
import pytest
from friday import native_desktop, freefall_engine
from friday.config import settings

def test_engine_restricted_routes(client, monkeypatch):
    monkeypatch.setattr(settings,"owner_email","alice@example.com")
    monkeypatch.setattr(settings,"freefall_engine_enabled",False)
    assert client.post("/api/desktop/freefall/demo",json={}).status_code==409
    monkeypatch.setattr(native_desktop,"is_local",lambda *a: True)
    calls=[]
    monkeypatch.setattr(freefall_engine,"run",lambda op:calls.append(op) or {"connected":True})
    assert client.post("/api/desktop/freefall/check",json={}).status_code==200
    assert client.post("/api/desktop/freefall/demo",json={}).status_code==200
    assert calls==["check","demo"]
    monkeypatch.setattr(settings,"owner_email","someone@example.com")
    assert client.get("/api/desktop/freefall/status").status_code==403
    assert client.post("/api/desktop/freefall/demo",json={}).status_code==403

def test_engine_subprocess_fixed_and_no_keys(monkeypatch,tmp_path):
    monkeypatch.setattr(freefall_engine.platform,"system",lambda:"Windows")
    for name in ("RUNTIME","BRIDGE","SOURCE"):
        p=tmp_path/name;p.write_text("fixture");monkeypatch.setattr(freefall_engine,name,p)
    monkeypatch.setenv("OPENAI_API_KEY","secret-test-fixture")
    monkeypatch.setenv("FREEFALL_PROVIDER","cloud")
    good={"connected":True,"mode":"dry-run","provider":"fake:demo","synthetic_frame":True,
          "screen_capture":False,"input_executed":False,"completed":True}
    def runner(args,**kwargs):
        assert args[-1]=="demo" and args[1:3]==["-I","-B"]
        assert "OPENAI_API_KEY" not in kwargs["env"] and "FREEFALL_PROVIDER" not in kwargs["env"]
        return SimpleNamespace(returncode=0,stdout=json.dumps(good))
    monkeypatch.setattr(freefall_engine.subprocess,"run",runner)
    assert freefall_engine.run("demo")["completed"]
    good["input_executed"]=True
    with pytest.raises(freefall_engine.FreefallUnavailable):freefall_engine.run("demo")
    with pytest.raises(freefall_engine.FreefallUnavailable):freefall_engine.run("act")

