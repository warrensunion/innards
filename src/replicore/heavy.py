"""One heavy job at a time across every project on this laptop.

The projects share a Windows named mutex. Wrap anything that keeps the machine busy for more than a couple of minutes:

    with heavy_job():
        ...
"""

from __future__ import annotations

import ctypes
import sys
from contextlib import contextmanager

NAME = "Global\\projects-heavy-job"
_GOT_IT, _HOLDER_DIED, _TIMED_OUT = 0x0, 0x80, 0x102


@contextmanager
def heavy_job(name: str = NAME):
    if sys.platform != "win32":
        yield
        return
    import _winapi  # only on Windows

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p)
    for call in (kernel.WaitForSingleObject, kernel.ReleaseMutex, kernel.CloseHandle):
        call.argtypes = (ctypes.c_void_p, ctypes.c_uint32) if call is kernel.WaitForSingleObject else (ctypes.c_void_p,)
    handle = kernel.CreateMutexW(None, 0, name)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        state = kernel.WaitForSingleObject(handle, 0)
        if state == _TIMED_OUT:
            print("Waiting for another heavy job on this laptop to finish", flush=True)
            # One long wait, because each new one starts at the end of the line. Python lets Ctrl+C end this kind.
            state = _winapi.WaitForMultipleObjects([handle], False, _winapi.INFINITE)
        if state not in (_GOT_IT, _HOLDER_DIED):  # a dead holder still hands the lock over
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            yield
        finally:
            kernel.ReleaseMutex(handle)
    finally:
        kernel.CloseHandle(handle)
