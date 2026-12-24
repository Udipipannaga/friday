"""FRIDAY's small, owner-confirmed Windows instant-command engine.

The no-model instant grammar and Unicode SendInput design are adapted from
Freefall v0.3.1 (88520b21), MIT, © 2026 Freefall contributors. License:
docs/third-party/Freefall-LICENSE.txt. This is intentionally not Freefall's
unrestricted planner: only Notepad/Calculator launch and plain Notepad text.
"""
from dataclasses import dataclass
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import platform
import re
import secrets
import subprocess
import threading
import time
from urllib.parse import urlsplit


class NativeDesktopError(Exception):
    pass


@dataclass(frozen=True)
class Plan:
    app: str
    text: str = ''

    def as_dict(self):
        return {'app': self.app, 'text': self.text, 'mode': 'explicit_preview',
                'requires_focus': bool(self.text)}


# Adapted from Freefall's exact-match instant grammar, narrowed to two apps.
# The captured payload is literal text, not another command or shell string.
_OPEN = re.compile(r'^(?:please\s+)?open\s+(notepad|calculator)(?:\s+and\s+type\s+(.+))?$', re.I)
_TYPE = re.compile(r'^(?:please\s+)?type\s+(.+)$', re.I)


def parse(command: str) -> Plan:
    if len(command) > 300 or any(ord(ch) < 32 for ch in command):
        raise NativeDesktopError('Enter one line, up to 300 characters.')
    command = command.strip()
    match = _OPEN.fullmatch(command)
    if match:
        app, text = match.group(1).lower(), match.group(2) or ''
        if app == 'calculator' and text:
            raise NativeDesktopError('Typing is restricted to Notepad.')
        return Plan(app, text)
    match = _TYPE.fullmatch(command)
    if match:
        return Plan('notepad', match.group(1))
    raise NativeDesktopError('Try “open Notepad”, “open Calculator”, or “open Notepad and type hello”. Other commands are not enabled.')


def is_local(enabled: bool, origin: str, peer: str | None) -> bool:
    # Do not enable in a hosted process, via a reverse proxy, or outside Windows.
    return (enabled and platform.system() == 'Windows'
            and urlsplit(origin).hostname in {'localhost', '127.0.0.1', '::1'}
            and peer in {'127.0.0.1', '::1'})


_pending: dict[str, tuple[str, float, Plan]] = {}
_lock = threading.Lock()
_run_lock = threading.Lock()


def preview(owner: str, command: str) -> dict:
    plan = parse(command)
    token = secrets.token_urlsafe(24)
    now = time.monotonic()
    with _lock:
        # One outstanding preview per owner; expire stale entries.
        for key, (who, expires, _) in list(_pending.items()):
            if who == owner or expires <= now:
                del _pending[key]
        _pending[token] = (owner, now + 60, plan)
    return {'token': token, 'expires_in': 60, **plan.as_dict()}


def confirm(owner: str, token: str) -> dict:
    with _lock:
        item = _pending.get(token)
        if not item or item[0] != owner or item[1] <= time.monotonic():
            raise NativeDesktopError('Preview expired or unavailable. Preview the command again.')
        del _pending[token]  # consume before executing; cannot replay even on failure
    if not _run_lock.acquire(blocking=False):
        raise NativeDesktopError('Another desktop action is running. Preview again.')
    try:
        return execute(item[2])
    finally:
        _run_lock.release()


# Adapted from Freefall src/freefall/act/windows.py: correct Win32 INPUT union
# layout and per-character UTF-16 key-down/key-up pairs. No mouse injection.
ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [('dx', wintypes.LONG), ('dy', wintypes.LONG), ('mouseData', wintypes.DWORD),
                ('dwFlags', wintypes.DWORD), ('time', wintypes.DWORD), ('dwExtraInfo', ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', wintypes.WORD), ('wScan', wintypes.WORD), ('dwFlags', wintypes.DWORD),
                ('time', wintypes.DWORD), ('dwExtraInfo', ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [('uMsg', wintypes.DWORD), ('wParamL', wintypes.WORD), ('wParamH', wintypes.WORD)]


class INPUTUNION(ctypes.Union):
    _fields_ = [('mi', MOUSEINPUT), ('ki', KEYBDINPUT), ('hi', HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ('u',)
    _fields_ = [('type', wintypes.DWORD), ('u', INPUTUNION)]


def unicode_events(character: str):
    """One character's UTF-16 down/up events, including surrogate pairs."""
    data = character.encode('utf-16-le')
    events = []
    for i in range(0, len(data), 2):
        unit = data[i] | data[i + 1] << 8
        for flags in (0x0004, 0x0004 | 0x0002):
            event = INPUT()
            event.type = 1
            event.ki = KEYBDINPUT(0, unit, flags, 0, 0x46524944)
            events.append(event)
    return events


def _trusted_notepad(executable: str) -> bool:
    """Only the Windows system Notepad or Microsoft's packaged Notepad."""
    from pathlib import PureWindowsPath
    path = PureWindowsPath(executable)
    if path.name.lower() != 'notepad.exe':
        return False
    root = PureWindowsPath(os.environ.get('SystemRoot', r'C:\Windows'))
    if path == root / 'System32' / 'notepad.exe' or path == root / 'notepad.exe':
        return True
    # Installed Store Notepad is under protected WindowsApps; no arbitrary exe path.
    programs = PureWindowsPath(os.environ.get('ProgramFiles', r'C:\Program Files'))
    try:
        parts = path.relative_to(programs / 'WindowsApps').parts
    except ValueError:
        return False
    return (len(parts) == 3 and parts[0].lower().startswith('microsoft.windowsnotepad_')
            and parts[0].lower().endswith('_8wekyb3d8bbwe') and parts[1].lower() == 'notepad')


class WindowsInput:
    def __init__(self):
        self.user32 = ctypes.WinDLL('user32', use_last_error=True)
        self.kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        self.user32.GetForegroundWindow.restype = wintypes.HWND
        self.user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        self.kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self.kernel32.OpenProcess.restype = wintypes.HANDLE
        self.kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        self.kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        self.user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
        self.user32.SendInput.restype = wintypes.UINT
        self.user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        self.user32.GetAsyncKeyState.restype = ctypes.c_short

    def foreground_notepad(self):
        hwnd = self.user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = wintypes.DWORD()
        self.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = self.kernel32.OpenProcess(0x1000, False, pid.value)
        if not handle:
            return None
        try:
            buffer = ctypes.create_unicode_buffer(32768)
            size = wintypes.DWORD(len(buffer))
            if not self.kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                return None
            return (hwnd, pid.value) if _trusted_notepad(buffer.value) else None
        finally:
            self.kernel32.CloseHandle(handle)

    def interrupted(self):
        # Escape or a modifier held down aborts rather than emitting shortcuts.
        return any(self.user32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x1B, 0x10, 0x11, 0x12, 0x5B, 0x5C))

    def type_literal(self, text):
        target = self.foreground_notepad()
        if target is None:
            raise NativeDesktopError('Notepad is not in the foreground. Nothing was typed.')
        for char in text:
            if self.interrupted() or self.foreground_notepad() != target:
                raise NativeDesktopError('Typing stopped because focus changed or Escape/modifier was pressed. Some text may already have been typed.')
            events = unicode_events(char)
            array = (INPUT * len(events))(*events)
            if self.user32.SendInput(len(events), array, ctypes.sizeof(INPUT)) != len(events):
                raise NativeDesktopError('Windows rejected an input event. Some text may already have been typed.')
            time.sleep(0.015)


def execute(plan: Plan) -> dict:
    if platform.system() != 'Windows':
        raise NativeDesktopError('Native desktop actions require local Windows.')
    if plan.app not in {'notepad', 'calculator'} or (plan.app != 'notepad' and plan.text):
        raise NativeDesktopError('This desktop action is not allowlisted.')
    if len(plan.text) > 300 or any(ord(ch) < 32 for ch in plan.text):
        raise NativeDesktopError('Text is not a bounded single line.')
    root = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32'
    exe = root / ('notepad.exe' if plan.app == 'notepad' else 'calc.exe')
    if not exe.is_file():
        raise NativeDesktopError('The selected Windows app is unavailable.')
    try:
        subprocess.Popen([str(exe)], shell=False)
    except OSError as exc:
        raise NativeDesktopError('Windows could not launch the app.') from exc
    if plan.text:
        adapter = WindowsInput()
        deadline = time.monotonic() + 5
        while adapter.foreground_notepad() is None and time.monotonic() < deadline:
            if adapter.interrupted():
                raise NativeDesktopError('Typing cancelled. Notepad may have opened.')
            time.sleep(0.1)
        adapter.type_literal(plan.text)
    return {'app': plan.app, 'launch_requested': True, 'characters_sent': len(plan.text),
            'verified_app_output': False, 'stored': False}
