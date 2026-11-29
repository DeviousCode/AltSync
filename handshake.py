"""Bounded capture policy and Windows directory change notifications."""
import ctypes
from pathlib import Path


class Handshake:
    def __init__(self):
        self.deadline = 0
        self.value = None
        self.ignore_until = 0

    def begin(self, now):
        if self.scanning(now):
            return False
        self.value = None
        self.deadline = now + 120
        return True

    def scanning(self, now):
        return now < self.deadline

    def confirm(self, value, now):
        self.value = value
        self.deadline = 0
        self.ignore_until = now + 2

    def changed(self, now):
        return now >= self.ignore_until and self.begin(now)


class FileWake:
    """OS watches WTF writes; no file contents or SavedVariables are read."""
    def __init__(self, exe):
        from ctypes import wintypes as w
        self.k = ctypes.WinDLL('kernel32', use_last_error=True)
        self.k.FindFirstChangeNotificationW.argtypes = [w.LPCWSTR, w.BOOL, w.DWORD]
        self.k.FindFirstChangeNotificationW.restype = w.HANDLE
        self.k.FindNextChangeNotification.argtypes = [w.HANDLE]
        self.k.FindCloseChangeNotification.argtypes = [w.HANDLE]
        self.k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
        self.handle = self.k.FindFirstChangeNotificationW(
            str(Path(exe).parent / 'WTF'), True, 0x10)  # LAST_WRITE
        if self.handle in (None, ctypes.c_void_p(-1).value):
            self.handle = None
            raise ctypes.WinError(ctypes.get_last_error())

    def changed(self):
        result = self.k.WaitForSingleObject(self.handle, 0)
        if result == 0:
            if not self.k.FindNextChangeNotification(self.handle):
                raise ctypes.WinError(ctypes.get_last_error())
            return True
        if result == 0xffffffff:
            raise ctypes.WinError(ctypes.get_last_error())
        return False

    def close(self):
        if self.handle:
            self.k.FindCloseChangeNotification(self.handle)
            self.handle = None
