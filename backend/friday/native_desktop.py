"""FRIDAY's small, owner-confirmed Windows instant-command engine.

The no-model instant grammar and Unicode SendInput design are adapted from
Freefall v0.3.1 (88520b21), MIT, © 2026 Freefall contributors. License:
docs/third-party/Freefall-LICENSE.txt. This is intentionally not Freefall's
unrestricted planner: exact approved app, website, and scratch-code commands.
"""
from dataclasses import dataclass
import ast
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import platform
import re
import secrets
import subprocess
import threading
import tempfile
import time
from urllib.parse import urlsplit


class NativeDesktopError(Exception):
    pass


@dataclass(frozen=True)
class Plan:
    app: str
    text: str = ''
    action: str = 'launch'
    filename: str = ''

    def as_dict(self):
        action = 'scratch_note' if self.app == 'notepad' and self.text else self.action
        return {'app': self.app, 'text': self.text, 'mode': 'explicit_preview',
                'action': action, 'filename': self.filename or ('note.txt' if action == 'scratch_note' else ''),
                'url': WEBSITES.get(self.app, '') if action == 'website' else '',
                'requires_focus': False}


# Freefall's exact-match intent design, scoped to explicit launch destinations.
# Never interpret captured text as a shell command or executable path.
WEBSITES = {'google': 'https://www.google.com/', 'youtube': 'https://www.youtube.com/'}
_CODE_TEMPLATES = {
    'hello world': ('hello_world.py', 'print("Hello, world!")\n'),
    'addition': ('addition.py', 'def add(a, b):\n    return a + b\n\nprint(add(2, 3))\n'),
    'calculator': ('calculator.py', 'def calculate(a, op, b):\n    if op == "+":\n        return a + b\n    if op == "-":\n        return a - b\n    if op == "*":\n        return a * b\n    if op == "/":\n        if b == 0:\n            raise ValueError("Cannot divide by zero")\n        return a / b\n    raise ValueError("Unknown operator")\n\nprint(calculate(10, "+", 5))\n'),
    'factorial': ('factorial.py', 'def factorial(n):\n    if n < 0:\n        raise ValueError("Use a nonnegative integer")\n    result = 1\n    for i in range(2, n + 1):\n        result *= i\n    return result\n\nprint(factorial(5))\n'),
    'fibonacci': ('fibonacci.py', 'def fibonacci(n):\n    a, b = 0, 1\n    for _ in range(n):\n        yield a\n        a, b = b, a + b\n\nprint(list(fibonacci(10)))\n'),
}
_OPEN = re.compile(r'^(?:please\s+)?open\s+(notepad|calculator|google|youtube|vs code|vscode|visual studio code)(?:\s+and\s+type\s+(.+))?$', re.I)
_TYPE = re.compile(r'^(?:please\s+)?type\s+(.+)$', re.I)
_CODE = re.compile(r'^(?:please\s+)?(?:create|write)\s+(?:a\s+)?python\s+(?:code\s+for\s+|program\s+for\s+|code\s+to\s+print\s+)?(hello world|addition|calculator|factorial|fibonacci)$', re.I)
_LITERAL_CODE = re.compile(r'^(?:please\s+)?write\s+python\s+code:\s*(.+)$', re.I)
COMMANDS = ['open Notepad', 'open Calculator', 'open Google', 'open YouTube', 'open VS Code',
            'open Notepad and type hello', 'create Python hello world',
            'write Python code for calculator', 'write Python code: print(42)']


def checked_python(text: str) -> str:
    # Syntax validation is not execution, security analysis, or a quality guarantee.
    try:
        ast.parse(text)
    except (SyntaxError, ValueError) as exc:
        raise NativeDesktopError('Python syntax is invalid; review the code before saving.') from exc
    return text


def parse(command: str) -> Plan:
    if len(command) > 300 or any(ord(ch) < 32 for ch in command):
        raise NativeDesktopError('Enter one line, up to 300 characters.')
    command = command.strip()
    if match := _CODE.fullmatch(command):
        name, text = _CODE_TEMPLATES[match.group(1).lower()]
        return Plan('vscode', checked_python(text), 'code_file', name)
    if match := _LITERAL_CODE.fullmatch(command):
        return Plan('vscode', checked_python(match.group(1) + '\n'), 'code_file', 'snippet.py')
    if match := _OPEN.fullmatch(command):
        app, text = match.group(1).lower(), match.group(2) or ''
        if app in {'vs code', 'vscode', 'visual studio code'}:
            app = 'vscode'
        if app != 'notepad' and text:
            raise NativeDesktopError('Literal note text is restricted to a new scratch Notepad file.')
        return Plan(app, text, 'website' if app in WEBSITES else 'launch')
    if match := _TYPE.fullmatch(command):
        return Plan('notepad', match.group(1))
    raise NativeDesktopError('Try open Google, open YouTube, open VS Code, create Python hello world, or open Notepad. Other commands are not enabled.')


def guide(commands: list[str]) -> list[dict]:
    if not 1 <= len(commands) <= 5:
        raise NativeDesktopError('Enter one to five commands, one per line.')
    # A guide is a preview only. Does not issue tokens or run anything.
    return [parse(command).as_dict() for command in commands]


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


def cancel(owner: str, token: str) -> dict:
    with _lock:
        item = _pending.get(token)
        if not item or item[0] != owner:
            raise NativeDesktopError('Preview expired or unavailable.')
        del _pending[token]
    return {'cancelled': True}


def confirm(owner: str, token: str, visual: bool = False) -> dict:
    with _lock:
        item = _pending.get(token)
        if not item or item[0] != owner or item[1] <= time.monotonic():
            raise NativeDesktopError('Preview expired or unavailable. Preview the command again.')
        del _pending[token]  # consume before executing; cannot replay even on failure
    if not _run_lock.acquire(blocking=False):
        raise NativeDesktopError('Another desktop action is running. Preview again.')
    try:
        if visual:
            from . import execution_pointer
            try:
                return execution_pointer.execute_visible(item[2], execute)
            except execution_pointer.ExecutionPointerError as exc:
                raise NativeDesktopError(str(exc)) from exc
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


def _vscode_executable() -> Path | None:
    # Only a known installed application's entrypoint; never use a PATH command
    # from model output, shell flags, or arbitrary filesystem locations.
    candidates = []
    if root := os.environ.get('LOCALAPPDATA'):
        candidates.append(Path(root) / 'Programs' / 'Microsoft VS Code' / 'Code.exe')
    # The per-user install may be present even when a packaged launcher has a redirected LOCALAPPDATA.
    candidates.append(Path.home() / 'AppData' / 'Local' / 'Programs' / 'Microsoft VS Code' / 'Code.exe')
    for variable in ('ProgramFiles', 'ProgramFiles(x86)'):
        if root := os.environ.get(variable):
            candidates.append(Path(root) / 'Microsoft VS Code' / 'Code.exe')
    return next((path for path in candidates if path.is_file()), None)


def _scratch_file(filename: str, text: str) -> Path:
    if filename not in {'note.txt', 'snippet.py', *(name for name, _ in _CODE_TEMPLATES.values())}:
        raise NativeDesktopError('Unsupported scratch filename.')
    # Unique private directory; never write to an existing/open document.
    base = Path(__file__).resolve().parents[1] / 'desktop-scratch'
    base.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='friday-', dir=base))
    path = folder / filename
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(text)
    return path


def _launch(exe: Path, extra: list[str] | None = None) -> None:
    if not exe.is_file():
        raise NativeDesktopError('The selected Windows app is unavailable.')
    try:
        subprocess.Popen([str(exe), *(extra or [])], shell=False)
    except OSError as exc:
        raise NativeDesktopError('Windows could not launch the app.') from exc


def execute(plan: Plan) -> dict:
    if platform.system() != 'Windows':
        raise NativeDesktopError('Native desktop actions require local Windows.')
    started = time.monotonic()
    root = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32'
    result = {'app': plan.app, 'launch_requested': False, 'characters_sent': 0,
              'verified_app_output': False, 'stored': False, 'action': plan.action}
    if plan.action == 'website' and plan.app in WEBSITES and not plan.text and not plan.filename:
        try:
            # Only two fixed, reviewed HTTPS destinations, with normal OS browser handling.
            os.startfile(WEBSITES[plan.app])
        except OSError as exc:
            raise NativeDesktopError('Windows could not open the default browser.') from exc
        result.update(launch_requested=True, url=WEBSITES[plan.app])
    elif plan.action == 'code_file' and plan.app == 'vscode' and plan.filename:
        if len(plan.text) > 2000:
            raise NativeDesktopError('Code preview exceeds the scratch-file limit.')
        checked_python(plan.text)
        path = _scratch_file(plan.filename, plan.text)
        editor = _vscode_executable()
        if editor is None:
            editor = root / 'notepad.exe'
        try:
            _launch(editor, [str(path)])
            result.update(launch_requested=True)
        except NativeDesktopError:
            # File creation succeeded; do not lose it or claim the editor opened.
            pass
        result.update(stored=True, scratch_path=str(path), editor=editor.name,
                      code_source='built_in_template' if plan.filename != 'snippet.py' else 'literal_user_code',
                      code_executed=False, syntax_valid=True, characters_saved=len(plan.text))
    elif plan.action == 'launch' and plan.app in {'calculator', 'notepad', 'vscode'} and not plan.filename:
        if plan.text and plan.app != 'notepad':
            raise NativeDesktopError('Text requires a scratch Notepad note.')
        if len(plan.text) > 300 or any(ord(ch) < 32 for ch in plan.text):
            raise NativeDesktopError('Text is not a bounded single line.')
        if plan.app == 'vscode':
            editor = _vscode_executable()
            if editor is None:
                raise NativeDesktopError('VS Code is not installed in a supported Windows location.')
            _launch(editor)
            result.update(launch_requested=True)
        elif plan.text:
            # Windows 11 may restore existing Notepad tabs. Opening our own unique
            # file avoids sending keys into an existing unsaved user document.
            path = _scratch_file('note.txt', plan.text)
            try:
                _launch(root / 'notepad.exe', [str(path)])
                result.update(launch_requested=True)
            except NativeDesktopError:
                pass
            result.update(action='scratch_note', stored=True, scratch_path=str(path),
                          characters_saved=len(plan.text), editor='notepad.exe')
        else:
            _launch(root / ('notepad.exe' if plan.app == 'notepad' else 'calc.exe'))
            result.update(launch_requested=True)
    else:
        raise NativeDesktopError('This desktop action is not allowlisted.')
    return {**result, 'elapsed_ms': round((time.monotonic() - started) * 1000, 1)}
