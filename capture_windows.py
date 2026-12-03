"""Capture geometry for selected WoW executable; ordinary Windows API only."""
import ctypes, ctypes.wintypes as wt, os, logging
from pathlib import Path
class Windows:
    def __init__(self):
        self.u=ctypes.WinDLL('user32',use_last_error=True); self.k=ctypes.WinDLL('kernel32',use_last_error=True)
        try:self.u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            try:self.u.SetProcessDPIAware()
            except Exception:pass
        self.reason="Waiting for game window"
        self.u.GetForegroundWindow.restype=wt.HWND
        self.u.GetWindowThreadProcessId.argtypes=[wt.HWND,ctypes.POINTER(wt.DWORD)]
        self.u.GetClientRect.argtypes=[wt.HWND,ctypes.POINTER(wt.RECT)]
        self.u.ClientToScreen.argtypes=[wt.HWND,ctypes.POINTER(wt.POINT)]
        self.u.IsWindow.argtypes=[wt.HWND];self.u.IsIconic.argtypes=[wt.HWND];self.u.IsWindowVisible.argtypes=[wt.HWND]
        self.u.GetWindow.argtypes=[wt.HWND,wt.UINT];self.u.GetWindow.restype=wt.HWND
        self.u.GetWindowRect.argtypes=[wt.HWND,ctypes.POINTER(wt.RECT)]
        self.u.WindowFromPoint.argtypes=[wt.POINT];self.u.WindowFromPoint.restype=wt.HWND
        self.u.GetAncestor.argtypes=[wt.HWND,wt.UINT];self.u.GetAncestor.restype=wt.HWND
        self.k.OpenProcess.argtypes=[wt.DWORD,wt.BOOL,wt.DWORD];self.k.OpenProcess.restype=wt.HANDLE
        self.k.QueryFullProcessImageNameW.argtypes=[wt.HANDLE,wt.DWORD,wt.LPWSTR,ctypes.POINTER(wt.DWORD)]
        self.k.CloseHandle.argtypes=[wt.HANDLE]
        self.enum_proc=ctypes.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
        self.u.EnumWindows.argtypes=[self.enum_proc,wt.LPARAM]
    def executable(self,hwnd):
        if not hwnd:return False
        pid=wt.DWORD();self.u.GetWindowThreadProcessId(hwnd,ctypes.byref(pid));h=self.k.OpenProcess(0x1000,False,pid.value)
        if not h:return False
        try:
            buf=ctypes.create_unicode_buffer(32768);n=wt.DWORD(len(buf))
            if not self.k.QueryFullProcessImageNameW(h,0,buf,ctypes.byref(n)):return False
            return Path(buf.value)
        finally:self.k.CloseHandle(h)
    def game_window(self,pids):
        found=[]
        @self.enum_proc
        def visit(hwnd,_):
            if self.u.IsWindowVisible(hwnd):
                pid=wt.DWORD();self.u.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
                if pid.value in pids:
                    r=wt.RECT()
                    if self.u.GetClientRect(hwnd,ctypes.byref(r)) and r.right>320 and r.bottom>180:
                        found.append((hwnd,r.right*r.bottom))
            return True
        self.u.EnumWindows(visit,0)
        fg=self.u.GetForegroundWindow()
        return fg if any(h==fg for h,_ in found) else max(found,key=lambda i:i[1])[0] if found else None
    def owns_point(self,hwnd,x,y):
        hit=self.u.WindowFromPoint(wt.POINT(int(x),int(y)))
        return bool(hit and self.u.GetAncestor(hit,2)==hwnd)
    def owns_bridge(self,hwnd,region,anchor):
        # Test only the decoded bridge, not the whole 320x128 search rectangle.
        # Never accept a matching packet from another application over the game.
        return all(self.owns_point(hwnd,region['left']+int(anchor.x+(i%anchor.cols+.5)*anchor.pitch),
                                    region['top']+int(anchor.y+(i//anchor.cols+.5)*anchor.pitch))
                   for i in range(120))
    def region(self,hwnd,position='TOPLEFT'):
        if not hwnd or not self.u.IsWindow(hwnd):
            self.reason='Selected game running — waiting for its window';return None
        if self.u.IsIconic(hwnd) or not self.u.IsWindowVisible(hwnd):
            self.reason='WoW minimized or hidden — waiting';return None
        r=wt.RECT();p=wt.POINT(0,0)
        if not self.u.GetClientRect(hwnd,ctypes.byref(r)) or not self.u.ClientToScreen(hwnd,ctypes.byref(p)):
            self.reason='Unable to locate WoW client area';return None
        if r.right<320 or r.bottom<128:
            self.reason='WoW client area too small';return None
        geometry=(hwnd,p.x,p.y,r.right,r.bottom)
        if geometry!=getattr(self,'last_geometry',None):
            self.last_geometry=geometry
            logging.getLogger('AltSync.companion').info(
                'Game capture geometry: HWND %s; client origin (%s, %s); size %sx%s',*geometry)
        # The former full-rectangle Z-order check rejected invisible borders,
        # overlapping windows outside the actual bridge, and some overlays.
        # Gate on the immediate origin, then verify every decoded cell belongs
        # to the selected game before accepting any identity.
        from positions import capture_offset
        ox,oy,w,h=capture_offset(r.right,r.bottom,position,getattr(self,'capture_width',512))
        if not any(self.owns_point(hwnd,p.x+ox+x,p.y+oy+y) for x,y in ((2,2),(w//2,h//2),(w-3,h-3))):
            self.reason='WoW marker region is covered — expose the selected position';return None
        self.reason='WoW corner available'
        return dict(left=p.x+ox,top=p.y+oy,width=w,height=h)
