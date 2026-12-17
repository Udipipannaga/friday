"""Windows-local, read-only openSkydive MCP connection.

The hosted FRIDAY worker cannot reach a user's desktop. This bridge runs only
in FRIDAY's local Windows process and offers no model-authored `act` calls.
"""
import json
import os
import platform
import subprocess
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from pathlib import Path


class DesktopUnavailable(Exception):
    pass


MAX_LINE = 12_000_000
MAX_TEXT = 40_000
MCP_VERSION = '2025-06-18'


def installed_executable() -> Path | None:
    if platform.system() != 'Windows':
        return None
    local = os.environ.get('LOCALAPPDATA')
    if not local:
        return None
    expected = Path(local) / 'openSkydive' / 'openskydive.exe'
    return expected if expected.is_file() else None


def connector_state(enabled: bool) -> dict:
    supported = platform.system() == 'Windows'
    installed = installed_executable() is not None
    return {
        'supported': supported,
        'installed': installed,
        'enabled': enabled and supported and installed,
        'mode': 'read_only',
        'source': 'ThinkFlowLab/openSkydive',
        'live_tested': False,
    }


def require_connector(enabled: bool) -> Path:
    if not enabled or platform.system() != 'Windows':
        raise DesktopUnavailable('The desktop bridge is available only in an explicitly enabled local Windows FRIDAY instance.')
    executable = installed_executable()
    if executable is None:
        raise DesktopUnavailable('Install openSkydive on this Windows PC and enable its MCP setting first.')
    return executable


def _child_environment() -> dict[str, str]:
    """Do not pass FRIDAY model keys or server secrets to a desktop process."""
    allowed = ('PATH', 'PATHEXT', 'SYSTEMROOT', 'WINDIR', 'USERPROFILE', 'LOCALAPPDATA',
               'APPDATA', 'TEMP', 'TMP', 'PROGRAMFILES', 'PROGRAMFILES(X86)')
    return {key: value for key in allowed if (value := os.environ.get(key)) is not None}


class SkydiveMCP:
    def __init__(self, executable: Path):
        self.executable = executable
        self.process: subprocess.Popen | None = None
        self.reader: ThreadPoolExecutor | None = None
        self.next_id = 1

    def __enter__(self):
        self.process = subprocess.Popen(
            [str(self.executable), '--mcp', '--tools', 'drive'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=_child_environment(), creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        self.reader = ThreadPoolExecutor(max_workers=1)
        try:
            self._request('initialize', {
                'protocolVersion': MCP_VERSION, 'capabilities': {},
                'clientInfo': {'name': 'friday-local-desktop', 'version': '0.1.0'},
            }, timeout=10)
            self._send({'jsonrpc': '2.0', 'method': 'notifications/initialized'})
            return self
        except Exception:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, _type, _value, _traceback):
        if self.process:
            self.process.kill() if self.process.poll() is None else None
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
        if self.reader:
            self.reader.shutdown(wait=True, cancel_futures=True)

    def _send(self, data: dict):
        if not self.process or not self.process.stdin:
            raise DesktopUnavailable('The desktop connector is not running.')
        try:
            self.process.stdin.write((json.dumps(data, separators=(',', ':')) + '\n').encode())
            self.process.stdin.flush()
        except (OSError, BrokenPipeError) as exc:
            raise DesktopUnavailable('The desktop connector disconnected.') from exc

    def _request(self, method: str, params: dict, timeout: int = 20) -> dict:
        if not self.process or not self.process.stdout or not self.reader:
            raise DesktopUnavailable('The desktop connector is not running.')
        request_id = self.next_id
        self.next_id += 1
        self._send({'jsonrpc': '2.0', 'id': request_id, 'method': method, 'params': params})
        for _ in range(12):
            try:
                line = self.reader.submit(self.process.stdout.readline, MAX_LINE + 1).result(timeout=timeout)
            except FutureTimeout as exc:
                raise DesktopUnavailable('The desktop connector did not answer in time.') from exc
            if not line or len(line) > MAX_LINE:
                raise DesktopUnavailable('The desktop connector returned no bounded response.')
            try:
                reply = json.loads(line)
            except (ValueError, UnicodeDecodeError) as exc:
                raise DesktopUnavailable('The desktop connector returned invalid data.') from exc
            if reply.get('id') != request_id:
                if reply.get('id') is None:
                    continue  # MCP notifications are not replies to this request.
                raise DesktopUnavailable('The desktop connector returned an unexpected response.')
            if reply.get('error'):
                raise DesktopUnavailable('The desktop connector rejected the request.')
            result = reply.get('result')
            if not isinstance(result, dict):
                raise DesktopUnavailable('The desktop connector returned invalid data.')
            return result
        raise DesktopUnavailable('The desktop connector sent too many unrelated messages.')

    def tool(self, name: str, arguments: dict) -> dict:
        if name not in ('task_status', 'begin', 'observe', 'finish'):
            raise DesktopUnavailable('This FRIDAY bridge does not permit desktop actions.')
        result = self._request('tools/call', {'name': name, 'arguments': arguments}, timeout=30)
        if result.get('isError'):
            raise DesktopUnavailable('openSkydive could not complete the desktop read.')
        return result


def _plain(result: dict) -> dict | str:
    structured = result.get('structuredContent')
    if isinstance(structured, dict):
        return structured
    parts = result.get('content')
    if not isinstance(parts, list):
        raise DesktopUnavailable('openSkydive returned an invalid tool result.')
    texts = [part.get('text') for part in parts if isinstance(part, dict)
             and part.get('type') == 'text' and isinstance(part.get('text'), str)]
    value = '\n'.join(texts)
    if len(value) > MAX_TEXT:
        raise DesktopUnavailable('Desktop text exceeded FRIDAY’s read limit.')
    if not value:
        return ''
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, dict) else value
    except ValueError:
        return value


def read_status(executable: Path) -> dict | str:
    with SkydiveMCP(executable) as client:
        return _plain(client.tool('task_status', {}))


def observe(executable: Path, app: str = '') -> str:
    """Use openSkydive's fixed observe tool; never pass model-written Python."""
    with SkydiveMCP(executable) as client:
        client.tool('begin', {'goal': 'Inspect the current desktop for the owner', 'mode': 'act'})
        try:
            result = client.tool('observe', {'app': app})
            parts = result.get('content') or []
            text = '\n'.join(part['text'] for part in parts if isinstance(part, dict)
                             and part.get('type') == 'text' and isinstance(part.get('text'), str))
            if len(text) > MAX_TEXT:
                raise DesktopUnavailable('Desktop text exceeded FRIDAY’s read limit.')
            return text
        finally:
            client.tool('finish', {'summary': 'Read-only desktop inspection finished.'})

