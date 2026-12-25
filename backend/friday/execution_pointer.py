"""Bounded parent for the visible execution-only pointer; no user content in its protocol."""
import json, queue, subprocess, threading
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
PYTHON=ROOT/'runtime'/'python.exe'
HELPER=ROOT/'windows'/'freefall_execution_visual.py'

def available():return PYTHON.is_file() and HELPER.is_file()
class ExecutionPointerError(Exception):pass

def execute_visible(plan,execute):
    if not available():raise ExecutionPointerError('Visible pointer unavailable; nothing was executed.')
    proc=None
    try:
        proc=subprocess.Popen([str(PYTHON),'-I','-B',str(HELPER),'show','--app',plan.app],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf8',
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        messages=queue.Queue()
        def read():
            try:
                for line in proc.stdout:
                    messages.put(json.loads(line))
            except (ValueError,OSError):pass
            finally:messages.put({})
        threading.Thread(target=read,daemon=True).start()
        try:ready=messages.get(timeout=2.5)
        except queue.Empty:ready={}
        if ready.get('ready') is not True or proc.poll() is not None:
            raise ExecutionPointerError('Visible pointer did not start; nothing was executed.')
        try:
            result=execute(plan)
        except BaseException:
            try:proc.stdin.write('{"ok":false}\n');proc.stdin.flush();proc.wait(timeout=2)
            except (OSError,subprocess.TimeoutExpired):pass
            raise
        target=plan.app
        if result.get('editor')=='notepad.exe':target='notepad'
        notice={'ok':True,'launch_requested':bool(result.get('launch_requested')),'stored':bool(result.get('stored')),'target':target}
        verified=False;finished=False
        try:
            proc.stdin.write(json.dumps(notice)+'\n');proc.stdin.flush()
            done=messages.get(timeout=3.8);finished=done.get('finished') is True
            verified=finished and done.get('target_verified') is True
        except (OSError,queue.Empty):pass
        return {**result,'execution_pointer_shown':True,'execution_pointer_finished':finished,'target_window_verified':verified,'pointer_injected_input':False}
    except OSError as exc:
        raise ExecutionPointerError('Visible pointer process could not start; nothing was executed.') from exc
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=1)
            except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=1)
