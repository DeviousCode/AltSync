"""Windows current-user DPAPI storage; no embedded encryption key."""
import ctypes as c, ctypes.wintypes as w, os, json
from pathlib import Path

class Blob(c.Structure):
    _fields_=[('cbData',w.DWORD),('pbData',c.POINTER(c.c_ubyte))]

def protect(data, decrypt=False):
    if os.name!='nt':raise RuntimeError('DPAPI requires Windows')
    crypt=c.WinDLL('crypt32',use_last_error=True);kernel=c.WinDLL('kernel32',use_last_error=True)
    buf=(c.c_ubyte*len(data)).from_buffer_copy(data); src=Blob(len(data),buf); out=Blob()
    f=crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    f.argtypes=[c.POINTER(Blob),c.c_void_p,c.c_void_p,c.c_void_p,c.c_void_p,w.DWORD,c.POINTER(Blob)];f.restype=w.BOOL
    kernel.LocalFree.argtypes=[w.HLOCAL];kernel.LocalFree.restype=w.HLOCAL
    if not f(c.byref(src),None,None,None,None,1,c.byref(out)):raise c.WinError(c.get_last_error())
    try:return c.string_at(out.pbData,out.cbData)
    finally:kernel.LocalFree(c.cast(out.pbData,w.HLOCAL))

def base():
    folder=Path(os.environ.get('LOCALAPPDATA',str(Path.home()))) / 'SushiCode' / 'AltSync'
    return folder/'CloudflareTest' if os.environ.get('ALTSYNC_TEST_PROFILE')=='1' else folder
def read(name):
    p=base()/name
    return json.loads(protect(p.read_bytes(),True)) if p.exists() else {}
def write(name,value):
    p=base()/name;p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix('.tmp');tmp.write_bytes(protect(json.dumps(value).encode()));tmp.replace(p)
def remove(name): (base()/name).unlink(missing_ok=True)
