"""Real local speech smoke test; synthetic text only, no playback or microphone."""
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import wave
import subprocess

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from friday import openultron_voice as voice

ORIGIN = "http://127.0.0.1:8000"
PEER = "127.0.0.1"


class OpenUltronVoiceTest(unittest.TestCase):
    def test_boundary(self):
        self.assertFalse(voice.readiness(False, ORIGIN, PEER)["available"])
        self.assertFalse(voice.readiness(True, "https://example.invalid", PEER)["available"])
        self.assertFalse(voice.readiness(True, ORIGIN, "192.0.2.1")["available"])
        with self.assertRaises(voice.OpenUltronVoiceError):
            voice.synthesize(False, ORIGIN, PEER, "Never run")

    @unittest.skipUnless(sys.platform == "win32", "Windows native synthesis only")
    def test_local_fixture(self):
        self.assertTrue(voice.readiness(True, ORIGIN, PEER)["available"])
        for invalid in ("", "x" * 281, "a\x00b"):
            with self.assertRaises(voice.OpenUltronVoiceError):
                voice.synthesize(True, ORIGIN, PEER, invalid)
        wav = voice.synthesize(True, ORIGIN, PEER, "FRIDAY is ready. OpenUltron speech test.")
        with wave.open(io.BytesIO(wav)) as audio:
            self.assertEqual((audio.getnchannels(), audio.getsampwidth(), audio.getframerate()),
                             (1, 2, 16000))
            pcm = audio.readframes(audio.getnframes())
            self.assertTrue(any(pcm))
            self.assertGreater(len(pcm), 2000)
        print("Real WAV size:", len(wav), "bytes, no audio played.")

    @unittest.skipUnless(sys.platform == "win32", "Windows native synthesis only")
    def test_reject_invalid_audio(self):
        with patch.object(voice.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"garbage", b"")):
            with self.assertRaises(voice.OpenUltronVoiceError):
                voice.synthesize(True, ORIGIN, PEER, "Never run")


if __name__ == "__main__":
    unittest.main(verbosity=2)
