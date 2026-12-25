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


@pytest.mark.parametrize('command,app', [('open Google','google'), ('open YouTube','youtube')])
def test_fixed_website_command(command, app, monkeypatch):
    monkeypatch.setattr(native.platform, 'system', lambda: 'Windows')
    opened=[]
    monkeypatch.setattr(native.os, 'startfile', lambda url: opened.append(url), raising=False)
    plan=native.parse(command)
    assert plan.action=='website' and plan.app==app
    preview=native.preview('owner',command)
    assert opened==[] and preview['url']==native.WEBSITES[app]
    result=native.confirm('owner',preview['token'])
    assert opened==[native.WEBSITES[app]] and result['launch_requested']


@pytest.mark.parametrize('command', ['open https://evil.test','open Google and type password',
    'open YouTube; open calc','open file:///c:/windows','open powershell',
    'write python code for unknown program','write python code: print('])
def test_expansion_rejects_unexpected_commands(command):
    with pytest.raises(native.NativeDesktopError):
        native.parse(command)


def test_code_file_and_note_never_inject_keys_or_execute(monkeypatch,tmp_path):
    monkeypatch.setattr(native.platform,'system',lambda:'Windows')
    saved=[]; launches=[]
    def scratch(name,text):
        target=tmp_path/name
        with target.open('x',encoding='utf-8') as f:f.write(text)
        saved.append((name,text));return target
    monkeypatch.setattr(native,'_scratch_file',scratch)
    monkeypatch.setattr(native,'_vscode_executable',lambda:tmp_path/'Code.exe')
    monkeypatch.setattr(native,'_launch',lambda exe,extra=None:launches.append((exe,extra)))
    monkeypatch.setattr(native,'WindowsInput',lambda:pytest.fail('No global keyboard input allowed here'))
    plan=native.parse('create Python hello world')
    assert plan.action=='code_file' and plan.filename=='hello_world.py'
    draft=native.preview('owner','create Python hello world')
    assert saved==[] and launches==[]
    code=native.confirm('owner',draft['token'])
    assert code['stored'] and code['syntax_valid'] and not code['code_executed']
    assert saved[0]==('hello_world.py','print("Hello, world!")\n')
    assert launches[0][1]==[str(tmp_path/'hello_world.py')]
    note=native.preview('owner','open Notepad and type hello')
    result=native.confirm('owner',note['token'])
    assert result['action']=='scratch_note' and result['characters_sent']==0
    assert (tmp_path/'note.txt').read_text()=='hello'


def test_guide_never_creates_tokens_or_runs(monkeypatch):
    monkeypatch.setattr(native,'execute',lambda p:pytest.fail('guide must never execute'))
    assert [p['action'] for p in native.guide(['open Google','create Python factorial'])]==['website','code_file']
    with pytest.raises(native.NativeDesktopError):native.guide(['open YouTube','open powershell'])
    with pytest.raises(native.NativeDesktopError):native.guide(['open Google']*6)


def test_cancel_token(client,monkeypatch):
    monkeypatch.setattr(settings,'owner_email','alice@example.com')
    monkeypatch.setattr(native,'is_local',lambda *args: True)
    monkeypatch.setattr(native,'execute',lambda p:pytest.fail('cancelled preview executed'))
    guide=client.post('/api/desktop/native/guide',json={'commands':['open Google','open YouTube']})
    assert guide.status_code==200 and guide.json()['executed'] is False
    preview=client.post('/api/desktop/native/preview',json={'command':'open VS Code'}).json()
    assert client.post('/api/desktop/native/cancel',json={'token':preview['token']}).json()=={'cancelled':True}
    assert client.post('/api/desktop/native/confirm',json={'token':preview['token']}).status_code==409


def test_unique_scratch_files(monkeypatch,tmp_path):
    monkeypatch.setattr(native,'__file__',str(tmp_path/'backend'/'friday'/'native_desktop.py'))
    (tmp_path/'backend').mkdir()
    first=native._scratch_file('note.txt','first')
    second=native._scratch_file('note.txt','second')
    assert first!=second and first.read_text()=='first' and second.read_text()=='second'
    with pytest.raises(native.NativeDesktopError):native._scratch_file('../existing.txt','bad')
