"""Explicit offline tools. No model, shell, personal process list, or persistence."""
import ctypes as C
from ctypes import wintypes as W
from datetime import datetime
import json,os,platform,re,shutil,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
PYTHON=ROOT/'runtime'/'python.exe'
BRIDGE=ROOT/'windows'/'openultron_calculator_bridge.py'
SOURCE=ROOT/'third_party/openultron/src/ultron/tools/calculator.py'

class QuickToolError(Exception):pass
TIME=re.compile(r"(?:what(?:'s| is) the )?time(?: is it)?(?: now)?\??|what time is it(?: now)?\??|time kya hai\??",re.I)
DATE=re.compile(r"date(?: today)?\??|(?:what(?:'s| is) (?:the |today's )?date)\??|what is today(?:'s date)?\??",re.I)
STATUS=re.compile(r"(?:pc |computer |system )status\??|(?:show )?(?:system|computer|pc) health\??",re.I)

def readiness():return {'math':all(p.is_file() for p in (PYTHON,BRIDGE,SOURCE)), 'clock':True,'system_status':platform.system()=='Windows','mode':'explicit_local','model_calls':False}

def calculate(expression):
    if not readiness()['math']:raise QuickToolError('Pinned OpenUltron calculator is not installed.')
    try:
        p=subprocess.run([str(PYTHON),'-I','-B',str(BRIDGE)],input=json.dumps({'expression':expression}),text=True,encoding='utf8',capture_output=True,timeout=5,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if p.returncode or len(p.stdout)>4096:raise ValueError()
        result=json.loads(p.stdout)
        if result.get('ok') is not True:raise QuickToolError(result.get('error','Arithmetic failed.'))
        if not isinstance(result.get('value'),str) or len(result['value'])>40:raise ValueError()
        return result['value']
    except QuickToolError:raise
    except (OSError,ValueError,subprocess.TimeoutExpired):raise QuickToolError('Local calculator unavailable.')

def system_status():
    if platform.system()!='Windows':raise QuickToolError('Windows status unavailable.')
    class MEMORYSTATUSEX(C.Structure):
        _fields_=[('dwLength',W.DWORD),('dwMemoryLoad',W.DWORD)]+[(n,C.c_ulonglong) for n in ('ullTotalPhys','ullAvailPhys','ullTotalPageFile','ullAvailPageFile','ullTotalVirtual','ullAvailVirtual','ullAvailExtendedVirtual')]
    k=C.WinDLL('kernel32',use_last_error=True);mem=MEMORYSTATUSEX();mem.dwLength=C.sizeof(mem)
    k.GlobalMemoryStatusEx.argtypes=[C.POINTER(MEMORYSTATUSEX)];k.GlobalMemoryStatusEx.restype=W.BOOL
    k.GetSystemTimes.argtypes=[C.POINTER(W.FILETIME)]*3;k.GetSystemTimes.restype=W.BOOL
    if not k.GlobalMemoryStatusEx(C.byref(mem)):raise QuickToolError('Aggregate memory status unavailable.')
    def times():
        i,a,u=W.FILETIME(),W.FILETIME(),W.FILETIME()
        if not k.GetSystemTimes(C.byref(i),C.byref(a),C.byref(u)):raise QuickToolError('Aggregate CPU status unavailable.')
        return tuple((t.dwHighDateTime<<32)|t.dwLowDateTime for t in (i,a,u))
    t0=times();time.sleep(.15);t1=times();idle,kernel,user=(b-a for a,b in zip(t0,t1))
    total=kernel+user;cpu=round(max(0,min(100,(total-idle)*100/total)),1) if total>0 else 0.0
    try:disk=shutil.disk_usage(Path(os.environ.get('SystemRoot',r'C:\Windows')).anchor)
    except OSError:raise QuickToolError('Aggregate disk status unavailable.')
    gb=2**30
    return {'cpu_percent':cpu,'memory_used_percent':int(mem.dwMemoryLoad),'memory_available_gib':round(mem.ullAvailPhys/gb,2),'memory_total_gib':round(mem.ullTotalPhys/gb,2),'system_disk_free_gib':round(disk.free/gb,2),'system_disk_total_gib':round(disk.total/gb,2)}

def run(command,clock=None,status=None):
    text=command.strip()
    if not 1<=len(text)<=180:raise QuickToolError('Enter a command up to 180 characters.')
    if TIME.fullmatch(text):
        now=(clock or (lambda:datetime.now().astimezone()))()
        return {'kind':'time','text':now.strftime('%H:%M:%S %Z (UTC%z)'), 'model_calls':False}
    if DATE.fullmatch(text):
        now=(clock or (lambda:datetime.now().astimezone()))()
        return {'kind':'date','text':now.strftime('%A, %d %B %Y'),'model_calls':False}
    if STATUS.fullmatch(text):
        data=(status or system_status)()
        return {'kind':'system_status','text':f"CPU {data['cpu_percent']}% · RAM {data['memory_used_percent']}% used ({data['memory_available_gib']} / {data['memory_total_gib']} GiB available) · System disk {data['system_disk_free_gib']} / {data['system_disk_total_gib']} GiB free",'model_calls':False}
    match=re.fullmatch(r'(?:calculate|calc)\s+(.+)',text,re.I)
    if match:return {'kind':'math','text':calculate(match.group(1)),'model_calls':False}
    raise QuickToolError('Use “calculate 12 + 30”, “what time is it”, “date today”, or “system status”. No model request was made.')
