"""Explicit, visible owner-only local Teach Mode. No automatic replay/training."""
from pathlib import Path
import hashlib
import json
import os
import platform
import secrets
import subprocess
import tempfile
import threading
import time
from . import native_desktop

ROOT=Path(__file__).resolve().parents[2]
PYTHON=ROOT/"runtime"/"python.exe"
VISUAL=ROOT/"windows"/"freefall_teach_visual.py"
PRIVATE=ROOT/"backend"/"freefall-teach-private"
APPS={"calculator":("Calculator","open Calculator"),"notepad":("Notepad","open Notepad"),
      "vscode":("VS Code","open VS Code"),"chrome":("Chrome",None),"edge":("Edge",None)}
REVIEW_TTL=600
_pending=None
_lock=threading.RLock()


class TeachError(Exception):
    pass


def status():
    return {"available":platform.system()=="Windows" and PYTHON.is_file() and VISUAL.is_file(),
            "mode":"visible_opt_in", "max_seconds":120, "default_seconds":60,
            "max_app_steps":30, "records":"allowlisted foreground app transitions only",
            "records_content":False,"records_coordinates":False,"model_training":False,"auto_replay":False}


def _expire():
    global _pending
    if _pending and _pending.get("worker_done",True) and _pending["phase"] in ("review","saved","failed","cancelled") and (
        time.monotonic()-_pending.get("finished_at",time.monotonic())>REVIEW_TTL):
        _pending=None


def _owned(owner,session_id):
    _expire()
    if not _pending or _pending["owner"]!=owner or _pending["id"]!=session_id:
        raise TeachError("Teaching session expired or unavailable.")
    return _pending


def _public(session):
    phase=session["phase"]
    remaining=session["seconds"] if phase=="starting" else max(0,min(session["seconds"],int(session.get("deadline",0)-time.monotonic()+0.999))) if phase in ("recording","stopping") else 0
    return {"session_id":session["id"],"phase":phase,"seconds":session["seconds"],"remaining_seconds":remaining,
            "steps":session.get("steps",[]) if session["phase"] in ("review","saved") else [],
            "guide_id":session.get("guide_id"),"reason":session.get("reason"),
            "visible_marker":bool(session.get("marker_ready")) and phase in ("recording","stopping"),
            "auto_replay":False,"model_training":False}


def _finish(session,phase,reason,steps=None):
    with _lock:
        session["marker_ready"]=False
        if session["phase"]=="cancelled":
            session["steps"]=[];session["finished_at"]=time.monotonic()
            return
        session.update(phase=phase,reason=reason,steps=steps or [],finished_at=time.monotonic())


def _touch_stop(session):
    try:
        session["stop_file"].touch(exist_ok=True)
    except OSError as exc:
        raise TeachError("Could not signal the bounded visual session.") from exc


def _worker(session):
    process=None;timer=None
    allowed={"SYSTEMROOT","WINDIR","TEMP","TMP","PATH","PATHEXT","COMSPEC","USERPROFILE",
             "LOCALAPPDATA","APPDATA","SYSTEMDRIVE","HOMEDRIVE","HOMEPATH"}
    env={k:v for k,v in os.environ.items() if k.upper() in allowed}
    try:
        process=subprocess.Popen([str(PYTHON),"-I","-B",str(VISUAL),"observe","--seconds",
            str(session["seconds"]),"--stop-file",str(session["stop_file"])],cwd=ROOT,env=env,
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            text=True,encoding="utf-8",errors="replace",creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        # Hard outer bound if the helper becomes unresponsive. Exact child only.
        def deadline():
            if process.poll() is None:
                try:process.terminate()
                except OSError:pass
        timer=threading.Timer(session["seconds"]+15,deadline);timer.daemon=True;timer.start()
        ready=False;finished=None
        for line in process.stdout:
            if len(line)>10000:raise ValueError("Invalid helper response")
            event=json.loads(line)
            if not isinstance(event,dict):raise ValueError("Invalid helper response")
            if event.get("type")=="ready" and event.get("synthetic") is False and not ready:
                ready=True
                with _lock:
                    session["marker_ready"]=True
                    session["deadline"]=time.monotonic()+session["seconds"]
                    if session["phase"]=="starting":session["phase"]="recording"
            elif event.get("type")=="finished" and event.get("synthetic") is False and ready:
                finished=event
            elif event.get("type")=="error":break
            else:raise ValueError("Unexpected helper response")
        if process.wait(timeout=5)!=0 or not ready or not finished:
            raise ValueError("Visible session failed")
        apps=finished.get("apps");reason=finished.get("reason")
        if (not isinstance(apps,list) or len(apps)>30 or any(a not in APPS for a in apps)
                or reason not in ("stopped","timeout","step_limit","indicator_closed","indicator_unavailable")):
            raise ValueError("Invalid transition data")
        # Indicator failure is not a successful demonstration.
        if reason in ("indicator_closed","indicator_unavailable"):
            _finish(session,"failed","Visible indicator became unavailable.")
        else:
            steps=[{"kind":"observed_app","app":APPS[app][0],"command":APPS[app][1],
                    "note":"Foreground transition only; browser destination was not recorded." if APPS[app][1] is None else "Foreground transition only."}
                   for app in apps]
            _finish(session,"review",reason,steps)
    except (OSError,ValueError,TypeError,AttributeError,subprocess.TimeoutExpired):
        _finish(session,"failed","Visible teaching session failed. Nothing saved.")
    finally:
        if timer:timer.cancel()
        if process and process.poll() is None:
            try:process.terminate();process.wait(timeout=5)
            except (OSError,subprocess.TimeoutExpired):pass
        if process and process.stdout:process.stdout.close()
        # Remove only our one stop sentinel and empty temporary directory.
        try:session["stop_file"].unlink(missing_ok=True);session["stop_file"].parent.rmdir()
        except OSError:pass
        with _lock:session["worker_done"]=True;session["marker_ready"]=False


def start(owner,seconds=60):
    global _pending
    if type(seconds) is not int or not 10<=seconds<=120:
        raise TeachError("Choose a visible session of 10 to 120 seconds.")
    if not status()["available"]:
        raise TeachError("Visible local Windows teaching component unavailable.")
    with _lock:
        _expire()
        if _pending and (not _pending.get("worker_done",True) or _pending["phase"] in ("starting","recording","stopping","review")):
            raise TeachError("Stop, review, save or discard the existing teaching session first; allow its marker to finish closing.")
        try:stop=Path(tempfile.mkdtemp(prefix="friday-teach-"))/"stop"
        except OSError as exc:raise TeachError("Could not create a temporary stop signal.") from exc
        session={"owner":owner,"id":secrets.token_urlsafe(24),"phase":"starting",
                 "seconds":seconds,"stop_file":stop,"steps":[],"worker_done":False,"marker_ready":False}
        _pending=session
        worker=threading.Thread(target=_worker,args=(session,),daemon=True,name="freefall-teach")
        worker.start()
        return _public(session)


def state(owner,session_id):
    with _lock:return _public(_owned(owner,session_id))


def stop(owner,session_id):
    with _lock:
        session=_owned(owner,session_id)
        if session["phase"] in ("starting","recording"):
            _touch_stop(session);session["phase"]="stopping"
        elif session["phase"] not in ("stopping","review"):
            raise TeachError("There is no active session to stop.")
        return _public(session)


def cancel(owner,session_id):
    with _lock:
        session=_owned(owner,session_id)
        if session["phase"]=="saved":
            raise TeachError("This guide was already saved.")
        if session["phase"] in ("starting","recording","stopping"):_touch_stop(session)
        session.update(phase="cancelled",steps=[],finished_at=time.monotonic(),reason="discarded")
        return _public(session)


def add_example(owner,session_id,command):
    with _lock:
        session=_owned(owner,session_id)
        if session["phase"]!="review":raise TeachError("Stop recording before adding a manual example.")
        if not isinstance(command,str) or len(command)>300:raise TeachError("Enter one scratch-code command, up to 300 characters.")
        try:plan=native_desktop.parse(command)
        except native_desktop.NativeDesktopError as exc:raise TeachError(str(exc)) from exc
        if plan.action!="code_file":
            raise TeachError("Use a scratch Python example, e.g. create Python hello world or write Python code: print(42).")
        if sum(step["kind"]=="manual_code" for step in session["steps"])>=5:
            raise TeachError("At most five manually supplied coding examples.")
        session["steps"].append({"kind":"manual_code","app":"VS Code","command":command,
            "note":"Manually provided scratch example; syntax checked only, never executed."})
        return _public(session)


def _folder(owner):
    return PRIVATE/hashlib.sha256(owner.encode("utf-8")).hexdigest()


def save(owner,session_id):
    with _lock:
        session=_owned(owner,session_id)
        if session["phase"]!="review":raise TeachError("Review the completed session before saving.")
        if not session["steps"]:raise TeachError("No observed steps or manual examples to save.")
        guide_id=secrets.token_hex(16)
        # Only explicit confirmation persists the reviewed guide. No user emails or raw events.
        record={"guide_id":guide_id,"steps":session["steps"],"mode":"approved_guide",
                "auto_replay":False,"model_training":False}
        try:
            folder=_folder(owner);folder.mkdir(parents=True,exist_ok=True)
            if len(list(folder.glob("*.json")))>=100:raise TeachError("Saved guide limit reached.")
            with (folder/(guide_id+".json")).open("x",encoding="utf-8") as file:
                json.dump(record,file,ensure_ascii=False,indent=2)
        except OSError as exc:raise TeachError("Could not save the reviewed local guide.") from exc
        session.update(phase="saved",guide_id=guide_id,finished_at=time.monotonic())
        return _public(session)


def list_saved(owner):
    folder=_folder(owner)
    try:
        result=[]
        for path in sorted(folder.glob("*.json"),key=lambda p:p.stat().st_mtime,reverse=True)[:100]:
            if path.is_symlink() or path.stat().st_size>50000:continue
            rec=json.loads(path.read_text(encoding="utf-8"))
            if rec.get("guide_id")==path.stem and rec.get("mode")=="approved_guide" and isinstance(rec.get("steps"),list):
                result.append(rec)
        return {"guides":result}
    except (OSError,ValueError,TypeError,AttributeError) as exc:
        raise TeachError("Saved local guides could not be read.") from exc
