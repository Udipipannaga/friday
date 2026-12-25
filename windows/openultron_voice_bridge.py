"""Local Windows speech backend implementing OpenUltron's original TTS interface.

No upstream cloud synthesizer, microphone, wake word, or speaker ID is invoked.
"""
import base64
import io
import os
from pathlib import Path
import subprocess
import sys
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "third_party" / "openultron" / "src"))
from ultron.speech.tts import TTSBackend, TTSResult
from ultron.speech.voice_io import _frames_to_wav

MAX_TEXT = 280
SAMPLE_RATE = 16000
MAX_PCM_BYTES = SAMPLE_RATE * 2 * 60

# Text arrives on stdin as base64-encoded UTF-8, never as PowerShell source.
# Use only SynthesizeTextToStreamAsync (not SSML), with a memory buffer and no audio output.
WINRT_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime] | Out-Null
$encoded = [Console]::In.ReadToEnd().Trim()
$text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encoded))
$synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$memory = New-Object IO.MemoryStream
$stream = $null
$reader = $null
try {
    $operation = $synth.SynthesizeTextToStreamAsync($text)
    $asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'} | Select-Object -First 1
    $task = $asTask.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]).Invoke($null,@($operation))
    $task.Wait()
    $stream = $task.Result
    if ($stream.Size -le 44 -or $stream.Size -gt 1924096) { throw 'Invalid audio duration' }
    $reader = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($stream)
    $reader.CopyTo($memory)
    [Console]::Out.Write([Convert]::ToBase64String($memory.ToArray()))
} finally {
    if ($reader) { $reader.Dispose() }
    if ($stream) { $stream.Dispose() }
    $memory.Dispose()
    $synth.Dispose()
}
"""


def validate_text(text: str) -> str:
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT:
        raise ValueError("Enter 1–280 characters of text")
    if any(ord(c) < 32 and c not in "\r\n\t" for c in text):
        raise ValueError("Unsupported control character")
    return text


class WindowsLocalTTS(TTSBackend):
    backend_id = "windows_winrt_local"

    def _powershell(self) -> Path:
        return Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"

    def health(self) -> bool:
        # Component presence only; the actual synthesis is checked on demand.
        return sys.platform == "win32" and self._powershell().is_file()

    def available_voices(self) -> list[str]:
        return ["default"] if self.health() else []

    def synthesize(self, text: str, *, voice_id: str = "", speed: float = 1.0,
                   output_format: str = "wav") -> TTSResult:
        text = validate_text(text)
        if voice_id not in ("", "default") or speed != 1.0 or output_format != "wav":
            raise ValueError("Only the default local Windows voice and WAV are supported")
        if not self.health():
            raise RuntimeError("Windows speech component unavailable")
        allowed = {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH", "PATHEXT",
                   "COMSPEC", "USERPROFILE", "LOCALAPPDATA", "APPDATA",
                   "SYSTEMDRIVE", "HOMEDRIVE", "HOMEPATH"}
        env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
        command = base64.b64encode(WINRT_SCRIPT.encode("utf-16-le")).decode("ascii")
        result = subprocess.run(
            [str(self._powershell()), "-NoLogo", "-NoProfile", "-NonInteractive",
             "-EncodedCommand", command],
            input=base64.b64encode(text.encode("utf-8")), capture_output=True,
            timeout=35, check=False, shell=False, env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode or len(result.stdout) > 4 * ((MAX_PCM_BYTES + 4096) // 3 + 4):
            raise RuntimeError("Local Windows synthesis failed")
        source_audio = base64.b64decode(result.stdout.strip(), validate=True)
        with wave.open(io.BytesIO(source_audio)) as source:
            if (source.getnchannels(), source.getsampwidth(), source.getframerate()) != (1, 2, SAMPLE_RATE):
                raise RuntimeError("Unexpected Windows speech audio format")
            pcm = source.readframes(source.getnframes())
            if len(pcm) != source.getnframes() * 2:
                raise RuntimeError("Truncated Windows speech audio")
        if not 0 < len(pcm) <= MAX_PCM_BYTES or len(pcm) % 2 or not any(pcm):
            raise RuntimeError("No valid local speech audio")
        wav = _frames_to_wav([pcm], SAMPLE_RATE)
        with wave.open(io.BytesIO(wav)) as verify:
            if (verify.getnchannels(), verify.getsampwidth(), verify.getframerate(),
                    verify.getnframes()) != (1, 2, SAMPLE_RATE, len(pcm) // 2):
                raise RuntimeError("Invalid synthesized WAV")
        return TTSResult(audio=wav, format="wav", duration_seconds=len(pcm)/(2*SAMPLE_RATE),
                         voice_id="default", sample_rate=SAMPLE_RATE,
                         metadata={"backend": self.backend_id, "local_only": True})


if __name__ == "__main__":
    try:
        raw = sys.stdin.buffer.read(4 * MAX_TEXT + 1)
        if len(raw) > 4 * MAX_TEXT:
            raise ValueError("Text too large")
        result = WindowsLocalTTS().synthesize(raw.decode("utf-8"))
        sys.stdout.buffer.write(result.audio)
    except Exception:
        sys.stderr.write("Local OpenUltron speech synthesis failed.\n")
        sys.exit(1)
