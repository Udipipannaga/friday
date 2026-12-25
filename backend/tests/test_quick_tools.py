"""Explicit local tools tests; no model/provider or actual account database."""
import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from types import SimpleNamespace
from fastapi import HTTPException
from friday import quick_tools as q, api

class QuickToolTests(unittest.TestCase):
    def test_real_pinned_arithmetic(self):
        self.assertEqual(q.run('calculate 12 + 30')['text'],'42')
        self.assertEqual(q.run('calc sqrt(144)')['text'],'12')
        self.assertEqual(q.run('calculate 2^8')['text'],'256')
    def test_dangerous_or_unbounded_arithmetic_fails(self):
        for s in ('calculate 1 / 0','calculate 2 ^ 50000000','calculate 2 ^ (2^10)','calculate factorial(10000000)','calculate __import__("os")','calculate (1).__class__','calculate 1e999','calculate 99999999999999'):
            with self.subTest(s=s),self.assertRaises(q.QuickToolError):q.run(s)
    def test_clock_and_date_exact(self):
        mock=lambda:datetime(2026,12,25,8,30,0,tzinfo=timezone.utc)
        self.assertIn('08:30:00',q.run('what time is it',clock=mock)['text'])
        self.assertEqual(q.run('date today',clock=mock)['text'],'Friday, 25 December 2026')
        with self.assertRaises(q.QuickToolError):q.run('what time is it and email someone')
    def test_aggregate_schema_no_process_names(self):
        metrics=q.system_status()
        self.assertEqual(set(metrics),{'cpu_percent','memory_used_percent','memory_available_gib','memory_total_gib','system_disk_free_gib','system_disk_total_gib'})
        self.assertTrue(0<=metrics['cpu_percent']<=100)
        reply=q.run('system status',status=lambda:metrics)
        self.assertFalse(reply['model_calls'])
        self.assertNotIn('\\',reply['text'])
    def test_local_owner_only_and_no_provider(self):
        req=SimpleNamespace(client=SimpleNamespace(host='127.0.0.1'))
        owner=SimpleNamespace(email=api.settings.owner_email.strip().lower())
        body=api.QuickToolInput(command='calculate 12 + 30')
        with patch.object(q,'run') as run, self.assertRaises(HTTPException):
            api.quick_tools_run(body,req,SimpleNamespace(email='fixture@example.invalid'))
        run.assert_not_called()
        with patch.object(api.native_desktop,'is_local',return_value=False),patch.object(q,'run') as run,self.assertRaises(HTTPException):
            api.quick_tools_run(body,req,owner)
        run.assert_not_called()
        with patch.object(api.native_desktop,'is_local',return_value=True),patch.object(api.providers,'get_provider',side_effect=AssertionError('provider not allowed')):
            self.assertEqual(api.quick_tools_run(body,req,owner)['text'],'42')
