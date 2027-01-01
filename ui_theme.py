import json
from pathlib import Path
import tkinter as tk
from tkinter import ttk

from platform_utils import data_dir

SETTINGS=data_dir()/'界面设置.json'
MODE='light'
BASE={'#ffffff':'surface','#f2f3f5':'bg','#f5f7f7':'inset','#07c160':'accent',
      '#06ad56':'hover','#07b85a':'accent','#f9faf9':'inset','#e1e6e2':'border',
      '#e5e7e6':'shadow','#e7e9e7':'shadow','#e8e9e6':'shadow','#e5eaed':'disabled',
      '#e9f2ec':'inset','#dce8df':'disabled','#eef3ef':'inset',
      '#202823':'text','#202d25':'text','#27302d':'text','#303b35':'text',
      '#31423a':'text','#44627c':'text','#238553':'accent',
      '#69786f':'muted','#697d72':'muted','#77857c':'muted','#7d8c83':'muted',
      '#78867d':'muted','#7a8992':'muted','#7d8b81':'muted','#486754':'muted',
      '#4b6558':'muted','#b0b9bf':'hint','#9ba7ae':'hint','#9ba59f':'hint','#97a29a':'hint',
      '#3b82f6':'blue','#edf3ff':'bluewash','#b9d3ff':'illustration','#eff2f3':'inset','#f8fbff':'surface'}
PALETTES={
 'light':{'bg':'#F4F7FC','surface':'#FFFFFF','inset':'#E9EDF5','accent':'#085FE1','hover':'#005AC4',
          'border':'#DDE5F1','shadow':'#EAF0F8','disabled':'#E7EAF0','text':'#14243E','muted':'#566781','hint':'#616D81',
          'blue':'#065DC5','bluewash':'#E4EFFF','illustration':'#4382DB'},
 'dark':{'bg':'#101523','surface':'#1C2436','inset':'#2A344A','accent':'#096AD1','hover':'#1260B9',
         'border':'#36415A','shadow':'#101114','disabled':'#33353B','text':'#F5F6FA','muted':'#BDC2CE','hint':'#A4A9B6',
         'blue':'#78B9FF','bluewash':'#233D60','illustration':'#79B7FF'}}


def color(original):
    original=str(original)
    return PALETTES[MODE].get(BASE.get(original,''),original)


class ThemeManager:
    def __init__(self,root):
        self.root=root;self.original={};self.canvas_original={};self.scheduled=False
        root._theme_manager=self
        try:self.mode=json.loads(SETTINGS.read_text(encoding='utf-8')).get('theme','light')
        except (OSError,ValueError):self.mode='light'
        if self.mode not in PALETTES:self.mode='light'
        root.bind_all('<Map>',self.schedule,add='+')
        self.set(self.mode,save=False)

    def schedule(self,event=None):
        if not self.scheduled:
            self.scheduled=True;self.root.after_idle(self.apply)

    def set(self,mode,save=True):
        global MODE
        MODE=self.mode=mode if mode in PALETTES else 'light'
        self.apply()
        if save:
            try:
                SETTINGS.parent.mkdir(parents=True,exist_ok=True)
                SETTINGS.write_text(json.dumps({'theme':self.mode}),encoding='utf-8')
            except OSError:pass

    def apply(self):
        self.scheduled=False
        p=PALETTES[self.mode]
        style=ttk.Style(self.root)
        if style.theme_use()!='clam':style.theme_use('clam')
        for name in ('.','TFrame','TLabel'):
            style.configure(name,background=p['bg'],foreground=p['text'])
        style.configure('TButton',background=p['surface'],foreground=p['text'])
        style.map('TButton',background=[('active',p['inset']),('disabled',p['disabled'])])
        for name in ('TEntry','TCombobox','Horizontal.TProgressbar'):
            style.configure(name,bordercolor=p['border'],lightcolor=p['border'],darkcolor=p['border'],borderwidth=1)
            style.map(name,bordercolor=[('focus',p['accent']),('!focus',p['border'])],lightcolor=[('!focus',p['border'])],darkcolor=[('!focus',p['border'])])
        style.configure('TEntry',fieldbackground=p['surface'],foreground=p['text'],insertcolor=p['text'])
        style.configure('TCombobox',fieldbackground=p['surface'],background=p['surface'],foreground=p['text'],arrowcolor=p['muted'])
        style.map('TCombobox',fieldbackground=[('readonly',p['surface']),('disabled',p['disabled'])],foreground=[('readonly',p['text']),('disabled',p['hint'])])
        style.configure('Treeview',background=p['surface'],fieldbackground=p['surface'],foreground=p['text'],rowheight=32,borderwidth=0)
        style.configure('Treeview.Heading',background=p['inset'],foreground=p['muted'],padding=(10,8),font=('PingFang SC',10,'bold'),relief='flat')
        style.configure('Treeview',rowheight=40,bordercolor=p['border'],lightcolor=p['border'],darkcolor=p['border'],relief='flat',padding=0)
        style.map('Treeview.Heading',background=[('active',p['bluewash'])])
        for kind in ('Horizontal.TScrollbar','Vertical.TScrollbar'):
            style.configure(kind,background=p['border'],troughcolor=p['bg'],bordercolor=p['bg'],lightcolor=p['border'],darkcolor=p['border'],arrowcolor=p['muted'],gripcount=0,arrowsize=12)
            style.map(kind,background=[('active',p['hint'])])
        style.configure('TCombobox',padding=(8,7),arrowsize=15)
        style.configure('TSeparator',background=p['border'])
        style.map('Treeview',background=[('selected',p['accent'])],foreground=[('selected','#ffffff')])
        style.configure('Horizontal.TProgressbar',background=p['accent'],troughcolor=p['inset'])
        self.root.option_add('*TCombobox*Listbox.background',p['surface'])
        self.root.option_add('*TCombobox*Listbox.foreground',p['text'])
        def walk(widget):
            if getattr(widget,'_theme_custom',False):
                widget.apply_theme()
            else:
                for key in ('background','foreground','insertbackground','activebackground','activeforeground','selectbackground','selectforeground'):
                    try:
                        identity=(str(widget),key)
                        if identity not in self.original:self.original[identity]=str(widget.cget(key))
                        original=self.original[identity]
                        value=color(original)
                        if original not in BASE and original:
                            if key in ('background','activebackground'):
                                value=p['bg'] if isinstance(widget,(tk.Tk,tk.Toplevel)) else p['surface']
                            elif key in ('foreground','insertbackground','activeforeground'):value=p['text']
                        if key=='selectbackground':value=p['accent']
                        elif key=='selectforeground':value='#ffffff'
                        widget.configure(**{key:value})
                    except tk.TclError:pass
                if isinstance(widget,tk.Canvas):
                    for item in widget.find_all():
                        for key in ('fill','outline'):
                            try:
                                identity=(str(widget),item,key)
                                if identity not in self.canvas_original:self.canvas_original[identity]=widget.itemcget(item,key)
                                widget.itemconfigure(item,**{key:color(self.canvas_original[identity])})
                            except tk.TclError:pass
            for child in widget.winfo_children():walk(child)
        walk(self.root)
