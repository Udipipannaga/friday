import struct
from pathlib import Path
from types import SimpleNamespace
import pytest
from friday import local_voice as voice
from friday.config import settings

def header_fixture(frames=4000):
    n=frames*2
    return struct.pack('<4sI4s4sIHHIIHH4sI',b'RIFF',36+n,b'WAVE',b'fmt ',16,1,1,16000,32000,2,16,b'data',n)+bytes(n)

def test_format_and_bound():
    voice.validate_audio(header_fixture())
    for bad in (b'x'*100,header_fixture(10),header_fixture(240001),header_fixture()[:-1]):
        with pytest.raises(voice.VoiceError): voice.validate_audio(bad)

def test_configuration_private(tmp_path,monkeypatch):
    exe=tmp_path/'whisper-cli.exe';exe.touch();model=tmp_path/'ggml-base.bin';model.touch()
    cfg=SimpleNamespace(local_voice_enabled=True,origin='http://localhost:8000',whisper_cli=str(exe),whisper_model=str(model))
    from friday import native_desktop
    monkeypatch.setattr(native_desktop.platform,'system',lambda:'Windows')
    assert voice.configured(cfg,'127.0.0.1')
    assert not voice.configured(cfg,'192.168.1.10')
    cfg.origin='https://frieday.tech'
    assert not voice.configured(cfg,'127.0.0.1')

def test_subprocess_fixture(monkeypatch,tmp_path):
    cfg=SimpleNamespace(whisper_cli=str(tmp_path/'whisper-cli.exe'),whisper_model=str(tmp_path/'ggml-base.bin'))
    seen={}
    def run(args,**kwargs):
        assert kwargs['shell'] is False and kwargs['timeout']==120 and '-ng' in args and 'FRIDAY_API_KEY' not in kwargs['env']
        assert args[args.index('-l')+1]=='te'
        source=Path(args[args.index('-f')+1]);seen['folder']=source.parent
        assert source.read_bytes()==header_fixture()
        Path(args[args.index('-of')+1]+'.txt').write_text('నమస్కారం',encoding='utf-8')
        return SimpleNamespace(returncode=0)
    monkeypatch.setenv('FRIDAY_API_KEY','fixture-secret')
    monkeypatch.setattr(voice.subprocess,'run',run)
    assert voice.transcribe(cfg,header_fixture(),'te')['text']=='నమస్కారం'
    assert not seen['folder'].exists()
    with pytest.raises(voice.VoiceError):voice.transcribe(cfg,header_fixture(),'--bad')

def test_api_gates(client,monkeypatch):
    monkeypatch.setattr(settings,'owner_email','alice@example.com')
    assert not client.get('/api/voice/local/status').json()['configured']
    assert client.post('/api/voice/local/transcribe',content=header_fixture(),headers={'Content-Type':'audio/wav'}).status_code==409
    monkeypatch.setattr(voice,'configured',lambda *args:True)
    seen=[]
    monkeypatch.setattr(voice,'transcribe',lambda settings,raw,language:seen.append((raw,language)) or {'text':'fixture','audio_stored':False})
    assert client.post('/api/voice/local/transcribe?language=te',content=header_fixture(),headers={'Content-Type':'audio/wav'}).json()['text']=='fixture'
    assert seen==[(header_fixture(),'te')]
    assert client.post('/api/voice/local/transcribe',content=b'x'*(voice.MAX_AUDIO_BYTES+1),headers={'Content-Type':'audio/wav'}).status_code==413
    assert client.post('/api/voice/local/transcribe',content=header_fixture(),headers={'Content-Type':'text/plain'}).status_code==415
    monkeypatch.setattr(settings,'owner_email','bob@example.com')
    assert client.get('/api/voice/local/status').status_code==403
