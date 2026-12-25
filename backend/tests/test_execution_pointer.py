"""Synthetic marker protocol tests. Never start Win32 overlay or real desktop actions."""
from io import StringIO
from unittest import TestCase
from unittest.mock import patch,Mock
from friday import execution_pointer as pointer, native_desktop as native

class FakeProcess:
    def __init__(self,lines):
        self.stdout=StringIO(lines);self.stdin=StringIO();self.done=False
    def poll(self):return 0 if self.done else None
    def wait(self,timeout=None):self.done=True;return 0
    def terminate(self):self.done=True
    def kill(self):self.done=True

class PointerTests(TestCase):
    def test_marker_fixture_protocol(self):
        proc=FakeProcess('{"ready":true}\n{"finished":true,"target_verified":true}\n')
        dispatch=Mock(return_value={'launch_requested':True,'stored':True,'scratch_path':'PRIVATE_FIXTURE','editor':'notepad.exe'})
        with patch.object(pointer,'available',return_value=True),patch.object(pointer.subprocess,'Popen',return_value=proc):
            result=pointer.execute_visible(native.Plan('notepad','PRIVATE_TEXT'),dispatch)
        dispatch.assert_called_once()
        self.assertTrue(result['target_window_verified'])
        self.assertNotIn('PRIVATE',proc.stdin.getvalue())
        self.assertFalse(result['pointer_injected_input'])
    def test_marker_unavailable_no_action(self):
        proc=FakeProcess('{"error":"fixture"}\n')
        dispatch=Mock()
        with patch.object(pointer,'available',return_value=True),patch.object(pointer.subprocess,'Popen',return_value=proc),self.assertRaises(pointer.ExecutionPointerError):
            pointer.execute_visible(native.Plan('calculator'),dispatch)
        dispatch.assert_not_called()
    def test_owner_confirmation_only_and_once(self):
        preview=native.preview('owner-fixture','open Calculator')
        with patch.object(pointer,'execute_visible',return_value={'launch_requested':True}) as m:
            with self.assertRaises(native.NativeDesktopError):native.confirm('wrong-fixture',preview['token'],visual=True)
            m.assert_not_called()
            native.confirm('owner-fixture',preview['token'],visual=True)
            with self.assertRaises(native.NativeDesktopError):native.confirm('owner-fixture',preview['token'],visual=True)
            m.assert_called_once()
    def test_default_keeps_existing_engine(self):
        preview=native.preview('owner-fixture','open Calculator')
        with patch.object(native,'execute',return_value={'launch_requested':True}) as m,patch.object(pointer,'execute_visible') as visible:
            native.confirm('owner-fixture',preview['token']);m.assert_called_once();visible.assert_not_called()
