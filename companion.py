"""Windows tray prototype. No Discord personal tokens, no game memory access."""
import json,os,sys,threading,time,queue,urllib.request,urllib.error,webbrowser
from pathlib import Path
from activity import Activity
from secure_store import base,read,write,remove
from game_install import scan as scan_games, install
from session_bridge import scan, Session
from handshake import Handshake, FileWake
from positions import POSITIONS, discover
from host_endpoint import load_origin
from backend_session import BackendSession, SupersededSession
from version import __version__
ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))

BASE=load_origin(ROOT)

def post(path,data,token=None):
    headers={'Content-Type':'application/json','User-Agent':'SushiCode-AltSync/0.8'}
    if token:headers['Authorization']='Bearer '+token
    req=urllib.request.Request(BASE+path,data=json.dumps(data).encode(),headers=headers,method='POST')
    # Never follow redirects with a bearer credential.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(req,timeout=8) as res:return json.load(res)

def get_settings():
    try:
        path=base()/'settings.json'
        # Developer test profile may inherit non-secret UI/game settings only.
        if os.environ.get('ALTSYNC_TEST_PROFILE')=='1' and not path.exists():path=base().parent/'settings.json'
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError):return {}

def save_settings(settings):
    base().mkdir(parents=True,exist_ok=True);p=base()/'settings.json';tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(settings),encoding='utf-8');tmp.replace(p)

class Worker:
    def __init__(self,notify,config):
        self.notify=notify;self.config=config;self.stop=threading.Event();self.wake=threading.Event();self.thread=None;self.rescan=threading.Event()
    def start(self):
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def run(self):
        import psutil,mss,logging
        from logging.handlers import RotatingFileHandler
        from mss.exception import ScreenShotError
        from capture_windows import Windows
        log=logging.getLogger('AltSync.companion');log.setLevel(logging.INFO)
        try:
            folder=base()/'logs';folder.mkdir(parents=True,exist_ok=True)
            if not log.handlers:log.addHandler(RotatingFileHandler(folder/'companion-session.log',maxBytes=128000,backupCount=1,encoding='utf-8'))
            for handler in log.handlers:handler.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
        except OSError:pass
        win=Windows();activity=Activity(renew=30);session=Session();anchor=None
        backend=BackendSession(BASE,post)
        handshake=Handshake();file_wake=None;watch_failed=False
        log.info('Companion %s starting; nine-position handshake bar',__version__)
        was_scanning=False;capture_count=0;selected_position=None
        next_process=0;next_search=0;pids=set();discord=False;hwnd=None;selected=None
        last_revision=0;last_status=None;active_token=None;bad_token=None;screen=None;last_sent_pulse=None;last_result=''
        def status(s):
            nonlocal last_status
            if s!=last_status:last_status=s;self.notify(s);log.info('%s',s)
        def transmit(value,token,now):
            nonlocal bad_token,last_result,last_sent_pulse
            try:
                result=backend.send(value,token)
                if backend.hosted:activity.renew=max(60,min(240,int(result.get('heartbeat_interval',60))))
                activity.accepted(value,now);last_sent_pulse=session.seen if value else None
                last_result=result.get('result','Host acknowledged')
                if last_result!='Heartbeat accepted':log.info('Host response: %s',last_result)
                return True
            except SupersededSession:
                bad_token=token;activity.accepted(None,now);last_result='A newer companion session is active. Reconnect explicitly.'
            except urllib.error.HTTPError as e:
                if e.code==401:bad_token=token;activity.accepted(None,now);last_result='Authorization expired. Reconnect from the dashboard.'
                else:activity.failed(now);last_result=f'Host unavailable (HTTP {e.code}); will retry.'
            except (OSError,ValueError):activity.failed(now);last_result='Waiting for AltSync host; will retry.'
            return False
        try:
            while not self.stop.is_set():
                now=time.monotonic();cfg=self.config();token=cfg.get('token');exe=cfg.get('exe');follow=cfg.get('follow',True)
                if active_token and token!=active_token:
                    if activity.sent:transmit(None,active_token,now)
                    activity=Activity(renew=30);session.clear();handshake=Handshake();anchor=None;last_sent_pulse=None;last_result='';next_search=0
                active_token=token
                revision=cfg.get('server_revision',0)
                if revision!=last_revision:activity.last=-1e9;last_revision=revision
                position=cfg.get('position','TOPLEFT')
                if position not in POSITIONS.values():position='TOPLEFT'
                if position!=selected_position:
                    selected_position=position;session.clear();anchor=None;next_search=0
                    handshake=Handshake();handshake.begin(now)
                if exe!=selected:
                    selected=exe;next_process=0;session.clear();anchor=None;hwnd=None;next_search=0;pids=set()
                    handshake=Handshake();watch_failed=False
                    if file_wake:file_wake.close();file_wake=None
                    if exe:
                        try:file_wake=FileWake(exe)
                        except OSError:watch_failed=True;log.exception('File watcher unavailable')
                inactive=not token or token==bad_token or not exe or cfg.get('paused')
                if inactive:
                    session.clear();handshake=Handshake();anchor=None;next_process=0;pids=set();hwnd=None
                    if token and token!=bad_token and activity.due(None,now):transmit(None,token,now)
                    if screen:screen.close();screen=None
                    status('Paused' if cfg.get('paused') else 'Authorization expired. Reconnect.' if token and token==bad_token else 'Connect Discord and select your game')
                    self.wake.wait(5);self.wake.clear();continue
                if now>=next_process:
                    previous_pids=pids
                    pids=set();discord=False
                    for proc in psutil.process_iter(['name','exe']):
                        try:
                            info=proc.info;name=(info['name'] or '').lower()
                            if name in ('discord.exe','discordptb.exe','discordcanary.exe'):discord=True
                            if info['exe'] and os.path.normcase(os.path.abspath(info['exe']))==os.path.normcase(os.path.abspath(exe)):pids.add(proc.pid)
                        except (psutil.Error,OSError):pass
                    new_hwnd=win.game_window(pids) if pids and (discord or not follow) else None
                    if new_hwnd!=hwnd:
                        hwnd=new_hwnd;session.clear();anchor=None;next_search=0
                        if new_hwnd and handshake.value is None:handshake.begin(now)
                    if pids and pids!=previous_pids:
                        handshake=Handshake();handshake.begin(now)
                        log.info('Handshake scan armed: game startup; PID %s', sorted(pids))
                    next_process=now+(4 if pids else 8)
                changed=False
                if file_wake:
                    try:changed=file_wake.changed()
                    except OSError:
                        log.exception('File watcher failed');file_wake.close();file_wake=None;watch_failed=True
                requested=self.rescan.is_set()
                self.rescan.clear()
                if pids and (requested or (changed and handshake.changed(now))):
                    if requested:handshake=Handshake();handshake.begin(now)
                    session.clear();anchor=None;next_search=0
                    log.info('Handshake scan armed: %s', 'manual' if requested else 'WTF file write')
                if not pids or (follow and not discord):
                    session.clear();handshake=Handshake();anchor=None;hwnd=None
                    if screen:screen.close();screen=None
                    msg='Waiting for Discord — idle' if follow and not discord else 'Waiting for WoW — idle'
                elif handshake.scanning(now):
                    if not was_scanning:capture_count=0;log.info('Capture window opened (maximum 120 seconds)')
                    msg='Checking all bar positions — waiting for handshake'
                    if now>=next_search:
                        next_search=now+2
                        try:
                            if screen is None:screen=mss.mss()
                            found,new_anchor,detected,count,available,rejected=discover(win,hwnd,screen.grab,position)
                            capture_count+=count
                            if found:
                                anchor=new_anchor
                                if session.accept(found,now):
                                    handshake.confirm(session.value,now)
                                    log.info('Handshake confirmed: %s at %s (%s); capture stopped',session.value[0],detected,anchor)
                                msg='Confirmed character: '+handshake.value[0]+' — capture idle'
                            elif rejected:msg='Bar found but covered — expose its position'
                            elif not available:msg=win.reason
                        except (OSError,ValueError,ScreenShotError) as e:
                            log.warning('Capture unavailable: %s',type(e).__name__)
                            if screen:screen.close();screen=None
                else:
                    if was_scanning and handshake.value is None:log.info('Handshake timed out after %s captures; no validated identity',capture_count)
                    if screen:screen.close();screen=None
                    msg=('Confirmed character: '+handshake.value[0]+' — capture idle') if handshake.value else 'Identity unconfirmed — Rescan, then /altsync in game'
                value=handshake.value
                if self.stop.is_set():break
                if activity.due(value,now):transmit(value,token,now)
                if watch_failed:msg+=' | File watcher unavailable; use Rescan'
                if last_result:msg+=' | '+last_result
                status(msg)
                was_scanning=handshake.scanning(now)
                self.wake.wait(.25 if pids and handshake.scanning(now) else 1 if pids else 4);self.wake.clear()
        except Exception as e:
            log.exception('Worker stopped');status('Companion stopped: '+type(e).__name__+' — '+str(e))
        finally:
            if file_wake:file_wake.close()
            if screen:screen.close()
            if active_token and active_token!=bad_token and (activity.sent or self.stop.is_set()):transmit(None,active_token,time.monotonic())


def main():
    if os.name!='nt':raise SystemExit('Windows development build; Linux adapters not implemented.')
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    import pystray
    from PIL import Image
    # Windows-only single instance, ordinary user permissions.
    import ctypes
    kernel=ctypes.WinDLL('kernel32',use_last_error=True);kernel.CreateMutexW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p];kernel.CreateMutexW.restype=ctypes.c_void_p
    kernel.CreateEventW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_int,ctypes.c_wchar_p];kernel.CreateEventW.restype=ctypes.c_void_p
    kernel.OpenEventW.argtypes=[ctypes.c_uint32,ctypes.c_int,ctypes.c_wchar_p];kernel.OpenEventW.restype=ctypes.c_void_p
    kernel.SetEvent.argtypes=[ctypes.c_void_p];kernel.SetEvent.restype=ctypes.c_int
    kernel.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_uint32];kernel.WaitForSingleObject.restype=ctypes.c_uint32
    kernel.CloseHandle.argtypes=[ctypes.c_void_p];kernel.CloseHandle.restype=ctypes.c_int
    event_name=r'Local\SushiCode.AltSync.ShowWindow'
    ctypes.set_last_error(0)
    mutex=kernel.CreateMutexW(None,False,r'Local\SushiCode.AltSync.Companion')
    mutex_error=ctypes.get_last_error()
    if not mutex:raise ctypes.WinError(mutex_error)
    if mutex_error==183:
        event=kernel.OpenEventW(0x0002,False,event_name) # EVENT_MODIFY_STATE
        signalled=False
        if event:
            try:signalled=bool(kernel.SetEvent(event))
            finally:kernel.CloseHandle(event)
        kernel.CloseHandle(mutex)
        msg='AltSync is already running. '+('Requested the existing window.' if signalled else 'Exit the existing companion from its tray menu or Task Manager, then try again.')
        if sys.stdout:print(msg,flush=True)
        if not signalled:ctypes.WinDLL('user32').MessageBoxW(None,msg,'AltSync',0x40)
        return
    event=kernel.CreateEventW(None,False,False,event_name)
    if not event:raise ctypes.WinError(ctypes.get_last_error())
    try:ctypes.WinDLL('user32').SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except OSError:pass
    try:
        # Avoid a second import of the entry module in frozen builds.
        sys.modules.setdefault('companion',sys.modules[__name__])
        from dashboard import Dashboard
        root=tk.Tk()
        Dashboard(root,kernel,event).run()
    finally:kernel.CloseHandle(event);kernel.CloseHandle(mutex)

if __name__=='__main__':
    try:main()
    except Exception:
        import traceback
        detail=traceback.format_exc()
        log=base()/'logs'/'companion-startup.log'
        try:
            log.parent.mkdir(parents=True,exist_ok=True)
            with log.open('a',encoding='utf-8') as f:f.write(time.strftime('%Y-%m-%d %H:%M:%S')+'\n'+detail+'\n')
            msg='AltSync could not start. See '+str(log)
        except OSError:msg='AltSync could not start. Run DEBUG_COMPANION.bat to see the error.'
        if sys.stderr:print(detail,file=sys.stderr,flush=True)
        if os.name=='nt':
            import ctypes
            ctypes.WinDLL('user32').MessageBoxW(None,msg,'AltSync startup error',0x10)
        raise SystemExit(1)
