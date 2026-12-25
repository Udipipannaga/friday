"""Pilot validation tests avoid live desktop action, network, or personal data."""
import unittest
from unittest.mock import patch
from friday import openultron_pilot as pilot
from friday import native_desktop


class PilotTests(unittest.TestCase):
    def test_parser_and_confirmation(self):
        if not pilot.status()["available"]:
            self.skipTest("Pinned Windows Pilot source/runtime not installed.")
        with patch.object(native_desktop, "execute", return_value={"launch_requested": True}) as action:
            plan = pilot.preview("synthetic-owner", 'open Calculator\nopen Notepad\ntype "Synthetic note"')
            self.assertEqual([p["app"] for p in plan["steps"]], ["calculator", "notepad"])
            self.assertEqual(plan["steps"][1]["action"], "scratch_note")
            self.assertFalse(plan["executed"])
            action.assert_not_called()
            with self.assertRaises(pilot.PilotError):
                pilot.confirm("another-owner", plan["token"])
            result = pilot.confirm("synthetic-owner", plan["token"])
            self.assertEqual(result["status"], "dispatched")
            self.assertEqual(action.call_count, 2)
            self.assertEqual(action.call_args_list[1].args[0].text, "Synthetic note")
            with self.assertRaises(pilot.PilotError):
                pilot.confirm("synthetic-owner", plan["token"])

    def test_rejects_arbitrary_commands(self):
        if not pilot.status()["available"]:
            self.skipTest("Pinned Windows Pilot source/runtime not installed.")
        for command in ['open powershell', 'press ctrl+t', 'click "Save"', 'type "no"',
                        'open https://example.com', 'open Calculator\ntype "123"',
                        'open Notepad\ntype "one"\ntype "two"',
                        'open "Calculator" and press enter']:
            with self.subTest(command=command):
                with self.assertRaises(pilot.PilotError):
                    pilot.preview("synthetic-owner", command)

    def test_cancel_and_partial(self):
        plans = (native_desktop.Plan("notepad"), native_desktop.Plan("calculator"))
        with patch.object(pilot, "_parse", return_value=plans):
            first = pilot.preview("synthetic-owner", "unused")
            self.assertTrue(pilot.cancel("synthetic-owner", first["token"])["cancelled"])
            with self.assertRaises(pilot.PilotError):
                pilot.confirm("synthetic-owner", first["token"])
            second = pilot.preview("synthetic-owner", "unused")
            with patch.object(native_desktop, "execute", side_effect=[{"launch_requested": False},
                                                                      {"launch_requested": True}]) as action:
                self.assertEqual(pilot.confirm("synthetic-owner", second["token"])["status"], "partial")
                action.assert_called_once()
