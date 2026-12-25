"""Tests only use a synthetic identity and mock worker; no recording or DB writes."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from fastapi import HTTPException
from pydantic import ValidationError
from friday import api

class TeachRoutes(unittest.TestCase):
    def setUp(self):
        self.owner = SimpleNamespace(email=api.settings.owner_email.strip().lower())
        self.req = SimpleNamespace(client=SimpleNamespace(host='127.0.0.1'))
    def test_disallowed_owner_never_calls_worker(self):
        with patch.object(api.freefall_teach, 'start') as start, self.assertRaises(HTTPException) as exc:
            api.teach_start(api.TeachStart(seconds=10), self.req, SimpleNamespace(email='other@example.invalid'))
        self.assertEqual(exc.exception.status_code,403); start.assert_not_called()
    def test_remote_and_disabled_fail_closed(self):
        with patch.object(api.native_desktop, 'is_local', return_value=False), patch.object(api.freefall_teach,'start') as start, self.assertRaises(HTTPException):
            api.teach_start(api.TeachStart(seconds=10), self.req,self.owner)
        start.assert_not_called()
    def test_opt_in_dispatch(self):
        with patch.object(api.native_desktop,'is_local',return_value=True), patch.object(api.freefall_teach,'start',return_value={'phase':'starting'}) as start:
            self.assertEqual(api.teach_start(api.TeachStart(seconds=10),self.req,self.owner),{'phase':'starting'})
            start.assert_called_once_with(self.owner.email,10)
    def test_limits(self):
        for n in [0,9,121,True,'60']:
            with self.assertRaises(ValidationError): api.TeachStart(seconds=n)
    def test_service_error(self):
        with patch.object(api.native_desktop,'is_local',return_value=True),patch.object(api.freefall_teach,'save',side_effect=api.freefall_teach.TeachError('review first')),self.assertRaises(HTTPException) as exc:
            api.teach_save(api.TeachSession(session_id='fixture'),self.req,self.owner)
        self.assertEqual(exc.exception.status_code,409)
