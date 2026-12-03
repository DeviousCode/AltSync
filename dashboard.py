"""Single-window, themeable Windows dashboard. All Tk operations stay on UI thread."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from dataclasses import dataclass
import threading, queue, time, urllib.error, webbrowser, os, urllib.request, json

from positions import POSITIONS, MARKER_SIZES
from version import __version__
from window_display import window_display
from secure_store import read, write, remove
from companion import Worker, ROOT, BASE, post, get_settings, save_settings
from game_install import scan, install

@dataclass(frozen=True)
class Drag:
    x: int
    y: int
    width: int
    height: int
    mouse_x: int
    mouse_y: int

    def at(self, mouse_x, mouse_y):
        return self.x + mouse_x - self.mouse_x, self.y + mouse_y - self.mouse_y

    def edges(self, x, y, thickness=3):
        w,h=self.width,self.height
        return [(x,y,w,thickness),(x,y+h-thickness,w,thickness),
                (x,y,thickness,h),(x+w-thickness,y,thickness,h)]


def geometry(x,y,w=None,h=None):
    # Explicit positive-side anchors; negative absolute coordinates use '+-N'.
    return (f'{w}x{h}' if w is not None else '')+f'+{x}+{y}'

class Dashboard:
    def __init__(self, root, kernel, event):
        self.root=root;self.kernel=kernel;self.event=event
        self.root.title('AltSync · SushiCode')
        self.dpi=max(0.85,min(3.0,float(root.tk.call('tk','scaling'))/(96/72)))
        self.configure_window()
        self.frameless=os.environ.get('ALTSYNC_STANDARD_FRAME')!='1';self.drag=None;self.edges=[];self.grab_widget=None
        self.root.overrideredirect(self.frameless)
        self.root.bind('<Escape>',self.cancel_drag,add='+');self.root.bind('<F2>',self.toggle_frame,add='+')
        self.root.bind('<Alt-F4>',lambda e:self.close_window(),add='+')
        if (ROOT/'altsync.ico').exists():
            try:root.iconbitmap(str(ROOT/'altsync.ico'))
            except tk.TclError:pass
        self.q=queue.Queue();self.lock=threading.Lock();self.settings=get_settings();self.closing=False;self.busy=False;self.scan_busy=False;self.generation=0
        self.credentials=self.load_creds();self.servers=[];self.scan_results=[];self.page='overview';self.selected_guild=None;self.server_drafts={};self.save_pending=None;self.logo=None;self.game_expanded=False;self.server_page=0;self._render_theme=None;self._view=None;self._account_key=None;self._game_key=None;self.host_state='Checking';self.host_probe_busy=False;self.auto_refresh_busy=False;self.next_account_check=0
        self.setup_step=1 if self.credentials else 0
        if not self.settings.get('setup_complete') and not (self.credentials and self.settings.get('exe') and self.addon_ready()):self.page='setup'
        self.shared={**self.settings,'token':self.credentials.get('token'),'paused':False}
        self.last_system_theme=None
        self.status=tk.StringVar(value='Starting AltSync…');self.account_status=tk.StringVar(value='Connecting to host…' if self.credentials else 'Connect your Discord account')
        self.char=tk.StringVar(value='No character confirmed');self.scan_status=tk.StringVar(value='')
        self.startup=tk.BooleanVar(value=self.startup_enabled());self.theme=tk.StringVar(value=self.settings.get('theme','System'));self.follow=tk.BooleanVar(value=self.settings.get('follow',True));self.tray_close=tk.BooleanVar(value=self.settings.get('tray_close',False));self.paused=tk.BooleanVar(value=False)
        self.worker=Worker(lambda s:self.q.put(('status',s)),self.snapshot)
        self.style=ttk.Style(root);self.style.theme_use('clam');self.render()
        import pystray
        from PIL import Image
        self.tray=pystray.Icon('AltSync',Image.open(ROOT/'altsync.ico'),'AltSync',menu=pystray.Menu(pystray.MenuItem('Open AltSync',lambda *_:self.dispatch(self.show),default=True),pystray.MenuItem('Pause / resume',lambda *_:self.dispatch(self.toggle_pause)),pystray.MenuItem('Exit AltSync',lambda *_:self.dispatch(self.exit))))
        self.tray.run_detached();
        if '--tray' in __import__('sys').argv:root.withdraw()
        root.protocol('WM_DELETE_WINDOW',self.close_window);root.bind('<Unmap>',self.on_minimize)
        self.worker.start();root.after(150,self.drain)
        self._display_job=None
        root.bind('<Configure>',self.display_changed,add='+')
        root.after_idle(self.refresh_display)
        root.after(3000,self.revocation_tick);root.after(1000,self.health_tick)
        if self.credentials:self.refresh()
        else:self.account_status.set('Not connected · authorize once to begin')
    def load_creds(self):
        try:
            c=read('credentials.dat')
            if c and c.get('origin', 'http://127.0.0.1:8765')!=BASE:return {}
            return c
        except Exception:return {}
    def snapshot(self):
        with self.lock:return dict(self.shared)
    def update(self,**kw):
        with self.lock:self.shared.update(kw)
        self.worker.wake.set()
    def dispatch(self,fn):self.q.put(('call',fn))
    def task(self,fn,done=None,fail=None):
        generation=self.generation
        def run():
            try:r=fn()
            except Exception as e:
                self.dispatch(lambda err=e: fail(err) if fail and not self.closing and generation==self.generation else None)
            else:self.dispatch(lambda:done(r) if done and not self.closing and generation==self.generation else None)
        threading.Thread(target=run,daemon=True).start()
    def startup_enabled(self):
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Run') as k: return bool(winreg.QueryValueEx(k,'SushiCodeAltSync')[0])
        except (OSError,ImportError):return False
    def set_startup(self):
        import winreg,sys
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Run') as k:
                if self.startup.get():
                    if not getattr(sys,'frozen',False):raise RuntimeError('Startup is available in the compiled player application.')
                    winreg.SetValueEx(k,'SushiCodeAltSync',0,winreg.REG_SZ,'"'+sys.executable+'" --tray')
                else:
                    try:winreg.DeleteValue(k,'SushiCodeAltSync')
                    except FileNotFoundError:pass
        except Exception as e:self.startup.set(self.startup_enabled());self.status.set(str(e))
    def px(self, n):
        return max(1,round(n*self.dpi))
    def configure_window(self):
        self.display=window_display(self.root)
        self.dpi=self.display.scale
        self.root.tk.call('tk','scaling',self.dpi*(96/72))
        sw,sh=self.display.right-self.display.left,self.display.bottom-self.display.top
        w=min(self.px(540),max(1,sw-self.px(24)));h=min(self.px(390),max(1,sh-self.px(24)))
        self.work_height=sh;self.work_width=sw;self.default_width=w;self.root.geometry(f'{w}x{h}')
        self.root.minsize(min(self.px(460),w),min(self.px(300),h))
    def display_changed(self,event):
        if event.widget is not self.root or self.closing:return
        if self._display_job:self.root.after_cancel(self._display_job)
        self._display_job=self.root.after(120,self.refresh_display)
    def refresh_display(self):
        self._display_job=None
        if self.closing or self.drag or self.root.state()!='normal':return
        display=window_display(self.root)
        if display==self.display:return
        previous=self.dpi;self.display=display
        self.work_width=display.right-display.left;self.work_height=display.bottom-display.top
        self.dpi=display.scale
        self.default_width=min(self.px(540),max(1,self.work_width-self.px(24)))
        if abs(previous-self.dpi)>.001:
            self.root.tk.call('tk','scaling',self.dpi*(96/72))
            w=round(self.root.winfo_width()*self.dpi/previous)
            h=round(self.root.winfo_height()*self.dpi/previous)
            x,y,w,h=display.fit(self.root.winfo_x(),self.root.winfo_y(),w,h)
            self.root.minsize(min(self.px(460),w),min(self.px(300),h))
            self.root.geometry(geometry(x,y,w,h))
            self._render_theme=None
            self.render()
        self.schedule_fit()
    def bind_drag(self,widget):
        widget.bind('<ButtonPress-1>',self.drag_start)
        widget.bind('<B1-Motion>',self.drag_motion)
        widget.bind('<ButtonRelease-1>',self.drag_release)
    def drag_start(self,event):
        if not self.frameless or self.drag or self.closing:return
        r=self.root
        self.drag=Drag(r.winfo_x(),r.winfo_y(),r.winfo_width(),r.winfo_height(),event.x_root,event.y_root)
        try:
            for _ in range(4):
                edge=tk.Toplevel(r);self.edges.append(edge);edge.withdraw();edge.overrideredirect(True)
                edge.configure(bg=self.accent,takefocus=False)
                try:edge.attributes('-topmost',True)
                except tk.TclError:pass
            self.show_outline(self.drag.x,self.drag.y)
            event.widget.grab_set();self.grab_widget=event.widget
        except Exception:
            self.cleanup_drag();raise
    def show_outline(self,x,y):
        for edge,(ex,ey,w,h) in zip(self.edges,self.drag.edges(x,y)):
            edge.geometry(geometry(ex,ey,w,h))
            if edge.state()=='withdrawn':edge.deiconify()
    def drag_motion(self,event):
        if self.drag:
            try:self.show_outline(*self.drag.at(event.x_root,event.y_root))
            except tk.TclError:self.cancel_drag()
    def drag_release(self,event):
        if not self.drag:return
        x,y=self.drag.at(event.x_root,event.y_root)
        self.cleanup_drag();self.root.geometry(geometry(x,y));self.schedule_fit()
    def cleanup_drag(self):
        if self.grab_widget is not None:
            try:self.grab_widget.grab_release()
            except tk.TclError:pass
            self.grab_widget=None
        for edge in self.edges:
            try:edge.destroy()
            except tk.TclError:pass
        self.edges.clear();self.drag=None
    def cancel_drag(self,event=None):
        if self.drag:self.cleanup_drag();self.schedule_fit()
    def toggle_frame(self,event=None):
        self.cancel_drag();self.frameless=not self.frameless
        self.root.overrideredirect(self.frameless);self.build_shell();self.render()
    def minimize(self):
        # Keep the existing minimize-to-tray behavior and active session.
        self.cancel_drag();self.root.withdraw()
    def colors(self):
        dark=self.theme.get()=='Dark'
        if self.theme.get()=='System':
            try:
                import winreg
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as k:dark=not winreg.QueryValueEx(k,'AppsUseLightTheme')[0]
            except (OSError,ImportError):dark=True
        self.dark=dark
        if dark:
            self.bg,self.panel,self.fg,self.muted,self.accent,self.line,self.hover,self.good,self.on_accent=('#101225','#1c203b','#f1f0ff','#b0b4d1','#8170ed','#363c65','#292e50','#72e2a6','#ffffff')
        else:
            self.bg,self.panel,self.fg,self.muted,self.accent,self.line,self.hover,self.good,self.on_accent=('#edf1f6','#ffffff','#172235','#53637a','#3d55bb','#d5dde9','#e6ebf4','#16774d','#ffffff')
        self.root.configure(bg=self.bg)
        self.style.configure('.',font=('Segoe UI',9),background=self.panel,foreground=self.fg,fieldbackground=self.panel)
        self.style.configure('TCombobox',padding=(5,3),arrowsize=self.px(12),fieldbackground=self.bg,background=self.hover,foreground=self.fg,bordercolor=self.line,lightcolor=self.line,darkcolor=self.line,arrowcolor=self.fg)
        self.style.map('TCombobox',fieldbackground=[('readonly',self.bg)],foreground=[('readonly',self.fg)],selectbackground=[('readonly',self.bg)],selectforeground=[('readonly',self.fg)])
        self.style.configure('TCheckbutton',background=self.panel,foreground=self.fg,indicatorcolor=self.bg,indicatormargin=4)
        self.style.map('TCheckbutton',background=[('active',self.panel)],foreground=[('active',self.fg)],indicatorcolor=[('selected',self.accent)])
        self.root.option_add('*TCombobox*Listbox.background',self.panel)
        self.root.option_add('*TCombobox*Listbox.foreground',self.fg)
        self.root.option_add('*TCombobox*Listbox.selectBackground',self.accent)
        self.root.option_add('*TCombobox*Listbox.selectForeground',self.on_accent)
    def label(self,parent,text='',var=None,size=9,bold=False,muted=False,bg=None,color=None,wrap=False):
        l=tk.Label(parent,text=text,textvariable=var,anchor='w',justify='left',font=('Segoe UI',size,'bold' if bold else 'normal'),fg=color or (self.muted if muted else self.fg),bg=bg or parent.cget('bg'),padx=0,pady=0)
        if wrap:
            l.configure(wraplength=self.px(360));l.bind('<Configure>',lambda e:l.configure(wraplength=max(self.px(40),e.width-2)))
        return l
    def button(self,parent,text,command,primary=False,disabled=False,quiet=False,width=None,icon=False):
        bg=self.accent if primary else (parent.cget('bg') if quiet else self.hover)
        fg=self.on_accent if primary else self.fg
        b=tk.Button(parent,text=text,command=command,state='disabled' if disabled else 'normal',font=('Segoe UI Symbol' if icon else 'Segoe UI',11 if icon else 9,'bold' if primary else 'normal'),bg=bg,fg=fg,activebackground=self.line if not primary else self.accent,activeforeground=fg,disabledforeground=self.muted,relief='flat',borderwidth=0,highlightthickness=1,highlightbackground=bg,highlightcolor=self.accent,padx=self.px(8 if not icon else 5),pady=self.px(3),cursor='arrow' if disabled else 'hand2',takefocus=True)
        if width is not None:b.configure(width=width)
        return b
    def card(self,parent):
        canvas=tk.Canvas(parent,bg=parent.cget('bg'),highlightthickness=0,height=1,width=1);canvas.pack(fill='x',pady=(0,self.px(7)))
        inset=self.px(8);corner=self.px(10)
        f=tk.Frame(canvas,bg=self.panel,padx=self.px(5),pady=self.px(3));window=canvas.create_window(inset,inset,window=f,anchor='nw')
        def draw(_=None):
            if not canvas.winfo_exists():return
            w=max(self.px(100),canvas.winfo_width());h=f.winfo_reqheight()+2*inset
            if getattr(canvas,'_paint_size',None)==(w,h):return
            canvas._paint_size=(w,h)
            canvas.itemconfigure(window,width=max(1,w-2*inset))
            if int(canvas.cget('height'))!=h:
                canvas.configure(height=h);self.schedule_fit()
            canvas.delete('back');r=corner
            pts=[r,1,w-r,1,w-1,1,w-1,r,w-1,h-r,w-1,h-1,w-r,h-1,r,h-1,1,h-1,1,h-r,1,r,1,1]
            canvas.create_polygon(pts,smooth=True,splinesteps=20,fill=self.panel,outline=self.line,width=1,tags='back');canvas.tag_lower('back')
        canvas.bind('<Configure>',draw);f.bind('<Configure>',draw);canvas.after_idle(draw)
        return f
    def row(self,parent):
        r=tk.Frame(parent,bg=parent.cget('bg'));r.pack(fill='x');return r
    def goto(self,page):
        self.page=page;self.render()
    def current_guild(self):
        return next((g for g in self.servers if g['id']==self.selected_guild),None)
    def pick_guild(self,event=None):
        i=self.guild_picker.current()
        if 0<=i<len(self.servers):self.selected_guild=self.servers[i]['id'];self.render()
    def theme_menu(self,anchor):
        menu=tk.Menu(self.root,tearoff=False,bg=self.panel,fg=self.fg,activebackground=self.accent,activeforeground=self.on_accent)
        for name in ('System','Light','Dark'):
            menu.add_radiobutton(label=name,variable=self.theme,value=name,command=self.save_theme)
        try:menu.tk_popup(anchor.winfo_rootx(),anchor.winfo_rooty()+anchor.winfo_height())
        finally:menu.grab_release()
    def tooltip(self, widget, text):
        # Native-like tooltips without a permanent popup or background timer.
        def enter(_):
            def show():
                if not widget.winfo_exists():return
                tip=tk.Toplevel(self.root);tip.overrideredirect(True);tip.geometry(f'+{widget.winfo_rootx()}+{widget.winfo_rooty()+widget.winfo_height()+4}')
                tk.Label(tip,text=text,bg=self.hover,fg=self.fg,padx=8,pady=5,font=('Segoe UI',9)).pack();widget._tip=tip
            widget._tip_job=widget.after(550,show)
        def leave(_=None):
            try:
                if getattr(widget,'_tip_job',None):widget.after_cancel(widget._tip_job);widget._tip_job=None
                if getattr(widget,'_tip',None):widget._tip.destroy();widget._tip=None
            except tk.TclError:pass
        widget.bind('<Enter>',enter,add='+');widget.bind('<Leave>',leave,add='+');widget.bind('<Destroy>',leave,add='+')
    def icon_button(self,parent,text,cmd,tip,**kw):
        b=self.button(parent,text,cmd,quiet=True,icon=True,**kw);self.tooltip(b,tip);return b
    def build_shell(self):
        self.cancel_drag()
        if getattr(self,'shell',None):self.shell.destroy()
        self.shell=tk.Frame(self.root,bg=self.bg);self.shell.pack(fill='both',expand=True)
        # One continuous backdrop, including beneath the native header buttons.
        head=tk.Frame(self.shell,bg=self.bg,height=self.px(66));head.pack(fill='x');head.pack_propagate(False)
        brand=tk.Canvas(head,bg=self.bg,highlightthickness=0);brand.place(x=0,y=0,relwidth=1,relheight=1)
        self.header_buttons=[]
        if self.frameless:
            self.header_buttons.append(self.icon_button(head,'×',self.close_window,'Close window',width=2))
            self.header_buttons.append(self.icon_button(head,'—',self.minimize,'Minimize to tray',width=2))
        self.header_buttons.append(self.icon_button(head,'⚙',lambda:self.goto('settings' if self.page!='settings' else 'overview'),'Settings',width=2))
        theme=self.icon_button(head,'☀' if self.dark else '☾',lambda:self.theme_menu(theme),'Appearance',width=2)
        self.header_buttons.append(theme)
        for i,button in enumerate(self.header_buttons):
            button.place(relx=1,rely=.5,x=-self.px(5+32*i),anchor='e',width=self.px(30),height=self.px(32))
            button.bind('<Enter>',lambda e,b=button:b.configure(image=b._header_hover) if hasattr(b,'_header_hover') else None,add='+')
            button.bind('<Leave>',lambda e,b=button:b.configure(image=b._header_image) if hasattr(b,'_header_image') else None,add='+')
        from PIL import Image,ImageTk,ImageOps,ImageDraw
        try:
            self.logo=ImageTk.PhotoImage(Image.open(ROOT/'altsync.ico').convert('RGBA').resize((self.px(40),self.px(40)),Image.Resampling.LANCZOS))
            art=Image.open(ROOT/'assets'/'ui'/'header-horde.png')
            def paint(e):
                w,h=max(1,e.width),max(1,e.height)
                if getattr(brand,'_paint_size',None)==(w,h):return
                brand._paint_size=(w,h);brand.delete('all')
                im=Image.new('RGB',(w,h),self.bg)
                if self.dark:
                    im=ImageOps.fit(art,(w,h),centering=(.5,.32));shade=Image.new('RGBA',(w,h),self.bg);mask=Image.new('L',(w,h));dr=ImageDraw.Draw(mask)
                    for x in range(w):dr.line((x,0,x,h),fill=int(245-120*x/max(1,w-1)))
                    im=Image.composite(shade.convert('RGB'),im,mask)
                self.header_art=ImageTk.PhotoImage(im);brand.create_image(0,0,image=self.header_art,anchor='nw')
                brand.create_image(self.px(12),h//2,image=self.logo,anchor='w')
                brand.create_text(self.px(62),self.px(24),text='AltSync',font=('Segoe UI',18,'bold'),fill=self.fg,anchor='w')
                brand.create_text(self.px(63),self.px(47),text='SushiCode  /  '+__version__,font=('Segoe UI',8),fill=self.muted,anchor='w')
                for i,button in enumerate(self.header_buttons):
                    # Tk buttons cannot be transparent. Give each one the exact
                    # backdrop pixels beneath it so its native hit area blends in.
                    bw,bh=self.px(30),self.px(32)
                    x=w-self.px(5+32*i)-bw;y=round(h/2-bh/2)
                    tile=im.crop((x,y,x+bw,y+bh))
                    button._header_image=ImageTk.PhotoImage(tile)
                    button._header_hover=ImageTk.PhotoImage(Image.blend(tile,Image.new('RGB',tile.size,self.hover),.25))
                    button.configure(image=button._header_image,compound='center',borderwidth=0,highlightthickness=0,padx=0,pady=0,default='disabled')
            brand.bind('<Configure>',paint)
        except Exception:brand.create_text(8,24,text='AltSync · SushiCode',fill=self.fg,anchor='w')
        self.bind_drag(head);self.bind_drag(brand)
        self.footer=tk.Frame(self.shell,bg=self.panel,padx=self.px(10),pady=self.px(5));self.footer.pack(side='bottom',fill='x')
        self.host_label=self.label(self.footer,'',size=8);self.host_label.pack(side='left')
        self.discord_footer=self.button(self.footer,'Discord',lambda:self.connect() if not self.credentials else self.goto('settings'),quiet=True);self.discord_footer.pack(side='right')
        self.body=tk.Frame(self.shell,bg=self.bg,padx=self.px(10));self.body.pack(fill='both',expand=True)
        self._view=None;self._account_key=None;self._game_key=None
    def schedule_fit(self):
        if getattr(self,'_fit_job',None):self.root.after_cancel(self._fit_job)
        self._fit_job=self.root.after_idle(self.fit_content)
    def fit_content(self):
        # Reserve only the actual height required; closing a disclosure shrinks it.
        self._fit_job=None
        if self.closing or self.drag or self.root.state()!='normal' or getattr(self,'_fitting',False):return
        self._fitting=True
        try:self.root.update_idletasks()
        finally:self._fitting=False
        if self.closing or self.drag or self.root.state()!='normal':return
        # A drag commit queues fitting before the debounced Configure handler.
        # Read the new monitor first, so fitting cannot pull us back to the old one.
        if window_display(self.root)!=self.display:
            self.refresh_display();return
        w=self.root.winfo_width();w=self.default_width if w<=1 else w;h=self.shell.winfo_reqheight()+self.px(4)
        h=min(max(self.px(300),h),max(1,self.work_height-self.px(36)))
        limits=(max(1,min(self.px(460),self.work_width-self.px(24))),h)
        if tuple(self.root.minsize())!=limits:self.root.minsize(*limits)
        x,y,w,h=self.display.fit(self.root.winfo_x(),self.root.winfo_y(),max(1,min(self.work_width-self.px(12),max(w,self.px(460)))),h)
        if (x,y,w,h)!=(self.root.winfo_x(),self.root.winfo_y(),self.root.winfo_width(),self.root.winfo_height()):self.root.geometry(geometry(x,y,w,h))
    def render(self):
        self.colors()
        if self._render_theme!=(self.theme.get(),self.dark) or not getattr(self,'shell',None):
            self._render_theme=(self.theme.get(),self.dark);self.build_shell()
        if self.selected_guild not in [g['id'] for g in self.servers]:
            self.selected_guild=next((g['id'] for g in self.servers if g.get('enabled')),self.servers[0]['id'] if self.servers else None)
        if self.page=='nickname' and not self.current_guild():self.page='overview'
        if self.page=='setup' and not self.credentials:self.setup_step=0
        view=(self.page,self.selected_guild if self.page=='nickname' else None, (bool(self.credentials),self.busy) if self.page=='settings' else (self.settings.get('exe'),self.settings.get('position'),self.settings.get('marker_size',1),self.scan_busy,tuple(map(str,self.scan_results))) if self.page=='game' else (self.setup_step,bool(self.credentials),self.busy,repr(self.servers),self.settings.get('exe'),self.addon_ready(),self.scan_busy,tuple(map(str,self.scan_results))) if self.page=='setup' else None)
        if self._view!=view:
            for child in self.body.winfo_children():child.destroy()
            self._view=view;self._account_key=None;self._game_key=None
            if self.page=='overview':self.overview(self.body)
            else:
                if self.page not in ('nickname','setup'):self.button(self.body,'‹ Overview',lambda:self.goto('overview'),quiet=True).pack(anchor='w',pady=(0,self.px(5)))
                {'game':self.game_page,'settings':self.settings_page,'nickname':self.nickname_page,'setup':self.setup_page}[self.page](self.body)
        if self.page=='overview':
            self.pause_button.configure(text='▶ Resume' if self.paused.get() else 'Ⅱ Pause');self.paint_session()
            key=(repr(self.servers),bool(self.credentials),self.busy,self.server_page)
            if key!=self._account_key:self._account_key=key;self.render_servers()
            key=(self.settings.get('exe'),self.settings.get('position'),self.settings.get('marker_size',1),self.scan_busy,tuple(map(str,self.scan_results)),self.addon_ready())
            if key!=self._game_key:self._game_key=key;self.render_game_details()
            self.game_disclosure.configure(text='⌄' if self.game_expanded else '›')
            if self.game_expanded and not self.game_details.winfo_manager():self.game_details.pack(fill='x',pady=(self.px(7),0))
            if not self.game_expanded:self.game_details.pack_forget()
        elif self.page=='nickname':
            for widget in self.body.winfo_children():self.set_editor_state(widget)
        self.update_footer();self.schedule_fit()
    def set_editor_state(self,w):
        if isinstance(w,ttk.Combobox):w.configure(state='disabled' if self.busy else 'readonly')
        elif isinstance(w,tk.Entry):w.configure(state='disabled' if self.busy else 'normal')
        elif isinstance(w,tk.Button):w.configure(state='disabled' if self.busy else 'normal')
        for child in w.winfo_children():self.set_editor_state(child)
    def update_footer(self):
        self.host_label.configure(text='●  Backend '+self.host_state.lower(),fg=self.good if self.host_state=='Connected' else ('#f19b9b' if self.dark else '#9a3030') if self.host_state in ('Unavailable','Not ready') else self.muted)
        self.discord_footer.configure(text='●  Discord linked' if self.credentials else '○  Connect Discord',fg=self.good if self.credentials else self.fg,state='disabled' if self.busy else 'normal')
    def health_tick(self):
        if self.closing:return
        if self.root.state()=='normal' and not self.host_probe_busy:
            self.host_probe_busy=True
            def probe():
                req=urllib.request.Request(BASE+'/health',headers={'User-Agent':'SushiCode-AltSync/0.8'})
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=8) as res:return json.load(res)
            def done(r):
                self.host_probe_busy=False;self.host_state='Connected' if r.get('ready',True) else 'Not ready';self.update_footer()
                if not self.closing:self.root.after(120000 if self.host_state=='Connected' else 15000,self.health_tick)
            def fail(e):
                self.host_probe_busy=False;self.host_state='Unavailable';self.update_footer()
                if not self.closing:self.root.after(15000,self.health_tick)
            self.task(probe,done,fail)
        elif not self.host_probe_busy:self.root.after(120000,self.health_tick)
    def toggle_game(self):
        if not self.game_expanded and self.work_height<self.px(670):self.goto('game');return
        self.game_expanded=not self.game_expanded;self.render()
    def overview(self,body):
        f=self.card(body);r=self.row(f);self.label(r,'SESSION',size=8,bold=True,color=self.accent).pack(side='left')
        self.pause_button=self.button(r,'Ⅱ Pause',self.toggle_pause,primary=True);self.pause_button.pack(side='right')
        r=self.row(f);self.session_dot=tk.Canvas(r,width=self.px(39),height=self.px(44),bg=self.panel,highlightthickness=0);self.session_dot.pack(side='left',padx=(0,self.px(8)))
        text=tk.Frame(r,bg=self.panel);text.pack(side='left',fill='x',expand=True);self.label(text,var=self.char,size=17,bold=True,wrap=True).pack(fill='x');self.label(text,var=self.status,muted=True,wrap=True).pack(fill='x',pady=(self.px(2),0));self.paint_session()
        f=self.card(body);r=self.row(f);self.label(r,'Discord servers',size=12,bold=True).pack(side='left')
        self.discord_action=self.icon_button(r,'⟳',self.refresh,'Refresh servers',width=2);self.discord_action.pack(side='right')
        self.label(f,var=self.account_status,muted=True,wrap=True,size=8).pack(fill='x',pady=(0,self.px(4)))
        self.server_list=tk.Frame(f,bg=self.panel);self.server_list.pack(fill='x')
        f=self.card(body);r=self.row(f);self.label(r,'World of Warcraft',size=11,bold=True).pack(side='left')
        self.game_disclosure=self.icon_button(r,'›',self.toggle_game,'Game configuration',width=2);self.game_disclosure.pack(side='right')
        self.game_summary=self.label(r,'',size=8,muted=True);self.game_summary.pack(side='right',padx=self.px(4))
        self.game_setup_button=self.button(r,'Scan',self.setup_game_action,primary=True)
        self.game_warning=self.label(f,'',size=8,color='#f19b9b' if self.dark else '#9a3030',wrap=True)
        self.game_details=tk.Frame(f,bg=self.panel)
    def open_setup(self):
        self.setup_step=0;self.goto('setup')
    def setup_ready(self):
        return bool(self.credentials and any(g.get('enabled') for g in self.servers) and self.settings.get('exe') and self.addon_ready())
    def setup_next(self):
        if (self.setup_step==0 and self.credentials) or (self.setup_step==1 and any(g.get('enabled') for g in self.servers)):
            self.setup_step+=1;self.render()
    def finish_setup(self):
        if not self.setup_ready():return
        self.settings['setup_complete']=True;save_settings(self.settings);self.goto('overview')
    def setup_game_action(self):
        if self.settings.get('exe') and not self.addon_ready():self.choose_game(self.settings['exe'])
        else:self.goto('game');self.discover()
    def setup_page(self,body):
        f=self.card(body);self.label(f,'Welcome to AltSync',size=16,bold=True).pack(anchor='w')
        self.label(f,'Three steps to sync your character with Discord.',muted=True,wrap=True).pack(fill='x',pady=(self.px(3),self.px(10)))
        r=self.row(f)
        for step,title in enumerate(('Discord','Servers','Game & addon')):
            self.label(r,f'{step+1}  {title}',size=8,bold=step==self.setup_step,color=self.accent if step==self.setup_step else self.muted).pack(side='left',padx=(0,self.px(14)))
        f=self.card(body)
        if self.setup_step==0:
            self.label(f,'1. Connect your Discord account',size=11,bold=True).pack(anchor='w')
            self.label(f,'Authorize in your browser. Your eligible servers will appear automatically.',muted=True,wrap=True).pack(fill='x',pady=self.px(7))
            self.button(f,'Discord connected' if self.credentials else 'Connect with Discord',self.connect,primary=True,disabled=self.busy or bool(self.credentials)).pack(anchor='w')
        elif self.setup_step==1:
            r=self.row(f);self.label(r,'2. Enable nickname sync',size=11,bold=True).pack(side='left')
            self.discord_action=self.icon_button(r,'⟳',self.refresh,'Refresh servers',width=2);self.discord_action.pack(side='right')
            self.label(f,'Turn on the switch for each server you want to sync. New server preferences use Full name.',muted=True,wrap=True).pack(fill='x',pady=self.px(7))
            self.server_list=tk.Frame(f,bg=self.panel);self.server_list.pack(fill='x');self.render_servers()
            if not any(g.get('enabled') for g in self.servers):self.label(f,'Enable at least one server to continue.',size=8,color='#f19b9b' if self.dark else '#9a3030',wrap=True).pack(fill='x')
        else:
            self.label(f,'3. Find your game and install the addon',size=11,bold=True).pack(anchor='w')
            ready=bool(self.settings.get('exe') and self.addon_ready())
            self.label(f,'Addon installed — ready to play.' if ready else 'AltSync needs your game location and its addon before it can identify a character.',color=self.good if ready else ('#f19b9b' if self.dark else '#9a3030'),wrap=True).pack(fill='x',pady=self.px(7))
            r=self.row(f);self.button(r,'Scanning…' if self.scan_busy else 'Scan for WoW',self.discover,primary=not ready,disabled=self.scan_busy).pack(side='left')
            self.button(r,'Browse…',self.browse).pack(side='left',padx=self.px(4))
            if self.settings.get('exe'):self.button(r,'Repair addon' if ready else 'Install addon',lambda:self.choose_game(self.settings['exe'])).pack(side='right')
            self.label(f,self.settings.get('exe') or 'No game selected',muted=True,size=8,wrap=True).pack(fill='x',pady=self.px(5))
            if self.scan_results:
                self.game_choice=ttk.Combobox(f,values=[str(x) for x in self.scan_results],state='readonly');self.game_choice.current(0);self.game_choice.pack(fill='x',pady=self.px(4))
                self.button(f,'Use selected game & install addon',lambda:self.choose_game(self.game_choice.get()),primary=True).pack(anchor='w')
            self.label(f,var=self.scan_status,muted=True,size=8,wrap=True).pack(fill='x')
            self.label(f,'In WoW, enable AltSync and log in or reload. Join Discord voice to start syncing.',muted=True,wrap=True).pack(fill='x',pady=(self.px(7),0))
        self.label(body,var=self.account_status,muted=True,size=8,bg=self.bg,wrap=True).pack(fill='x')
        r=self.row(body)
        if self.setup_step:self.button(r,'‹ Back',lambda:(setattr(self,'setup_step',self.setup_step-1),self.render()),quiet=True,disabled=self.busy).pack(side='left')
        self.setup_continue=self.button(r,'Finish setup' if self.setup_step==2 else 'Next ›',self.finish_setup if self.setup_step==2 else self.setup_next,primary=True,
            disabled=self.busy or not (bool(self.credentials) if self.setup_step==0 else any(g.get('enabled') for g in self.servers) if self.setup_step==1 else self.setup_ready()))
        self.setup_continue.pack(side='right')
    def paint_session(self):
        c=getattr(self,'session_dot',None)
        if not c or not c.winfo_exists():return
        c.delete('all');active=self.char.get()!='No character confirmed' and not self.paused.get();color=self.good if active else self.muted
        p=self.px;c.create_oval(p(2),p(4),p(36),p(38),outline=color,width=p(2));c.create_oval(p(14),p(10),p(24),p(20),fill=color,outline='');c.create_arc(p(9),p(20),p(29),p(40),start=0,extent=180,fill=color,outline='')
        if active:c.create_oval(p(24),p(28),p(39),p(43),fill=self.good,outline=self.panel,width=2);c.create_line(p(28),p(35),p(31),p(38),p(35),p(32),fill=self.bg,width=p(2))
    def toggle_widget(self,parent,enabled,command,disabled=False):
        c=tk.Canvas(parent,width=self.px(36),height=self.px(20),bg=parent.cget('bg'),highlightthickness=1,highlightbackground=parent.cget('bg'),highlightcolor=self.accent,takefocus=not disabled,cursor='arrow' if disabled else 'hand2')
        w,h=self.px(36),self.px(20);r=h//2;fill=self.accent if enabled else self.line
        c.create_oval(1,1,h-1,h-1,fill=fill,outline='');c.create_rectangle(r,1,w-r,h-1,fill=fill,outline='');c.create_oval(w-h+1,1,w-1,h-1,fill=fill,outline='');x=w-r if enabled else r
        c.create_oval(x-r+4,4,x+r-4,h-4,fill='#ffffff' if not disabled else self.muted,outline='')
        if not disabled:
            c.bind('<Button-1>',lambda e:command());c.bind('<space>',lambda e:command());c.bind('<Return>',lambda e:command())
        self.tooltip(c,('Disable' if enabled else 'Enable')+' synchronization');return c
    def edit_guild(self,g):
        self.selected_guild=g['id'];self.goto('nickname')
    def change_server_page(self,delta):
        self.server_page+=delta;self.render()
    def render_servers(self):
        for child in self.server_list.winfo_children():child.destroy()
        self.discord_action.configure(state='disabled' if self.busy or not self.credentials else 'normal')
        if not self.credentials:
            self.button(self.server_list,'Connect with Discord',self.connect,primary=True,disabled=self.busy).pack(anchor='w');return
        if not self.servers:
            self.label(self.server_list,'Loading servers…' if self.busy else 'No eligible servers',muted=True).pack(anchor='w');return
        ordered=list(self.servers);pages=max(1,(len(ordered)+2)//3);self.server_page=min(max(0,self.server_page),pages-1)
        for g in ordered[self.server_page*3:self.server_page*3+3]:
            r=tk.Frame(self.server_list,bg=self.hover,padx=self.px(7),pady=self.px(4),highlightthickness=1,highlightbackground=self.line);r.pack(fill='x',pady=(0,self.px(3)))
            # Right controls are packed first so long names never cover them.
            enabled=bool(g.get('enabled'));self.icon_button(r,'✎',lambda g=g:self.edit_guild(g),'Edit nickname format',disabled=self.busy or not enabled,width=2).pack(side='right')
            self.toggle_widget(r,enabled,lambda g=g,en=enabled:self.save_server(g,not en,g.get('mode','full'),g.get('override') or ''),self.busy or bool(g.get('problem') and not enabled)).pack(side='right',padx=self.px(5))
            self.label(r,'Enabled' if enabled else 'Disabled',size=8,color=self.good if enabled else self.muted).pack(side='right')
            avatar=tk.Canvas(r,width=self.px(28),height=self.px(28),bg=self.hover,highlightthickness=0);avatar.pack(side='left',padx=(0,self.px(7)));avatar.create_oval(1,1,self.px(27),self.px(27),fill=self.panel,outline=self.line);avatar.create_text(self.px(14),self.px(14),text=(g['name'][:1] or '?').upper(),font=('Segoe UI',11,'bold'),fill=self.fg)
            text=tk.Frame(r,bg=self.hover);text.pack(side='left',fill='x',expand=True)
            self.label(text,g['name'],size=10,bold=True,wrap=True).pack(fill='x')
            nick=g.get('generated') or g.get('baseline') or 'Automatic nickname';self.label(text,g.get('problem') or ('Last known: '+nick),size=8,muted=True,wrap=True).pack(fill='x')
        if pages>1:
            r=self.row(self.server_list);self.button(r,'‹',lambda:self.change_server_page(-1),quiet=True,disabled=self.server_page==0).pack(side='left');self.label(r,f'{self.server_page+1} / {pages} · {len(ordered)} servers',muted=True,size=8).pack(side='left');self.button(r,'›',lambda:self.change_server_page(1),quiet=True,disabled=self.server_page==pages-1).pack(side='right')
    def render_game_details(self):
        ready=self.addon_ready();self.game_summary.configure(text='● Addon present' if ready else '○ Setup needed',fg=self.good if ready else ('#f19b9b' if self.dark else '#9a3030'))
        if ready:self.game_setup_button.pack_forget();self.game_warning.pack_forget()
        else:
            self.game_setup_button.configure(text='Install addon' if self.settings.get('exe') else 'Scan',state='disabled' if self.scan_busy else 'normal')
            self.game_setup_button.pack(side='right',padx=self.px(4))
            self.game_warning.configure(text='AltSync addon missing — install it to identify your character.' if self.settings.get('exe') else 'Game not selected — scan for WoW and install the AltSync addon.')
            self.game_warning.pack(fill='x',pady=(self.px(5),0))
        for child in self.game_details.winfo_children():child.destroy()
        f=self.game_details;self.label(f,self.settings.get('exe') or 'No game selected',muted=True,size=8,wrap=True).pack(fill='x')
        if self.settings.get('exe'):
            try:
                installed=Path(self.settings['exe']).parent/'Interface'/'AddOns'/'AltSync'/'AltSync.toc';bundled=ROOT/'addon'/'AltSync'/'AltSync.toc'
                version=lambda p:next((x.split(':',1)[1].strip() for x in p.read_text(encoding='utf-8-sig').splitlines() if x.startswith('## Version:')), 'Unknown')
                iv,bv=version(installed),version(bundled);self.label(f,'Addon v'+iv+(' · bundled version matches' if iv==bv else ' · repair recommended'),muted=True,size=8,wrap=True).pack(fill='x')
            except (OSError,UnicodeError):pass
        r=self.row(f);self.button(r,'Scan',self.discover,disabled=self.scan_busy).pack(side='left');self.button(r,'Browse',self.browse).pack(side='left',padx=self.px(4));self.button(r,'Repair addon',lambda:self.choose_game(self.settings['exe']) if self.settings.get('exe') else self.browse()).pack(side='right')
        if self.scan_results:
            self.game_choice=ttk.Combobox(f,values=[str(x) for x in self.scan_results],state='readonly',width=12);self.game_choice.current(0);self.game_choice.pack(fill='x',pady=self.px(4));self.button(f,'Use selected',lambda:self.choose_game(self.game_choice.get())).pack(anchor='e')
        r=self.row(f);r.pack_configure(pady=(self.px(8),0));left=tk.Frame(r,bg=self.panel);left.pack(side='left',fill='x',expand=True)
        self.label(left,'Handshake position',bold=True).pack(anchor='w');self.label(left,next((n for n,p in POSITIONS.items() if p==self.settings.get('position','TOPLEFT')),'Top left'),muted=True,size=8).pack(anchor='w');self.button(left,'Rescan character',self.rescan,quiet=True).pack(anchor='w')
        monitor=tk.Frame(r,bg=self.bg,padx=2,pady=2);monitor.pack(side='right')
        for i,(name,pos) in enumerate(POSITIONS.items()):
            active=pos==self.settings.get('position','TOPLEFT');b=self.button(monitor,'━',lambda p=pos:self.position(p),primary=active,quiet=not active,icon=True,width=2);b.configure(pady=0);b.grid(row=i//3,column=i%3,padx=1,pady=1);self.tooltip(b,name)
        self.marker_size_control(f)
        self.label(f,var=self.scan_status,muted=True,wrap=True,size=8).pack(fill='x')
    def marker_size_control(self,parent):
        row=self.row(parent)
        self.label(row,'Barcode size',bold=True).pack(side='left')
        selected=next((name for name,value in MARKER_SIZES.items() if value==self.settings.get('marker_size',1)),next(iter(MARKER_SIZES)))
        choice=ttk.Combobox(row,values=list(MARKER_SIZES),state='readonly',width=22)
        choice.set(selected);choice.pack(side='right')
        choice.bind('<<ComboboxSelected>>',lambda event:self.marker_size(MARKER_SIZES[choice.get()]))
        self.label(parent,'Try Larger if detection fails. Changing size requires /reload in WoW.',muted=True,wrap=True,size=8).pack(fill='x')
        self.marker_size_choice=choice
    def marker_size(self,size):
        try:
            if type(size) is not int or size not in MARKER_SIZES.values():raise ValueError('Invalid marker size')
            if self.settings.get('exe'):install(self.settings['exe'],ROOT/'addon'/'AltSync',self.settings.get('position','TOPLEFT'),size)
            self.settings['marker_size']=size;save_settings(self.settings);self.update(marker_size=size)
            self.scan_status.set('Barcode size saved. Type /reload in WoW, then Rescan character and /altsync.')
            self._game_key=None;self.render()
        except Exception as e:self.scan_status.set(str(e))
    def addon_ready(self):
        exe=self.settings.get('exe');addon=Path(exe).parent/'Interface'/'AddOns'/'AltSync' if exe else None
        return bool(addon and Path(exe).is_file() and all((addon/n).is_file() for n in ('AltSync.toc','AltSync.lua')))
    def nickname_page(self,body):
        g=self.current_guild();f=self.card(body);r=self.row(f);self.button(r,'‹ Back',lambda:self.goto('overview'),quiet=True).pack(side='left');self.label(r,'Nickname settings',bold=True,size=11).pack(side='right')
        self.label(f,g['name'],muted=True,wrap=True).pack(fill='x',pady=(self.px(5),self.px(8)))
        draft=self.server_drafts.setdefault(g['id'],{'mode':g.get('mode','full'),'override':g.get('override') or ''})
        modes={'Full name':'full','First name':'first','Last name':'last','Automatic':'adaptive'};labels={v:k for k,v in modes.items()}
        self.edit_mode=tk.StringVar(value=labels.get(draft['mode'],'Full name'));self.edit_alias=tk.StringVar(value=draft['override'])
        self.label(f,'Character name format',bold=True).pack(anchor='w');cb=ttk.Combobox(f,textvariable=self.edit_mode,values=list(modes),state='disabled' if self.busy else 'readonly');cb.pack(fill='x',pady=(self.px(4),self.px(10)))
        self.label(f,'Discord nickname override',bold=True).pack(anchor='w');entry=tk.Entry(f,textvariable=self.edit_alias,bg=self.bg,fg=self.fg,insertbackground=self.fg,relief='flat',highlightthickness=1,highlightbackground=self.line,highlightcolor=self.accent,font=('Segoe UI',10),state='disabled' if self.busy else 'normal');entry.pack(fill='x',ipady=self.px(5),pady=(self.px(4),self.px(3)))
        self.label(f,'Leave blank to use your existing nickname.',muted=True,wrap=True).pack(fill='x')
        mode_var,alias_var=self.edit_mode,self.edit_alias
        def track(*_):draft.update(mode=modes.get(mode_var.get(),'full'),override=alias_var.get())
        mode_var.trace_add('write',track);alias_var.trace_add('write',track)
        r=self.row(f);r.pack_configure(pady=(self.px(10),0));self.button(r,'Cancel',lambda:(self.server_drafts.pop(g['id'],None),self.goto('overview')),quiet=True,disabled=self.busy).pack(side='left');self.button(r,'Save changes',lambda:self.save_server(g,bool(g.get('enabled')),draft['mode'],draft['override'],editing=True),primary=True,disabled=self.busy or not g.get('enabled')).pack(side='right')
        self.label(body,var=self.account_status,muted=True,bg=self.bg,wrap=True).pack(fill='x')
    def rescan(self):
        self.worker.rescan.set();self.worker.wake.set();self.status.set('Rescan armed. Type /altsync in WoW.');self.scan_status.set('Rescan armed. Type /altsync in WoW.')
    def game_page(self,body):
        f=tk.Frame(body,bg=self.panel,padx=self.px(12),pady=self.px(10),highlightthickness=1,highlightbackground=self.line);f.pack(side='bottom',fill='x');r=self.row(f);self.label(r,'Forever installation',size=11,bold=True).pack(side='left');self.label(r,'Ready' if self.addon_ready() else 'Setup needed',color=self.good if self.addon_ready() else self.muted).pack(side='right')
        self.label(f,self.settings.get('exe') or 'No game selected',muted=True,size=8,wrap=True).pack(fill='x',pady=(self.px(5),self.px(7)))
        r=self.row(f);self.button(r,'Scan',self.discover,disabled=self.scan_busy).pack(side='left',padx=(0,self.px(4)));self.button(r,'Browse',self.browse).pack(side='left',padx=(0,self.px(4)));self.button(r,'Repair addon',lambda:self.choose_game(self.settings['exe']) if self.settings.get('exe') else self.browse()).pack(side='right')
        if self.scan_results:
            self.game_choice=ttk.Combobox(f,values=[str(x) for x in self.scan_results],state='readonly',width=12);self.game_choice.current(0);self.game_choice.pack(fill='x',pady=(self.px(5),0));self.button(f,'Use selected game',lambda:self.choose_game(self.game_choice.get())).pack(anchor='e',pady=(self.px(4),0))
        f=self.card(body);r=self.row(f);self.label(r,'Handshake position',size=11,bold=True).pack(side='left');self.button(r,'Rescan',self.rescan).pack(side='right')
        r=self.row(f);left=tk.Frame(r,bg=self.panel);left.pack(side='left',fill='both',expand=True,padx=(0,self.px(4)))
        self.label(left,next((n for n,p in POSITIONS.items() if p==self.settings.get('position','TOPLEFT')),'Top left'),bold=True).pack(anchor='w',pady=(self.px(5),self.px(3)))
        self.label(left,'No recurring visual heartbeat',muted=True,wrap=True).pack(fill='x')
        monitor=tk.Frame(r,bg=self.bg,padx=self.px(3),pady=self.px(3),highlightthickness=1,highlightbackground=self.line);monitor.pack(side='right')
        for i,(name,pos) in enumerate(POSITIONS.items()):
            active=pos==self.settings.get('position','TOPLEFT');b=self.button(monitor,'━',lambda p=pos:self.position(p),primary=active,quiet=not active,icon=True,width=2);b.configure(pady=self.px(2));b.grid(row=i//3,column=i%3,padx=1,pady=1,sticky='nsew')
        self.marker_size_control(f)
        self.label(f,var=self.scan_status,muted=True,wrap=True).pack(fill='x',pady=(self.px(4),0))
    def settings_page(self,body):
        self.button(body,'Open setup guide',self.open_setup,quiet=True).pack(anchor='w',pady=(0,self.px(5)))
        f=self.card(body);r=self.row(f);self.label(r,'Appearance',size=11,bold=True).pack(side='left');cb=ttk.Combobox(r,textvariable=self.theme,values=['System','Light','Dark'],state='readonly',width=8);cb.pack(side='right');cb.bind('<<ComboboxSelected>>',lambda e:self.save_theme())
        f=self.card(body);self.label(f,'Background behavior',size=11,bold=True).pack(anchor='w',pady=(0,self.px(5)))
        for name,var,cmd in [('Start with Windows',self.startup,self.set_startup),('Sleep when Discord closes',self.follow,self.options),('Close window to tray',self.tray_close,self.options)]:
            ttk.Checkbutton(f,text=name,variable=var,command=cmd).pack(anchor='w',pady=self.px(3))
        self.label(f,'Exiting restores your nickname. Minimizing keeps syncing.',muted=True,wrap=True).pack(fill='x',pady=(self.px(5),0))
        f=self.card(body);r=self.row(f);self.label(r,'Discord account',size=11,bold=True).pack(side='left');self.button(r,'Disconnect' if self.credentials else 'Connect',self.disconnect if self.credentials else self.connect,disabled=self.busy).pack(side='right');self.label(f,var=self.account_status,muted=True,wrap=True).pack(fill='x')
        self.button(body,'Exit AltSync',self.exit,quiet=True).pack(side='bottom',anchor='e')
    def cycle_theme(self):
        self.theme.set('Light' if self.dark else 'Dark');self.save_theme()
    def save_theme(self):self.settings['theme']=self.theme.get();save_settings(self.settings);self.render()
    def options(self):self.settings.update(follow=self.follow.get(),tray_close=self.tray_close.get());save_settings(self.settings);self.update(follow=self.follow.get())
    def toggle_pause(self):self.paused.set(not self.paused.get());self.update(paused=self.paused.get());self.render()
    def revocation_tick(self):
        if self.closing:return
        if not self.busy and not self.credentials:
            try:pending=read('pending-revocations.dat').get('tokens',[])
            except Exception:pending=[]
            if pending:
                self.busy=True
                self.task(self.flush_revocations,self.revocation_done,self.failed)
        self.root.after(60000,self.revocation_tick)
    def revocation_done(self,_):
        self.busy=False
        self.render()
    def flush_revocations(self):
        try:pending=read('pending-revocations.dat').get('tokens',[])
        except Exception:return
        remain=[]
        for item in pending:
            if item['origin']!=BASE:remain.append(item);continue
            try:post('/oauth/revoke',{},item['token'])
            except urllib.error.HTTPError as e:
                if e.code!=401:remain.append(item)
            except Exception:remain.append(item)
        if remain:write('pending-revocations.dat',{'tokens':remain})
        else:remove('pending-revocations.dat')
    def connect(self):
        if self.busy or self.credentials:return
        self.busy=True;self.account_status.set('Opening Discord authorization…');self.render()
        def work():
            self.flush_revocations();p=post('/oauth/start',{});webbrowser.open(p['url']);deadline=time.monotonic()+285
            while time.monotonic()<deadline and not self.worker.stop.is_set():
                result=post('/oauth/poll',{'state':p['state'],'claim':p['claim']})
                if result['status']=='ready':
                    r=post('/oauth/select',{'state':p['state'],'claim':p['claim']});c={'token':r['token'],'display':r['display'],'origin':BASE};write('credentials.dat',c);return r
                if result['status']=='failed':raise RuntimeError('Discord authorization declined or failed.')
                self.worker.stop.wait(2)
            raise RuntimeError('Authorization expired or canceled.')
        self.task(work,self.linked,self.failed)
    def linked(self,r):
        self.credentials={'token':r['token'],'display':r['display'],'origin':BASE};self.update(token=r['token'])
        if self.page=='setup' and self.setup_step==0:self.setup_step=1
        self.loaded(r)
    def loaded(self,r):self.host_state='Connected';self.busy=False;self.servers=r['servers'];self.update(server_revision=self.snapshot().get('server_revision',0)+1);count=sum(g.get('enabled',False) for g in self.servers);self.account_status.set('Connected as '+r['display']+' · '+str(count)+' '+('server' if count==1 else 'servers')+' enabled');self.render()
    def failed(self,e):
        self.busy=False
        if isinstance(e,urllib.error.HTTPError) and e.code==401:
            remove('credentials.dat');self.credentials={};self.servers=[];self.server_drafts.clear();self.update(token=None);self.account_status.set('Authorization expired. Connect again.')
        elif isinstance(e,urllib.error.HTTPError):self.account_status.set(f'Connection request failed (HTTP {e.code}). Retry or check host status.')
        else:self.host_state='Unavailable';self.account_status.set('Host unavailable or request failed. Retry when online.')
        self.render()
    def refresh(self):
        if self.busy or not self.credentials:return
        self.busy=True;self.render();token=self.credentials['token'];self.task(lambda:(self.flush_revocations(),post('/account',{},token))[1],self.loaded,self.failed)
    def refresh_nicknames(self):
        if self.closing or self.busy or self.auto_refresh_busy or not self.credentials or self.root.state()!='normal':return
        token=self.credentials['token'];self.auto_refresh_busy=True
        def done(r):
            self.auto_refresh_busy=False
            if self.credentials.get('token')!=token or self.busy:return
            # Only refresh nickname observations, never overwrite locally saved preferences.
            incoming={g['id']:g for g in r['servers']}
            for g in self.servers:
                other=incoming.get(g['id'])
                if other:
                    for k in ('baseline','generated','problem'):
                        if k in other:g[k]=other[k]
            self.render()
        def fail(e):self.auto_refresh_busy=False
        self.task(lambda:post('/account',{},token),done,fail)
    def disconnect(self):
        if self.busy or not self.credentials:return
        token=self.credentials['token'];self.busy=True
        try:
            p=read('pending-revocations.dat');items=p.get('tokens',[]);items.append({'token':token,'origin':BASE});write('pending-revocations.dat',{'tokens':items});remove('credentials.dat')
        except Exception:self.busy=False;self.account_status.set('Could not clear local credentials. Retry.');self.render();return
        self.credentials={};self.servers=[];self.server_drafts.clear();self.update(token=None);self.account_status.set('Signed out locally · revocation pending');self.render()
        def done(_):
            self.busy=False;self.account_status.set('Not connected · '+('remote revocation pending' if read('pending-revocations.dat').get('tokens') else 'disconnected'));self.render()
        self.task(self.flush_revocations,done,self.failed)
    def save_server(self,g,enabled,mode,override,editing=False):
        # A toggle must never implicitly submit a draft nickname edit.
        # Only one account request may be in flight, and the server response
        # is authoritative. Retain a draft on failure, discard after success.
        if self.closing or self.busy or not self.credentials:return
        self.busy=True;self.save_pending=g['id'] if editing else None
        data={'guild':g['id'],'enabled':enabled,'mode':mode,'override':override};token=self.credentials['token'];self.render()
        def done(r):
            if self.save_pending is not None:
                self.server_drafts.pop(self.save_pending,None);self.page='overview'
            self.save_pending=None;self.loaded(r)
        def fail(e):
            self.save_pending=None;self.failed(e)
        self.task(lambda:post('/account/server',data,token),done,fail)
    def discover(self):
        if self.scan_busy:return
        self.scan_busy=True;self.scan_status.set('Scanning common locations…');self.render()
        def done(r):self.scan_busy=False;self.scan_results=r;self.scan_status.set(f'{len(r)} possible installations found. Choose the correct client.' if r else 'No games found. Browse to the executable.');self.render()
        def fail(e):self.scan_busy=False;self.scan_status.set('Scan failed. Browse manually.');self.render()
        self.task(scan,done,fail)
    def browse(self):
        p=filedialog.askopenfilename(title='Select Forever executable',filetypes=[('Game executable','*.exe')]);
        if p:self.choose_game(p)
    def choose_game(self,exe):
        if not messagebox.askyesno('Confirm Forever client','Install only AltSync into this game?\n'+str(exe)):return
        try:install(exe,ROOT/'addon'/'AltSync',self.settings.get('position','TOPLEFT'),self.settings.get('marker_size',1));self.settings['exe']=str(Path(exe).resolve());save_settings(self.settings);self.update(exe=self.settings['exe']);self.scan_status.set('Addon installed. Restart or reload WoW.');self._game_key=None;self.render()
        except Exception as e:self.scan_status.set(str(e))
    def position(self,pos):
        try:
            if self.settings.get('exe'):install(self.settings['exe'],ROOT/'addon'/'AltSync',pos,self.settings.get('marker_size',1))
            self.settings['position']=pos;save_settings(self.settings);self.update(position=pos);self.scan_status.set('Position saved. Reload WoW.');self._game_key=None;self.render()
        except Exception as e:self.scan_status.set(str(e))
    def show(self):self.root.deiconify();self.root.lift();self.root.focus_force()
    def on_minimize(self,e):
        if e.widget==self.root:
            self.cancel_drag()
            if self.root.state()=='iconic':self.root.withdraw()
    def close_window(self):
        self.cancel_drag();self.root.withdraw() if self.tray_close.get() else self.exit()
    def exit(self):
        if self.closing:return
        self.cleanup_drag();self.closing=True;self.generation+=1;self.status.set('Restoring Discord nickname and closing…');self.worker.stop.set();self.worker.wake.set();self.root.after(100,self.wait_exit)
    def wait_exit(self):
        if self.worker.thread.is_alive():self.root.after(100,self.wait_exit)
        else:self.tray.stop();self.root.destroy()
    def drain(self):
        if self.kernel.WaitForSingleObject(self.event,0)==0 and not self.closing:self.show()
        while True:
            try:k,v=self.q.get_nowait()
            except queue.Empty:break
            if self.closing:continue
            if k=='call':v()
            else:
                parts=v.split(' | ');main=parts[0]
                relevant=[x for x in parts[1:] if any(t in x.lower() for t in ('fail','unavailable','retry','expired','newer','restriction','error','denied','restore pending','watcher','permission','pending','limit','cannot','does not allow','must be above','not found','not eligible','not ready','missing','manual nickname'))]
                previous=self.char.get()
                if main.startswith('Confirmed character: '):
                    self.char.set(main.split(' — capture idle')[0].replace('Confirmed character: ',''));msg='Character confirmed · Capture idle'
                else:self.char.set('No character confirmed');msg=main
                self.status.set(' | '.join([msg]+relevant));self.paint_session();self.schedule_fit()
                if previous!=self.char.get():self.root.after(1500,self.refresh_nicknames)
        if not self.closing:self.root.after(150,self.drain)
    def run(self):self.root.mainloop()
