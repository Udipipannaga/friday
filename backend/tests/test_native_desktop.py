from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from friday import api, native_desktop as native
from friday.config import settings


@pytest.mark.parametrize('command,app,text', [
    ('Open Notepad', 'notepad', ''), ('open calculator', 'calculator', ''),
    ('Open Notepad and type Hello తెలుగు', 'notepad', 'Hello తెలుగు'),
    ('type hello; not a command', 'notepad', 'hello; not a command'),
])
def test_grammar(command, app, text):
    assert native.parse(command) == native.Plan(app,text)


@pytest.mark.parametrize('command', ['open powershell', 'open Notepad and delete files',
    'open calculator and type 1', 'click pay', 'type a\nb', 'open cmd', 'x'*301])
def test_reject(command):
    with pytest.raises(native.NativeDesktopError):
        native.parse(command)


def test_one_use_owner_bound(monkeypatch):
    executed=[]
    monkeypatch.setattr(native, 'execute', lambda plan: executed.append(plan) or {'ok':True})
    preview=native.preview('owner', 'open Notepad and type hello')
    with pytest.raises(native.NativeDesktopError): native.confirm('stranger', preview['token'])
    assert executed == []
    assert native.confirm('owner', preview['token']) == {'ok':True}
    with pytest.raises(native.NativeDesktopError): native.confirm('owner', preview['token'])
    assert executed == [native.Plan('notepad','hello')]


def test_expiry_and_replacement(monkeypatch):
    monkeypatch.setattr(native.time,'monotonic',lambda:10)
    first=native.preview('owner','open Notepad')
    second=native.preview('owner','open Calculator')
    with pytest.raises(native.NativeDesktopError): native.confirm('owner',first['token'])
    monkeypatch.setattr(native.time,'monotonic',lambda:71)
    with pytest.raises(native.NativeDesktopError): native.confirm('owner',second['token'])


def test_local_gate(monkeypatch):
    monkeypatch.setattr(native.platform,'system',lambda:'Windows')
    assert native.is_local(True,'http://localhost:8000','127.0.0.1')
    assert not native.is_local(False,'http://localhost:8000','127.0.0.1')
    assert not native.is_local(True,'https://frieday.tech','127.0.0.1')
    assert not native.is_local(True,'http://localhost:8000','192.168.1.1')
    monkeypatch.setattr(native.platform,'system',lambda:'Linux')
    assert not native.is_local(True,'http://localhost:8000','127.0.0.1')


def test_api_route_gate(client, monkeypatch):
    monkeypatch.setattr(settings,'owner_email','alice@example.com')
    # Test client is not loopback or Windows.
    assert client.get('/api/desktop/native/status').json()['enabled'] is False
    assert client.post('/api/desktop/native/preview',json={'command':'open Notepad'}).status_code == 409
    monkeypatch.setattr(settings,'owner_email','other@example.com')
    assert client.get('/api/desktop/native/status').status_code == 403


def test_api_preview_confirm_fixture(client, monkeypatch):
    monkeypatch.setattr(settings,'owner_email','alice@example.com')
    monkeypatch.setattr(native,'is_local',lambda *args:True)
    executed=[]
    monkeypatch.setattr(native,'execute',lambda plan: executed.append(plan) or {'ok':True})
    draft=client.post('/api/desktop/native/preview',json={'command':'open Notepad and type hello'})
    assert draft.status_code == 200 and not executed
    token=draft.json()['token']
    assert client.post('/api/desktop/native/confirm',json={'token':token}).json() == {'ok':True}
    assert client.post('/api/desktop/native/confirm',json={'token':token}).status_code == 409
    assert executed == [native.Plan('notepad','hello')]


def test_unicode_adaptation():
    assert [(e.ki.wScan,e.ki.dwFlags) for e in native.unicode_events('A')] == [(65,4),(65,6)]
    assert [e.ki.wScan for e in native.unicode_events('😀')] == [0xD83D,0xD83D,0xDE00,0xDE00]


def test_trusted_notepad(monkeypatch):
    monkeypatch.setenv('SystemRoot',r'C:\Windows')
    monkeypatch.setenv('ProgramFiles',r'C:\Program Files')
    assert native._trusted_notepad(r'C:\Windows\System32\notepad.exe')
    assert native._trusted_notepad(r'C:\Program Files\WindowsApps\Microsoft.WindowsNotepad_11.1_x64__8wekyb3d8bbwe\Notepad\Notepad.exe')
    assert not native._trusted_notepad(r'C:\Users\User\notepad.exe')
    assert not native._trusted_notepad(r'C:\Program Files\WindowsApps\Microsoft.WindowsNotepad_fake\Notepad\Notepad.exe')
