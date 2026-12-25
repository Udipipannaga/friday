"""No live user desktop observation: fixture parser and mocked child protocol."""
import io
import json
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
from friday import freefall_teach as teach


class FakeProcess:
    def __init__(self,events):
        self.stdout=io.StringIO("".join(json.dumps(e)+"\n" for e in events))
    def poll(self):return 0
    def wait(self,timeout=None):return 0


def session(owner="synthetic-owner"):
    control=Path(tempfile.mkdtemp(prefix="friday-teach-test-"))/"stop"
    return {"id":"synthetic-session","owner":owner,"phase":"starting","seconds":60,
            "stop_file":control,"steps":[],"worker_done":False,"marker_ready":False}


class TeachTests(unittest.TestCase):
    def test_actual_cli_fixture(self):
        if not teach.status()["available"]:self.skipTest("Portable Windows component unavailable")
        r=subprocess.run([str(teach.PYTHON),"-I","-B",str(teach.VISUAL),"fixture"],
                         capture_output=True,text=True,encoding="utf-8",timeout=10,check=True)
        ready,finished=[json.loads(line) for line in r.stdout.splitlines()]
        self.assertEqual(ready,{"type":"ready","synthetic":True})
        self.assertEqual(finished["apps"],["calculator","notepad","vscode","edge"])
        self.assertTrue(finished["synthetic"])

    def test_mock_worker_owner_save_and_cancel(self):
        s=session()
        folder=Path(tempfile.mkdtemp(prefix="friday-teach-save-test-"))
        events=[{"type":"ready","synthetic":False},
                {"type":"finished","synthetic":False,"apps":["calculator","edge","vscode"],"reason":"stopped"}]
        with patch.object(teach,"_pending",s),patch.object(teach,"PRIVATE",folder),patch.object(teach.subprocess,"Popen",return_value=FakeProcess(events)):
            teach._worker(s)
            self.assertEqual(s["phase"],"review")
            self.assertTrue(s["worker_done"])
            self.assertFalse(s["marker_ready"])
            self.assertIsNone(s["steps"][1]["command"])
            self.assertEqual(list(folder.iterdir()),[])
            with self.assertRaises(teach.TeachError):teach.state("wrong-owner",s["id"])
            with self.assertRaises(teach.TeachError):teach.add_example(s["owner"],s["id"],"open Google")
            r=teach.add_example(s["owner"],s["id"],"create Python hello world")
            self.assertEqual(r["steps"][-1]["kind"],"manual_code")
            self.assertEqual(list(folder.iterdir()),[])
            saved=teach.save(s["owner"],s["id"])
            self.assertEqual(saved["phase"],"saved")
            guides=teach.list_saved(s["owner"])["guides"]
            self.assertEqual(len(guides),1)
            self.assertEqual(guides[0]["guide_id"],saved["guide_id"])
            self.assertEqual(teach.list_saved("wrong-owner")["guides"],[])
            # Exact test-created file + empty directories only; no recursive deletion.
            private=teach._folder(s["owner"])
            (private/(saved["guide_id"]+".json")).unlink();private.rmdir()
        folder.rmdir()

    def test_fails_closed_on_indicator_failure(self):
        s=session()
        events=[{"type":"ready","synthetic":False},
                {"type":"finished","synthetic":False,"apps":["notepad"],"reason":"indicator_unavailable"}]
        with patch.object(teach,"_pending",s),patch.object(teach.subprocess,"Popen",return_value=FakeProcess(events)):
            teach._worker(s)
            self.assertEqual(teach.state(s["owner"],s["id"])["phase"],"failed")
            self.assertEqual(s["steps"],[])
            with self.assertRaises(teach.TeachError):teach.save(s["owner"],s["id"])
        s=session()
        with patch.object(teach,"_pending",s),patch.object(teach.subprocess,"Popen",return_value=FakeProcess([])):
            teach._worker(s)
            self.assertEqual(s["phase"],"failed")
            self.assertEqual(s["steps"],[])

    def test_stop_cancel_and_limit(self):
        s=session()
        with patch.object(teach,"_pending",s):
            stopped=teach.stop(s["owner"],s["id"])
            self.assertEqual(stopped["phase"],"stopping")
            self.assertFalse(stopped["visible_marker"])
            self.assertTrue(s["stop_file"].exists())
            self.assertEqual(teach.cancel(s["owner"],s["id"])["phase"],"cancelled")
            with self.assertRaises(teach.TeachError):teach.start(s["owner"],121)
            with self.assertRaises(teach.TeachError):teach.save(s["owner"],s["id"])
            s["stop_file"].unlink();s["stop_file"].parent.rmdir()

    def test_expired_review(self):
        s=session();s.update(phase="review",finished_at=time.monotonic()-teach.REVIEW_TTL-1,worker_done=True)
        with patch.object(teach,"_pending",s):
            with self.assertRaises(teach.TeachError):teach.state(s["owner"],s["id"])
        s["stop_file"].parent.rmdir()
