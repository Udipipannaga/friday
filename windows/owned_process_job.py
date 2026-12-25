"""Windows kill-on-close job for only child processes owned by this launcher."""
import ctypes as c
from ctypes import wintypes as w

class IO_COUNTERS(c.Structure):
    _fields_=[(n,c.c_ulonglong) for n in ('ReadOperationCount','WriteOperationCount','OtherOperationCount','ReadTransferCount','WriteTransferCount','OtherTransferCount')]
class BASIC(c.Structure):
    _fields_=[('PerProcessUserTimeLimit',c.c_longlong),('PerJobUserTimeLimit',c.c_longlong),('LimitFlags',w.DWORD),('MinimumWorkingSetSize',c.c_size_t),('MaximumWorkingSetSize',c.c_size_t),('ActiveProcessLimit',w.DWORD),('Affinity',c.c_size_t),('PriorityClass',w.DWORD),('SchedulingClass',w.DWORD)]
class EXTENDED(c.Structure):
    _fields_=[('BasicLimitInformation',BASIC),('IoInfo',IO_COUNTERS),('ProcessMemoryLimit',c.c_size_t),('JobMemoryLimit',c.c_size_t),('PeakProcessMemoryUsed',c.c_size_t),('PeakJobMemoryUsed',c.c_size_t)]

class OwnedProcessJob:
    def __init__(self):
        self.kernel=c.WinDLL('kernel32',use_last_error=True)
        k=self.kernel
        k.CreateJobObjectW.argtypes=[c.c_void_p,w.LPCWSTR];k.CreateJobObjectW.restype=w.HANDLE
        k.SetInformationJobObject.argtypes=[w.HANDLE,c.c_int,c.c_void_p,w.DWORD];k.SetInformationJobObject.restype=w.BOOL
        k.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE];k.AssignProcessToJobObject.restype=w.BOOL
        k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
        self.handle=k.CreateJobObjectW(None,None)
        if not self.handle:raise c.WinError(c.get_last_error())
        limits=EXTENDED();limits.BasicLimitInformation.LimitFlags=0x2000
        if not k.SetInformationJobObject(self.handle,9,c.byref(limits),c.sizeof(limits)):
            code=c.get_last_error();self.close();raise c.WinError(code)
    def add(self,proc):
        if proc.poll() is not None or not self.kernel.AssignProcessToJobObject(self.handle,w.HANDLE(int(proc._handle))):
            raise RuntimeError('Could not establish owned Windows child lifetime; stopped this newly created process.')
    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle);self.handle=None
