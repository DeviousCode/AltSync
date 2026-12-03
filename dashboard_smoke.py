"""Standalone offline dashboard smoke test; run in its own process."""
import sys, types, threading, tempfile, pathlib, tkinter as tk
if '--native-displays' in sys.argv:
    import ctypes
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
from PIL import ImageGrab
rootdir=pathlib.Path(__file__).resolve().parent
class Worker:
    def __init__(self,*a):self.wake=threading.Event();self.stop=threading.Event();self.rescan=threading.Event();self.thread=types.SimpleNamespace(is_alive=lambda:False)
    def start(self):pass
class Tray:
    def __init__(self,*a,**kw):pass
    def run_detached(self):pass
    def stop(self):pass
store={'credentials.dat':{'origin':'https://example.invalid','token':'fake','display':'Example'}}
config={'theme':'Dark','exe':r'D:\Games\World of Warcraft\_forever_\Wow.exe','position':'TOP'}
posts=[]
server={'id':'1','name':"Goofy's Lounge",'enabled':True,'mode':'full','override':'','generated':'Sushi (Barely Hurt)'}
server2={'id':'2','name':'Midnight','enabled':True,'mode':'first','override':'','generated':None}
servers=[server,server2]
def post(path,data,token=None):
    posts.append((path,dict(data)))
    if path=='/account/server':
        g=next(g for g in servers if g['id']==data['guild']);g.update({k:v for k,v in data.items() if k!='guild'})
    return {'display':'Example','servers':[dict(g) for g in servers]}
sys.modules['companion']=types.SimpleNamespace(Worker=Worker,ROOT=rootdir,BASE='https://example.invalid',post=post,get_settings=lambda:dict(config),save_settings=lambda s:config.update(s))
sys.modules['secure_store']=types.SimpleNamespace(read=lambda n:store.get(n,{}),write=lambda n,v:store.update({n:v}),remove=lambda n:store.pop(n,None))
installs=[]
sys.modules['game_install']=types.SimpleNamespace(scan=lambda:[],install=lambda *a:installs.append(a))
sys.modules['pystray']=types.SimpleNamespace(Icon=Tray,Menu=lambda *a:a,MenuItem=lambda *a,**kw:a)
from dashboard import Dashboard
import dashboard
from window_display import Display
test_display=Display(0,0,3840,2100,1.0)
dashboard.window_display=lambda root:test_display
Dashboard.addon_ready=lambda self:True
Dashboard.task=lambda self,fn,done=None,fail=None:done(fn()) if done else fn()
root=tk.Tk();root.tk.call('tk','scaling',1.333333);root.geometry('+100+100')
original_health_tick=Dashboard.health_tick
Dashboard.health_tick=lambda self:None
d=Dashboard(root,types.SimpleNamespace(WaitForSingleObject=lambda *a:1),None)
d.char.set('Barely Hurt');d.status.set('Character confirmed · Capture idle');d.paint_session()
root.update()
from PIL import ImageTk
head=d.shell.winfo_children()[0];backdrop=ImageTk.getimage(d.header_art).convert('RGB')
assert head.winfo_width()==backdrop.width
for button in d.header_buttons:
    assert ImageTk.getimage(button._header_image).convert('RGB').tobytes()==backdrop.crop((button.winfo_x(),button.winfo_y(),button.winfo_x()+button.winfo_width(),button.winfo_y()+button.winfo_height())).tobytes()
d.header_buttons[2].invoke();assert d.page=='settings';d.goto('overview');root.update()
def shot(name):
    root.attributes('-topmost',True);root.lift()
    root.update();root.update_idletasks();root.update()
    if sys.platform=='win32':
        import ctypes
        ctypes.windll.dwmapi.DwmFlush()
    p=(root.winfo_rootx(),root.winfo_rooty(),root.winfo_rootx()+root.winfo_width(),root.winfo_rooty()+root.winfo_height())
    ImageGrab.grab(bbox=p).save(rootdir/name)
    root.attributes('-topmost',False)
    print(name, root.winfo_width(),root.winfo_height())
def close_root():
    d.closing=True
    for job in root.tk.call('after','info'):
        # Cancel scheduling without deleting callbacks registered by child widgets.
        # Each owning widget deletes its own Tcl command during destruction.
        try:root.tk.call('after','cancel',job)
        except tk.TclError:pass
    root.destroy()
shot('overview.png')
d.goto('nickname');shot('nickname.png');d.edit_alias.set('Draft alias');d.edit_mode.set('First name');d.goto('settings');d.goto('nickname');assert d.edit_alias.get()=='Draft alias' and d.edit_mode.get()=='First name'
d.save_server(d.current_guild(),True,'first','Draft alias',editing=True);assert d.page=='overview' and d.current_guild()['override']=='Draft alias' and d.current_guild()['mode']=='first'
d.goto('nickname');d.edit_alias.set('Unsubmitted');d.goto('overview');d.save_server(d.current_guild(),False,'first','Draft alias');assert posts[-1][1]['override']=='Draft alias' and not d.current_guild()['enabled']
d.selected_guild='2';d.refresh();assert d.selected_guild=='2'
shell=d.shell;details=d.game_details;d.toggle_game();shot('game.png');assert d.game_details.winfo_manager();expanded=root.winfo_height();d.toggle_game();root.update();assert not d.game_details.winfo_manager() and root.winfo_height()<expanded;assert d.shell is shell and d.game_details is details;d.toggle_game();d.rescan();assert d.worker.rescan.is_set();d.position('BOTTOMRIGHT');assert config['position']=='BOTTOMRIGHT'
d.marker_size(2);assert config['marker_size']==2 and installs[-1][-1]==2
assert d.marker_size_choice.get()=='Larger (240 x 2)'
d.position('CENTER');assert installs[-1][-2:]==('CENTER',2)
d.marker_size(3);assert config['marker_size']==3 and installs[-1][-1]==3
d.marker_size(4);assert config['marker_size']==3
# Failed writes must preserve the previously saved size.
def fail_install(*args):raise OSError('Read-only game folder')
original_install=dashboard.install;dashboard.install=fail_install
d.marker_size(1);assert config['marker_size']==3 and 'Read-only' in d.scan_status.get()
dashboard.install=original_install
d.goto('settings');shot('settings.png');d.theme.set('Light');d.save_theme();d.goto('overview');d.toggle_game();shot('light.png')
root.geometry('460x440');root.update();d.goto('overview');shot('minimum.png')
# Outline dragging: actual main window stationary until commit.
assert root.overrideredirect()
root.update(); old_shell=d.shell
header=d.shell.winfo_children()[0];brand=header.winfo_children()[0]
def event(x,y):return types.SimpleNamespace(widget=brand,x_root=x,y_root=y)
origin=(root.winfo_x(),root.winfo_y())
d.drag_start(event(120,120));root.update();assert len(d.edges)==4
assert d.grab_widget is brand
d.drag_motion(event(185,170));root.update();assert (root.winfo_x(),root.winfo_y())==origin
# Even scheduled fitting must not move or resize during the drag.
size=(root.winfo_width(),root.winfo_height());d.schedule_fit();root.update();assert (root.winfo_width(),root.winfo_height())==size
d.drag_release(event(185,170));root.update();assert (root.winfo_x(),root.winfo_y())==(origin[0]+65,origin[1]+50);assert not d.edges and d.grab_widget is None;assert d.shell is old_shell
origin=(root.winfo_x(),root.winfo_y());d.drag_start(event(120,120));d.drag_motion(event(170,150));d.cancel_drag();root.update();assert not d.edges and (root.winfo_x(),root.winfo_y())==origin
# Fallback, restored mode, tray hide / show, and cleanup.
d.toggle_frame();root.update();assert not root.overrideredirect();d.toggle_frame();root.update();assert root.overrideredirect()
d.header_buttons[1].invoke();root.update();assert root.state()=='withdrawn';d.show();root.update();assert root.state()=='normal'
# Simulate a 200% 4K display followed by a 100% 1080p display to its left.
# Verify layout, native point-sized fonts, drafts, and all four window edges.
d.goto('nickname');d.edit_alias.set('Unsaved monitor move')
test_display=Display(0,0,3840,2100,2.0)
d.refresh_display();root.update();large_width=root.winfo_width()
assert d.dpi==2 and abs(float(root.tk.call('tk','scaling'))-8/3)<.02
test_display=Display(-1920,0,0,1040,1.0)
# Fit is queued immediately at drag release, before the debounced DPI event.
root.geometry('+-1800+700');d.schedule_fit();root.update();d.refresh_display();root.update()
assert d.dpi==1 and root.winfo_width()<large_width
assert d.edit_alias.get()=='Unsaved monitor move' and d.page=='nickname'
assert -1920<=root.winfo_x() and root.winfo_x()+root.winfo_width()<=0
assert 0<=root.winfo_y() and root.winfo_y()+root.winfo_height()<=1040
assert abs(float(root.tk.call('tk','scaling'))-4/3)<.02
shell=d.shell;d.refresh_display();root.update();assert d.shell is shell
test_display=Display(0,0,3840,2100,2.0)
root.geometry('+200+100');root.update();d.refresh_display();root.update()
assert d.dpi==2 and d.edit_alias.get()=='Unsaved monitor move'
print('PASS: simulated 4K/1080p DPI transitions, negative monitor coordinates, draft retention')
if '--native-displays' in sys.argv:
    import time
    from ctypes import wintypes
    import window_display as native
    rects=[]
    callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HANDLE,wintypes.HDC,
                                   ctypes.POINTER(wintypes.RECT),wintypes.LPARAM)
    def collect(handle,dc,rect,param):
        r=rect.contents;rects.append((r.left,r.top,r.right,r.bottom));return True
    callback=callback_type(collect)
    ctypes.windll.user32.EnumDisplayMonitors(None,None,callback,0)
    dashboard.window_display=native.window_display
    d.goto('overview')
    d.refresh_display();root.update()
    root.geometry(f'{round(540*d.dpi)}x{round(390*d.dpi)}');root.update()
    for left,top,right,bottom in rects+rects[:1]:
        # This is the isolated, mocked dashboard only; no live companion changes.
        root.minsize(1,1)
        root.geometry(f'+{left+50}+{top+50}')
        for _ in range(20):root.update();time.sleep(.015)
        d.refresh_display();root.update()
        m=native.window_display(root)
        assert (m.left,m.top)==(left,top),(m,rects)
        assert abs(d.dpi-m.scale)<.01
        assert abs(root.winfo_width()-540*m.scale)<=5,(m,root.winfo_width())
        assert root.winfo_y()+root.winfo_height()<=m.bottom
        print('NATIVE:',m,'window:',root.winfo_width(),root.winfo_height())
close_root();print('PASS: dashboard regressions, outline-only movement, commit, cancel, fallback, tray hide/show')

# Fresh first-run guide: no live credentials, installation, network or game access.
store.clear();config.clear()
for g in servers:g.update(enabled=False,mode='full',override='')
Dashboard.addon_ready=lambda self:bool(self.settings.get('exe'))
test_display=Display(0,0,1920,1040,1.0);dashboard.window_display=lambda root:test_display
root=tk.Tk();root.geometry('+100+100')
d=Dashboard(root,types.SimpleNamespace(WaitForSingleObject=lambda *a:1),None);root.update()
assert d.page=='setup' and d.setup_step==0
assert str(d.setup_continue.cget('state'))=='disabled'
d.finish_setup();assert not config.get('setup_complete')
shot('setup-discord.png')
d.linked({'token':'fake','display':'Example','servers':[dict(g) for g in servers]});store['credentials.dat']=dict(d.credentials);root.update()
assert d.setup_step==1 and str(d.setup_continue.cget('state'))=='disabled'
d.setup_next();assert d.setup_step==1
shot('setup-servers.png')
d.save_server(d.servers[0],True,'full','');root.update()
assert d.page=='setup' and d.setup_step==1
d.setup_next();root.update();assert d.setup_step==2 and str(d.setup_continue.cget('state'))=='disabled'
shot('setup-game.png')
d.finish_setup();assert d.page=='setup'
d.settings['exe']=r'D:\Games\World of Warcraft\_forever_\Wow.exe';d.render();root.update()
assert str(d.setup_continue.cget('state'))=='normal'
d.finish_setup();root.update();assert d.page=='overview' and config['setup_complete']
d.goto('nickname');assert d.edit_mode.get()=='Full name'
d.edit_mode.set('Last name');assert d.server_drafts[d.current_guild()['id']]['mode']=='last'
d.save_server(d.current_guild(),True,'last','',editing=True);assert posts[-1][1]['mode']=='last'
d.settings.pop('exe');d.render();root.update()
assert d.game_setup_button.winfo_manager() and d.game_warning.winfo_manager()
assert d.game_setup_button.cget('text')=='Scan'
shot('missing-game.png')
d.game_setup_button.invoke();root.update();assert d.page=='game'
d.open_setup();root.update();assert d.page=='setup' and d.setup_step==0
close_root()
root=tk.Tk();d=Dashboard(root,types.SimpleNamespace(WaitForSingleObject=lambda *a:1),None);root.update()
assert d.page=='overview','completed setup must not repeat on restart'
close_root();print('PASS: fresh setup gating, server opt-in, addon readiness, last-name selection, restart and missing-game action')

# A transient failed health request must not leave an unavailable footer for
# two minutes. Successful probes resume the ordinary low-frequency interval.
jobs=[]
health=types.SimpleNamespace(closing=False,host_probe_busy=False,host_state='Checking',
    root=types.SimpleNamespace(state=lambda:'normal',after=lambda delay,fn:jobs.append(delay)),
    update_footer=lambda:None,health_tick=lambda:None)
health.task=lambda fn,done,fail:fail(OSError('transient connection failure'))
original_health_tick(health);assert health.host_state=='Unavailable' and jobs==[15000]
jobs.clear();health.task=lambda fn,done,fail:done({'ready':True})
original_health_tick(health);assert health.host_state=='Connected' and jobs==[120000]
print('PASS: health failure retries after 15 seconds and recovery restores ordinary polling')
