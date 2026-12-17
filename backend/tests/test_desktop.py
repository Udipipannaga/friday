"""Exercise the actual MCP stdio exchange without touching a real desktop."""
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from friday import desktop, api
from friday.config import settings


def fake_skydive(tmp_path, monkeypatch):
    log = tmp_path / 'methods.txt'
    script = tmp_path / 'fake_mcp.py'
    script.write_text('''
import json, sys
log = open(sys.argv[1], 'w', encoding='utf-8')
for line in sys.stdin:
    request = json.loads(line)
    if 'id' not in request:
        continue
    method = request['method']
    name = request.get('params', {}).get('name', method)
    log.write(name + '\\n'); log.flush()
    if method == 'initialize':
        result = {'protocolVersion': '2025-06-18', 'capabilities': {}, 'serverInfo': {'name': 'fake'}}
    elif name == 'task_status':
        result = {'structuredContent': {'phase': 'idle'}}
    elif name == 'begin':
        assert request['params']['arguments']['mode'] == 'act'
        result = {'structuredContent': {'task': 'test-task', 'phase': 'working'}}
    elif name == 'observe':
        result = {'content': [{'type': 'text', 'text': '{"outcome":"ran"}'},
                              {'type': 'text', 'text': 'Notepad: button 7'},
                              {'type': 'image', 'data': 'private-image', 'mimeType': 'image/png'}]}
    elif name == 'finish':
        result = {'structuredContent': {'outcome': 'done'}}
    else:
        result = {'isError': True, 'content': []}
    sys.stdout.write(json.dumps({'jsonrpc': '2.0', 'id': request['id'], 'result': result}) + '\\n')
    sys.stdout.flush()
''', encoding='utf-8')
    original = subprocess.Popen
    seen = []
    def launch(command, **kwargs):
        seen.append((command, kwargs))
        return original([sys.executable, str(script), str(log)], **kwargs)
    monkeypatch.setattr(desktop.subprocess, 'Popen', launch)
    return log, seen


def test_read_only_mcp_exchange_and_no_screen_image(tmp_path, monkeypatch):
    log, seen = fake_skydive(tmp_path, monkeypatch)
    assert desktop.read_status(Path('ignored')) == {'phase': 'idle'}
    text = desktop.observe(Path('ignored'), 'Notepad')
    assert 'Notepad: button 7' in text and 'private-image' not in text
    assert log.read_text().splitlines() == ['initialize', 'begin', 'observe', 'finish']
    assert seen[0][0][-4:] == ['ignored', '--mcp', '--tools', 'drive']
    assert all('FRIDAY_API_KEY' not in kwargs['env'] for _, kwargs in seen)


def test_arbitrary_mcp_action_is_rejected_before_sending(tmp_path, monkeypatch):
    log, _ = fake_skydive(tmp_path, monkeypatch)
    with desktop.SkydiveMCP(Path('ignored')) as client:
        with pytest.raises(desktop.DesktopUnavailable, match='does not permit'):
            client.tool('act', {'code': "computer.app('Mail').click()"})
    assert log.read_text().splitlines() == ['initialize']


def test_hosted_and_non_owner_requests_cannot_observe(monkeypatch):
    with pytest.raises(HTTPException) as denied:
        api.desktop_status(SimpleNamespace(email='member@example.com'))
    assert denied.value.status_code == 403
    monkeypatch.setattr(settings, 'owner_email', 'alice@example.com')
    owner = SimpleNamespace(email='alice@example.com')
    state = api.desktop_status(owner)
    assert state['enabled'] is False and state['task'] is None
    with pytest.raises(HTTPException) as blocked:
        api.desktop_observe(api.DesktopObserveInput(app='Notepad'), owner)
    assert blocked.value.status_code == 409
    with pytest.raises(ValidationError):
        api.DesktopObserveInput(app="x'); delete()")

