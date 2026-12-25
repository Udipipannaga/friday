"""FRIDAY's visible execution indicator. No screen capture or input injection."""
import argparse, json, ntpath, os, queue, re, threading, time

APP_LABELS={'calculator':'Calculator','notepad':'Notepad','vscode':'VS Code','google':'Google','youtube':'YouTube'}
W,H=220,35
def trusted_app_path(app,path,system_root,program_files,local_appdata):
    path=ntpath.normcase(ntpath.normpath(path))
    root=ntpath.normcase(ntpath.normpath(system_root))
    dirs=[ntpath.normcase(ntpath.normpath(p)) for p in program_files if p]
    if app=='calculator':
        if path==ntpath.join(root,'system32','calc.exe'):return True
        pkg=r'microsoft\.windowscalculator_[a-z0-9._-]+\\calculatorapp\.exe'
    elif app=='notepad':
        if path in (ntpath.join(root,'system32','notepad.exe'),ntpath.join(root,'notepad.exe')):return True
        pkg=r'microsoft\.windowsnotepad_[a-z0-9._-]+\\notepad\\notepad\.exe'
    elif app=='vscode':
        options=[ntpath.join(d,'microsoft vs code','code.exe') for d in dirs]
        if local_appdata:options.append(ntpath.join(ntpath.normcase(ntpath.normpath(local_appdata)),'programs','microsoft vs code','code.exe'))
        return path in options
    else:return False
    return any(path.startswith(prefix:=ntpath.join(d,'windowsapps')+'\\') and re.fullmatch(pkg,path[len(prefix):]) for d in dirs)

def anchor(width,height):return (max(0,(width-W)//2),min(48,max(0,height-H)))
def target_point(rect,width,height):
    x1,y1,x2,y2=rect
    if x2<=x1 or y2<=y1 or x2<=0 or y2<=0 or x1>=width or y1>=height:return None
    return (max(0,min(x1+16,width-W)),max(0,min(y1+16,height-H)))
def interpolate(start,end,t):
    t=min(1,max(0,t));t=t*t*(3-2*t)
    return tuple(round(a+(b-a)*t) for a,b in zip(start,end))

def emit(data):print(json.dumps(data),flush=True)
def fixture():
    assert trusted_app_path('calculator',r'C:\Program Files\WindowsApps\Microsoft.WindowsCalculator_11.0_x64__8wekyb3d8bbwe\CalculatorApp.exe',r'C:\Windows',[r'C:\Program Files'],'')
    assert not trusted_app_path('calculator',r'C:\Temp\CalculatorApp.exe',r'C:\Windows',[r'C:\Program Files'],'')
    assert not trusted_app_path('google',r'C:\Windows\System32\calc.exe',r'C:\Windows',[r'C:\Program Files'],'')
    assert target_point((300,200,600,400),1280,720)==(316,216)
    assert target_point((-500,-200,-300,-100),1280,720) is None
    assert interpolate((10,20),(30,40),.5)==(20,30)
    emit({'fixture':True,'target_verified':True,'input_injected':False,'screen_capture':False})

def run(app):
    import ctypes as C
    from ctypes import wintypes as V
    user=C.WinDLL('user32',use_last_error=True);kernel=C.WinDLL('kernel32',use_last_error=True);gdi=C.WinDLL('gdi32',use_last_error=True)
    LP=C.c_ssize_t;PROC=C.WINFUNCTYPE(LP,V.HWND,V.UINT,V.WPARAM,V.LPARAM)
    class WC(C.Structure):
        _fields_=[('style',V.UINT),('proc',PROC),('extra',C.c_int),('wndextra',C.c_int),('instance',V.HINSTANCE),('icon',V.HICON),('cursor',V.HCURSOR),('background',V.HBRUSH),('menu',V.LPCWSTR),('name',V.LPCWSTR)]
    class PS(C.Structure):
        _fields_=[('hdc',V.HDC),('erase',V.BOOL),('rect',V.RECT),('restore',V.BOOL),('update',V.BOOL),('reserved',C.c_byte*32)]
    def sig(dll,name,ret,args):
        f=getattr(dll,name);f.restype=ret;f.argtypes=args;return f
    module=sig(kernel,'GetModuleHandleW',V.HINSTANCE,[V.LPCWSTR])
    register=sig(user,'RegisterClassW',V.ATOM,[C.POINTER(WC)])
    unregister=sig(user,'UnregisterClassW',V.BOOL,[V.LPCWSTR,V.HINSTANCE])
    create=sig(user,'CreateWindowExW',V.HWND,[V.DWORD,V.LPCWSTR,V.LPCWSTR,V.DWORD,C.c_int,C.c_int,C.c_int,C.c_int,V.HWND,V.HMENU,V.HINSTANCE,V.LPVOID])
    default=sig(user,'DefWindowProcW',LP,[V.HWND,V.UINT,V.WPARAM,V.LPARAM])
    layer=sig(user,'SetLayeredWindowAttributes',V.BOOL,[V.HWND,V.DWORD,V.BYTE,V.DWORD])
    show=sig(user,'ShowWindow',V.BOOL,[V.HWND,C.c_int]);update=sig(user,'UpdateWindow',V.BOOL,[V.HWND]);visible=sig(user,'IsWindowVisible',V.BOOL,[V.HWND]);destroy=sig(user,'DestroyWindow',V.BOOL,[V.HWND])
    pos=sig(user,'SetWindowPos',V.BOOL,[V.HWND,V.HWND,C.c_int,C.c_int,C.c_int,C.c_int,V.UINT])
    peek=sig(user,'PeekMessageW',V.BOOL,[C.POINTER(V.MSG),V.HWND,V.UINT,V.UINT,V.UINT]);translate=sig(user,'TranslateMessage',V.BOOL,[C.POINTER(V.MSG)]);dispatch=sig(user,'DispatchMessageW',LP,[C.POINTER(V.MSG)])
    begin=sig(user,'BeginPaint',V.HDC,[V.HWND,C.POINTER(PS)]);end=sig(user,'EndPaint',V.BOOL,[V.HWND,C.POINTER(PS)])
    fill=sig(user,'FillRect',C.c_int,[V.HDC,C.POINTER(V.RECT),V.HBRUSH]);draw=sig(user,'DrawTextW',C.c_int,[V.HDC,V.LPCWSTR,C.c_int,C.POINTER(V.RECT),V.UINT])
    invalidate=sig(user,'InvalidateRect',V.BOOL,[V.HWND,C.POINTER(V.RECT),V.BOOL])
    brush=sig(gdi,'CreateSolidBrush',V.HBRUSH,[V.DWORD]);pen=sig(gdi,'CreatePen',V.HPEN,[C.c_int,C.c_int,V.DWORD]);select=sig(gdi,'SelectObject',V.HANDLE,[V.HDC,V.HANDLE]);delete=sig(gdi,'DeleteObject',V.BOOL,[V.HANDLE]);polygon=sig(gdi,'Polygon',V.BOOL,[V.HDC,C.POINTER(V.POINT),C.c_int]);color=sig(gdi,'SetTextColor',V.DWORD,[V.HDC,V.DWORD]);bk=sig(gdi,'SetBkMode',C.c_int,[V.HDC,C.c_int]);stock=sig(gdi,'GetStockObject',V.HANDLE,[C.c_int])
    foreground=sig(user,'GetForegroundWindow',V.HWND,[]);pid_for=sig(user,'GetWindowThreadProcessId',V.DWORD,[V.HWND,C.POINTER(V.DWORD)]);getrect=sig(user,'GetWindowRect',V.BOOL,[V.HWND,C.POINTER(V.RECT)])
    openproc=sig(kernel,'OpenProcess',V.HANDLE,[V.DWORD,V.BOOL,V.DWORD]);image=sig(kernel,'QueryFullProcessImageNameW',V.BOOL,[V.HANDLE,V.DWORD,V.LPWSTR,C.POINTER(V.DWORD)]);close=sig(kernel,'CloseHandle',V.BOOL,[V.HANDLE])
    def rgb(r,g,b):return r|(g<<8)|(b<<16)
    try:user.SetProcessDPIAware()
    except Exception:pass
    width,height=user.GetSystemMetrics(0),user.GetSystemMetrics(1)
    origin=anchor(width,height);loc=origin;label=['FRIDAY · Opening '+APP_LABELS[app]]
    if app in {'google','youtube'}:label[0]='FRIDAY · Opening website'
    key=rgb(255,0,255);transparent=brush(key);dark=brush(rgb(15,29,39));white=pen(0,2,rgb(255,255,255))
    @PROC
    def proc(hwnd,msg,w,l):
        if msg==0x84:return -1
        if msg==0x21:return 3
        if msg==0x0F:
            ps=PS();hdc=begin(hwnd,C.byref(ps))
            if hdc:
                fill(hdc,C.byref(V.RECT(0,0,W,H)),transparent)
                oldb=select(hdc,dark);oldp=select(hdc,white)
                points=(V.POINT*7)(V.POINT(3,3),V.POINT(3,28),V.POINT(10,21),V.POINT(17,32),V.POINT(22,28),V.POINT(16,18),V.POINT(26,17))
                polygon(hdc,points,len(points));select(hdc,oldp);select(hdc,oldb)
                fill(hdc,C.byref(V.RECT(30,5,W-1,H-5)),dark)
                old=select(hdc,stock(17));bk(hdc,1);color(hdc,rgb(255,255,255))
                draw(hdc,label[0],-1,C.byref(V.RECT(36,5,W-5,H-5)),0x20|0x04|0x800);select(hdc,old)
                end(hwnd,C.byref(ps))
            return 0
        return default(hwnd,msg,w,l)
    inst=module(None);name='FRIDAYExecutionPointer'
    if not register(C.byref(WC(0,proc,0,0,inst,None,None,None,None,name))):raise RuntimeError('Marker class failed')
    hwnd=None;verified=False
    def pump():
        msg=V.MSG()
        while peek(C.byref(msg),None,0,0,1):translate(C.byref(msg));dispatch(C.byref(msg))
        if not visible(hwnd):raise RuntimeError('Marker no longer visible')
    def move(dest,duration=.28):
        nonlocal loc
        start=loc;clock=time.monotonic()
        while True:
            t=(time.monotonic()-clock)/duration;loc=interpolate(start,dest,t)
            if not pos(hwnd,V.HWND(-1),*loc,0,0,0x10|0x1|0x200):raise RuntimeError('Marker positioning failed')
            pump()
            if t>=1:break
            time.sleep(.016)
    def verified_target(which):
        if which not in {'calculator','notepad','vscode'}:return None
        target=foreground()
        if not target or target==hwnd or not visible(target):return None
        pid=V.DWORD();pid_for(target,C.byref(pid));h=openproc(0x1000,False,pid.value) if pid.value else None
        if not h:return None
        try:
            buf=C.create_unicode_buffer(32768);size=V.DWORD(len(buf))
            if not image(h,0,buf,C.byref(size)):return None
            if not trusted_app_path(which,buf.value,os.environ.get('SystemRoot',r'C:\Windows'),[os.environ.get('ProgramFiles'),os.environ.get('ProgramFiles(x86)')],os.environ.get('LOCALAPPDATA')):return None
            rect=V.RECT()
            if foreground()!=target or not getrect(target,C.byref(rect)):return None
            return target_point((rect.left,rect.top,rect.right,rect.bottom),width,height)
        finally:close(h)
    q=queue.Queue()
    def input_line():
        try:q.put(json.loads(input()))
        except Exception:q.put({'ok':False})
    try:
        hwnd=create(0x80000|0x80|0x20|0x08000000|8,name,'FRIDAY execution pointer',0x80000000,*origin,W,H,None,None,inst,None)
        if not hwnd or not layer(hwnd,key,0,1):raise RuntimeError('Could not create marker')
        show(hwnd,4);update(hwnd);pump();emit({'ready':True})
        threading.Thread(target=input_line,daemon=True).start()
        deadline=time.monotonic()+6;status=None
        while time.monotonic()<deadline:
            pump()
            try:status=q.get_nowait();break
            except queue.Empty:time.sleep(.025)
        if status is None:raise RuntimeError('Execution marker timed out')
        if not status.get('ok'):label[0]='FRIDAY · Action stopped'
        elif status.get('launch_requested'):
            label[0]='FRIDAY · Launch requested'
            # Only verified foreground app geometry; never infer or move over unverified windows.
            which=status.get('target',app);until=time.monotonic()+1.6;dest=None
            while time.monotonic()<until:
                pump();dest=verified_target(which)
                if dest:break
                time.sleep(.05)
            if dest:label[0]='FRIDAY · App visible';invalidate(hwnd,None,True);move(dest);verified=True
            else:label[0]='FRIDAY · Launch requested'
        elif status.get('stored'):label[0]='FRIDAY · Scratch file saved'
        else:label[0]='FRIDAY · No launch confirmed'
        invalidate(hwnd,None,True);endtime=time.monotonic()+.55
        while time.monotonic()<endtime:pump();time.sleep(.02)
        if loc!=origin:move(origin)
        emit({'finished':True,'target_verified':verified,'input_injected':False,'screen_capture':False})
    finally:
        if hwnd:destroy(hwnd)
        unregister(name,inst)
        for obj in (transparent,dark,white):
            if obj:delete(obj)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('operation',choices=['fixture','show']);p.add_argument('--app',choices=APP_LABELS);a=p.parse_args()
    try:
        if a.operation=='fixture':fixture()
        elif a.app:run(a.app)
        else:raise ValueError('Missing app')
    except Exception:
        emit({'error':'Execution pointer unavailable'});raise SystemExit(1)
