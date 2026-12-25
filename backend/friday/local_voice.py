"""Opt-in Windows-local Whisper dictation. Never sends audio to cloud."""
from pathlib import Path
import os
import struct
import subprocess
import tempfile
import threading
from .native_desktop import is_local

MAX_SECONDS=15
SAMPLE_RATE=16000
MAX_AUDIO_BYTES=44+MAX_SECONDS*SAMPLE_RATE*2
_lock=threading.Lock()

class VoiceError(Exception): pass

def configured(settings, peer):
    if not is_local(settings.local_voice_enabled, settings.origin, peer): return False
    exe=Path(settings.whisper_cli) if settings.whisper_cli else None
    model=Path(settings.whisper_model) if settings.whisper_model else None
    return bool(exe and model and exe.is_absolute() and model.is_absolute() and
                exe.name.lower()=='whisper-cli.exe' and exe.is_file() and model.suffix.lower()=='.bin' and model.is_file())

def validate_audio(raw):
    if not 44<len(raw)<=MAX_AUDIO_BYTES or raw[:4]!=b'RIFF' or raw[8:16]!=b'WAVEfmt ' or raw[36:40]!=b'data':
        raise VoiceError('Expected a single PCM WAV recording up to 15 seconds.')
    rib=struct.unpack_from('<I',raw,4)[0]
    fmt=struct.unpack_from('<IHHIIHH',raw,16)
    size=struct.unpack_from('<I',raw,40)[0]
    if rib!=len(raw)-8 or size!=len(raw)-44 or size%2 or fmt!=(16,1,1,16000,32000,2,16):
        raise VoiceError('Expected 16 kHz mono 16-bit PCM WAV.')
    if not SAMPLE_RATE//5<=size//2<=MAX_SECONDS*SAMPLE_RATE:
        raise VoiceError('Record between 0.2 and 15 seconds.')

def transcribe(settings, raw, language):
    if language not in {'auto','en','te'}: raise VoiceError('Unsupported dictation language.')
    validate_audio(raw)
    if not _lock.acquire(blocking=False): raise VoiceError('A local transcription is already running.')
    try:
        exe=Path(settings.whisper_cli); model=Path(settings.whisper_model)
        with tempfile.TemporaryDirectory(prefix='friday-voice-') as folder:
            source=Path(folder)/'recording.wav'; target=Path(folder)/'transcript'
            source.write_bytes(raw)
            allowed=('PATH','PATHEXT','SYSTEMROOT','WINDIR','USERPROFILE','LOCALAPPDATA','APPDATA','TEMP','TMP')
            env={key:os.environ[key] for key in allowed if key in os.environ}
            args=[str(exe),'-m',str(model),'-f',str(source),'-l',language,'-otxt','-of',str(target),'-nt','-np','-ng','-t','2']
            try:
                result=subprocess.run(args,shell=False,env=env,cwd=folder,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                      timeout=120,check=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            except (OSError,subprocess.TimeoutExpired) as exc: raise VoiceError('Local transcription could not finish. Check Whisper installation or use a shorter clip.') from exc
            if result.returncode: raise VoiceError('Local Whisper rejected the recording or model.')
            output=target.with_suffix('.txt')
            if not output.is_file() or output.stat().st_size>24000: raise VoiceError('No bounded transcript returned.')
            try: text=output.read_text(encoding='utf-8').strip()
            except (OSError,UnicodeError) as exc: raise VoiceError('Unreadable transcript.') from exc
            if len(text)>8000: raise VoiceError('Transcript exceeded the input limit.')
            return {'text':text,'engine':'whisper.cpp','audio_stored':False}
    finally: _lock.release()
