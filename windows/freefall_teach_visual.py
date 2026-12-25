"""Visible, opt-in foreground-app demonstration marker for FRIDAY on Windows.

No screens, keystrokes, URLs, title text, document contents or coordinates are
recorded. Pointer coordinates are used transiently to position this separate
guide marker; the user's actual pointer is never moved. No native hooks.
"""
import argparse
import json
import platform
from pathlib import Path
import time

APP_NAMES = {
    "calculatorapp.exe":"calculator", "calculator.exe":"calculator", "calc.exe":"calculator",
    "notepad.exe":"notepad", "code.exe":"vscode", "chrome.exe":"chrome", "msedge.exe":"edge",
}
MAX_STEPS = 30


def alias_for_executable(exe):
    # Discard process path immediately. Never output path or unknown names.
    return APP_NAMES.get(str(exe).replace("/", "\\").rsplit("\\", 1)[-1].lower())


def append_alias(steps, alias):
    if alias in APP_NAMES.values() and len(steps) < MAX_STEPS and (not steps or steps[-1] != alias):
        steps.append(alias)


def emit(data):
    print(json.dumps(data, ensure_ascii=True), flush=True)


def synthetic():
    emit({"type":"ready", "synthetic":True})
    steps=[]
    for name in ("CalculatorApp.exe", "CalculatorApp.exe", "private-fixture.exe",
                 "notepad.exe", "Code.exe", "browser-with-unknown-name.exe", "msedge.exe"):
        append_alias(steps, alias_for_executable(name))
    emit({"type":"finished", "synthetic":True, "apps":steps, "reason":"fixture"})


def observe(seconds, stop_file):
    if platform.system() != "Windows":
        raise RuntimeError("Windows only.")
    import ctypes as C
    from ctypes import wintypes as W
    user=C.WinDLL("user32",use_last_error=True)
    kernel=C.WinDLL("kernel32",use_last_error=True)
    gdi=C.WinDLL("gdi32",use_last_error=True)
    LRESULT=C.c_ssize_t
    WNDPROC=C.WINFUNCTYPE(LRESULT,W.HWND,W.UINT,W.WPARAM,W.LPARAM)

    class WNDCLASS(C.Structure):
        _fields_=[("style",W.UINT),("lpfnWndProc",WNDPROC),("cbClsExtra",C.c_int),
                  ("cbWndExtra",C.c_int),("hInstance",W.HINSTANCE),("hIcon",W.HICON),
                  ("hCursor",W.HCURSOR),("hbrBackground",W.HBRUSH),
                  ("lpszMenuName",W.LPCWSTR),("lpszClassName",W.LPCWSTR)]

    class PAINTSTRUCT(C.Structure):
        _fields_=[("hdc",W.HDC),("fErase",W.BOOL),("rcPaint",W.RECT),
                  ("fRestore",W.BOOL),("fIncUpdate",W.BOOL),("rgbReserved",C.c_byte*32)]

    class MONITORINFO(C.Structure):
        _fields_=[("cbSize",W.DWORD),("rcMonitor",W.RECT),("rcWork",W.RECT),("dwFlags",W.DWORD)]

    def sig(dll,name,result,args):
        fn=getattr(dll,name);fn.restype=result;fn.argtypes=args;return fn

    get_module=sig(kernel,"GetModuleHandleW",W.HINSTANCE,[W.LPCWSTR])
    register=sig(user,"RegisterClassW",W.ATOM,[C.POINTER(WNDCLASS)])
    unregister=sig(user,"UnregisterClassW",W.BOOL,[W.LPCWSTR,W.HINSTANCE])
    create=sig(user,"CreateWindowExW",W.HWND,[W.DWORD,W.LPCWSTR,W.LPCWSTR,W.DWORD,
        C.c_int,C.c_int,C.c_int,C.c_int,W.HWND,W.HMENU,W.HINSTANCE,W.LPVOID])
    default=sig(user,"DefWindowProcW",LRESULT,[W.HWND,W.UINT,W.WPARAM,W.LPARAM])
    show=sig(user,"ShowWindow",W.BOOL,[W.HWND,C.c_int])
    update=sig(user,"UpdateWindow",W.BOOL,[W.HWND])
    alive=sig(user,"IsWindow",W.BOOL,[W.HWND])
    visible=sig(user,"IsWindowVisible",W.BOOL,[W.HWND])
    destroy=sig(user,"DestroyWindow",W.BOOL,[W.HWND])
    layered=sig(user,"SetLayeredWindowAttributes",W.BOOL,[W.HWND,W.DWORD,W.BYTE,W.DWORD])
    position=sig(user,"SetWindowPos",W.BOOL,[W.HWND,W.HWND,C.c_int,C.c_int,C.c_int,C.c_int,W.UINT])
    cursor=sig(user,"GetCursorPos",W.BOOL,[C.POINTER(W.POINT)])
    foreground=sig(user,"GetForegroundWindow",W.HWND,[])
    pid_for=sig(user,"GetWindowThreadProcessId",W.DWORD,[W.HWND,C.POINTER(W.DWORD)])
    open_proc=sig(kernel,"OpenProcess",W.HANDLE,[W.DWORD,W.BOOL,W.DWORD])
    image_name=sig(kernel,"QueryFullProcessImageNameW",W.BOOL,[W.HANDLE,W.DWORD,W.LPWSTR,C.POINTER(W.DWORD)])
    close_proc=sig(kernel,"CloseHandle",W.BOOL,[W.HANDLE])
    monitor=sig(user,"MonitorFromPoint",W.HANDLE,[W.POINT,W.DWORD])
    monitor_info=sig(user,"GetMonitorInfoW",W.BOOL,[W.HANDLE,C.POINTER(MONITORINFO)])
    peek=sig(user,"PeekMessageW",W.BOOL,[C.POINTER(W.MSG),W.HWND,W.UINT,W.UINT,W.UINT])
    translate=sig(user,"TranslateMessage",W.BOOL,[C.POINTER(W.MSG)])
    dispatch=sig(user,"DispatchMessageW",LRESULT,[C.POINTER(W.MSG)])
    begin=sig(user,"BeginPaint",W.HDC,[W.HWND,C.POINTER(PAINTSTRUCT)])
    end=sig(user,"EndPaint",W.BOOL,[W.HWND,C.POINTER(PAINTSTRUCT)])
    client_rect=sig(user,"GetClientRect",W.BOOL,[W.HWND,C.POINTER(W.RECT)])
    fill=sig(user,"FillRect",C.c_int,[W.HDC,C.POINTER(W.RECT),W.HBRUSH])
    frame=sig(user,"FrameRect",C.c_int,[W.HDC,C.POINTER(W.RECT),W.HBRUSH])
    draw=sig(user,"DrawTextW",C.c_int,[W.HDC,W.LPCWSTR,C.c_int,C.POINTER(W.RECT),W.UINT])
    invalidate=sig(user,"InvalidateRect",W.BOOL,[W.HWND,C.POINTER(W.RECT),W.BOOL])
    brush=sig(gdi,"CreateSolidBrush",W.HBRUSH,[W.DWORD])
    delete=sig(gdi,"DeleteObject",W.BOOL,[W.HANDLE])
    text_color=sig(gdi,"SetTextColor",W.DWORD,[W.HDC,W.DWORD])
    bk_mode=sig(gdi,"SetBkMode",C.c_int,[W.HDC,C.c_int])
    stock=sig(gdi,"GetStockObject",W.HANDLE,[C.c_int])
    select=sig(gdi,"SelectObject",W.HANDLE,[W.HDC,W.HANDLE])

    def rgb(r,g,b):return r|(g<<8)|(b<<16)
    try:user.SetProcessDPIAware()
    except Exception:pass
    label=[f"+ FRIDAY TEACH {seconds}s"]
    bg=brush(rgb(18,38,38));edge=brush(rgb(128,235,194))
    if not bg or not edge:raise RuntimeError("Could not prepare visible indicator.")
    @WNDPROC
    def proc(hwnd,msg,wparam,lparam):
        if msg==0x0084:return -1  # HTTRANSPARENT
        if msg==0x0021:return 3   # MA_NOACTIVATE
        if msg==0x000F:
            ps=PAINTSTRUCT();hdc=begin(hwnd,C.byref(ps))
            if hdc:
                rect=W.RECT();client_rect(hwnd,C.byref(rect))
                fill(hdc,C.byref(rect),bg);frame(hdc,C.byref(rect),edge)
                old=select(hdc,stock(17));bk_mode(hdc,1);text_color(hdc,rgb(171,248,214))
                rect.left+=8;rect.right-=5
                draw(hdc,label[0],len(label[0]),C.byref(rect),0x20|0x04|0x800)
                if old:select(hdc,old)
                end(hwnd,C.byref(ps))
            return 0
        return default(hwnd,msg,wparam,lparam)

    instance=get_module(None);name="FridayTeachVisibleCursor"
    cls=WNDCLASS(0,proc,0,0,instance,None,None,None,None,name)
    if not register(C.byref(cls)):raise RuntimeError("Could not register visible teaching marker.")
    hwnd=None
    steps=[];reason="timeout";announced=False
    try:
        # No activation, no click capture, topmost passive indicator.
        ex=0x00080000|0x00000080|0x00000020|0x08000000|0x00000008
        width,height=188,30
        hwnd=create(ex,name,"FRIDAY Teach marker",0x80000000,40,40,width,height,None,None,instance,None)
        if not hwnd or not layered(hwnd,0,244,2):raise RuntimeError("Could not show teaching marker.")
        show(hwnd,4);update(hwnd)
        if not visible(hwnd):raise RuntimeError("Teaching marker not visible.")
        # No app sampling or pointer query until the visible marker exists.
        emit({"type":"ready","synthetic":False})
        announced=True
        deadline=time.monotonic()+seconds;last_poll=0.;last_count=-1
        message=W.MSG()
        while time.monotonic()<deadline:
            if stop_file.exists():reason="stopped";break
            while peek(C.byref(message),None,0,0,1):
                translate(C.byref(message));dispatch(C.byref(message))
            if not alive(hwnd) or not visible(hwnd):reason="indicator_closed";break
            # Only transient coordinates are used to position THIS window.
            point=W.POINT()
            if not cursor(C.byref(point)):reason="indicator_unavailable";break
            info=MONITORINFO();info.cbSize=C.sizeof(info)
            if not monitor_info(monitor(point,2),C.byref(info)):reason="indicator_unavailable";break
            x=max(info.rcWork.left,min(point.x+20,info.rcWork.right-width))
            y=max(info.rcWork.top,min(point.y+22,info.rcWork.bottom-height))
            if not position(hwnd,W.HWND(-1),x,y,0,0,0x0010|0x0001|0x0200):
                reason="indicator_unavailable";break
            now=time.monotonic()
            count=max(0,int(deadline-now+0.999))
            if count!=last_count:
                label[0]=f"+ FRIDAY TEACH {count}s";invalidate(hwnd,None,True);last_count=count
            if now-last_poll>=0.25:
                last_poll=now
                active=foreground()
                if active and active!=hwnd:
                    pid=W.DWORD(0);pid_for(active,C.byref(pid))
                    handle=open_proc(0x1000,False,pid.value) if pid.value else None
                    if handle:
                        try:
                            # Executable identity only, not app/window title or document path.
                            buf=C.create_unicode_buffer(32768);length=W.DWORD(len(buf))
                            if image_name(handle,0,buf,C.byref(length)):
                                append_alias(steps,alias_for_executable(buf.value))
                        finally:close_proc(handle)
                if len(steps)>=MAX_STEPS:reason="step_limit";break
            time.sleep(0.075)
    finally:
        if hwnd and alive(hwnd):destroy(hwnd)
        unregister(name,instance);delete(bg);delete(edge)
    if announced:
        emit({"type":"finished","synthetic":False,"apps":steps,"reason":reason})


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("operation",choices=("fixture","observe"))
    parser.add_argument("--seconds",type=int,default=60)
    parser.add_argument("--stop-file",type=Path)
    args=parser.parse_args()
    try:
        if args.operation=="fixture":synthetic()
        elif not args.stop_file or not 10<=args.seconds<=120:raise ValueError("Invalid bounded session.")
        else:observe(args.seconds,args.stop_file)
    except Exception:
        emit({"type":"error","error":"Visible teaching session could not run. No hidden recording."})
        raise SystemExit(1)
