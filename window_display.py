"""Monitor metrics for the companion window; no game capture dependencies."""
from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Display:
    left: int
    top: int
    right: int
    bottom: int
    scale: float

    def fit(self, x, y, width, height):
        width = max(1, min(width, self.right-self.left))
        height = max(1, min(height, self.bottom-self.top))
        return (max(self.left, min(x, self.right-width)),
                max(self.top, min(y, self.bottom-height)), width, height)


def window_display(root):
    fallback = Display(0, 0, root.winfo_screenwidth(), root.winfo_screenheight(),
                       float(root.tk.call('tk', 'scaling'))/(96/72))
    if os.name != 'nt':
        return fallback
    import ctypes as c
    from ctypes import wintypes as w

    class MonitorInfo(c.Structure):
        _fields_ = [('size', w.DWORD), ('monitor', w.RECT),
                    ('work', w.RECT), ('flags', w.DWORD)]

    user = c.WinDLL('user32', use_last_error=True)
    user.GetAncestor.argtypes = [w.HWND, w.UINT]
    user.GetAncestor.restype = w.HWND
    user.MonitorFromWindow.argtypes = [w.HWND, w.DWORD]
    user.MonitorFromWindow.restype = w.HANDLE
    user.GetMonitorInfoW.argtypes = [w.HANDLE, c.POINTER(MonitorInfo)]
    user.GetMonitorInfoW.restype = w.BOOL
    hwnd = user.GetAncestor(root.winfo_id(), 2) or root.winfo_id()
    monitor = user.MonitorFromWindow(hwnd, 2)  # nearest monitor
    info = MonitorInfo(size=c.sizeof(MonitorInfo))
    if not user.GetMonitorInfoW(monitor, c.byref(info)):
        return fallback
    scale = fallback.scale
    try:
        user.GetDpiForWindow.argtypes = [w.HWND]
        user.GetDpiForWindow.restype = w.UINT
        dpi = user.GetDpiForWindow(hwnd)
        if dpi:
            scale = dpi/96
    except (OSError, AttributeError):
        pass
    r = info.work
    return Display(r.left, r.top, r.right, r.bottom, scale)
