"""Resizable, single-buffer editor for batch links."""
import tkinter as tk
from tkinter import ttk, font
from glass_ui import GlassSurface, GlassButton
from text_menu import attach_text_menu
from ui_theme import color
from platform_utils import IS_MAC, shortcut


class LinkEditor(GlassSurface):
    minimum = 96

    def __init__(self, frame, dialog):
        super().__init__(frame, height=self.minimum)
        self.dialog = dialog
        self.manual = self.pending = None
        self.expanded = False
        self.limit = self.minimum
        self.pack(fill='x', pady=(0, 4))
        body = tk.Frame(self, bg='#ffffff')
        self.embed(body)
        foot = tk.Frame(body, bg='#ffffff', height=31)
        foot.pack(side='bottom', fill='x')
        foot.pack_propagate(False)
        self.stats = tk.Label(foot, text='粘贴链接或分享文案', bg='#ffffff', fg='#697d72',
                              font=('PingFang SC',10))
        self.stats.pack(side='left',padx=7)
        self.expand = GlassButton(foot,'展开编辑',self.toggle,width=103,height=31,icon='link',
                                  kind='tinted',canvas_bg='#ffffff',font=('PingFang SC',10))
        self.expand.pack(side='right')
        self.reset = GlassButton(foot,'自动高度',self.auto,width=90,height=31,kind='plain',
                                 canvas_bg='#ffffff',font=('PingFang SC',10))
        self.reset.pack(side='right',padx=3)
        self.grip = tk.Label(foot,text='↕  拖动调高',cursor='sb_v_double_arrow',bg='#ffffff',
                             fg='#697d72',width=11,font=('Helvetica Neue',10))
        self.grip.place(relx=.5,rely=.5,anchor='center')
        self.grip.bind('<ButtonPress-1>',self.begin_drag)
        self.grip.bind('<B1-Motion>',self.drag)
        self.grip.bind('<Double-Button-1>',self.auto)
        self.grip.bind('<Enter>',lambda e:self.grip.configure(text='↕  拖动调高',fg=color('#3b82f6')))
        self.grip.bind('<Leave>',lambda e:self.grip.configure(text='↕  拖动调高',fg=color('#697d72')))
        tk.Frame(body,bg='#e1e6e2',height=1).pack(side='bottom',fill='x',padx=6)
        box = self.text = tk.Text(body, height=1,width=1,wrap='word',bg='#ffffff',fg='#27302d',
                                  font=('PingFang SC',11),relief='flat',bd=0,highlightthickness=0,
                                  padx=8,pady=4,spacing3=1)
        self.line = font.Font(font=box.cget('font')).metrics('linespace')+1
        self.scroll = ttk.Scrollbar(body,command=box.yview)
        self.scroll.pack(side='right',fill='y')
        box.configure(yscrollcommand=self.scroll.set)
        box.pack(fill='both',expand=True)
        self.hint = tk.Label(box,text='在这里粘贴多个分享链接，支持整段文案',bg='#ffffff',
                             fg='#b0b9bf',font=('PingFang SC',11),bd=0)
        self.hint.bind('<Button-1>',lambda e:box.focus_set())
        attach_text_menu(box,self.hint)
        for event in ('<<Modified>>','<FocusIn>','<FocusOut>'):
            box.bind(event,self.changed,add='+')
        box.bind('<Configure>',self.schedule)
        frame.bind('<Configure>',self.schedule,add='+')
        mod=('Command','Control') if IS_MAC else ('Control',)
        for key,handler in (('Return',self.submit),('e',self.toggle),('k',lambda e:command_panel(dialog.app)),('Up',lambda e:self.resize(-self.line)),('Down',lambda e:self.resize(self.line))):
            for name in mod:box.bind(f'<{name}-{key}>',handler)
        box.bind('<Escape>',self.escape)
        self.changed()
        tooltip(self.grip,'上下拖动调节高度，双击恢复自动高度')
        tooltip(self.expand,f'{shortcut("E")} 展开或收起，Esc 返回队列')

    def changed(self,event=None):
        if self.text.edit_modified():
            self.text.edit_modified(False)
        if self.text.compare('end-1c','==','1.0'):
            self.manual=None
            if self.focus_get() is not self.text:self.hint.place(x=0,y=1)
            else:self.hint.place_forget()
        else:self.hint.place_forget()
        self.schedule()

    def schedule(self,event=None):
        if self.pending is None:self.pending=self.after_idle(self.fit)

    def fit(self):
        self.pending=None
        t=self.text
        if t.winfo_width()<5:return
        # Bound measurement to the visible prefix; keep room for header and at least one queue row.
        n=int(t.index('end-1c').split('.')[0]) if t.compare('end-1c','>','1.0') else 0
        self.stats.configure(text=f'{n} 行原文   ·   {shortcut("Enter")} 加入任务' if n else f'{shortcut("Enter")} 加入任务')
        if self.expanded:return
        available=self.master.winfo_height()
        if hasattr(self.dialog,'tree'):
            table=self.dialog.tree.master
            for child in self.master.pack_slaves():
                if child in (self,table):continue
                value=child.pack_info()['pady']
                pad=value if isinstance(value,tuple) else str(value).split()
                available-=child.winfo_reqheight()+int(pad[0])+int(pad[-1])
            available-=102
        self.limit=max(self.minimum,available)
        lines=10 if n>9 else 1+int(t.tk.call(t._w,'count','-displaylines','1.0','end-1c'))
        auto=min(9,lines)*self.line+61
        target=min(self.limit,max(self.minimum,self.manual if self.manual is not None else auto))
        if int(self.cget('height'))!=target:
            self.configure(height=target)
        self.reset.configure(text='恢复自动' if self.manual is not None else '自动高度')

    def begin_drag(self,event):
        self.origin=(event.y_root,self.winfo_height())

    def drag(self,event):
        if hasattr(self,'origin'):
            y,h=self.origin
            self.manual=max(self.minimum,min(self.limit,h+event.y_root-y))
            self.fit()

    def resize(self,offset):
        if not self.expanded:
            self.manual=max(self.minimum,min(self.limit,self.winfo_height()+offset))
            self.fit()
        return 'break'

    def auto(self,event=None):
        self.manual=None
        self.fit()
        self.text.focus_set()
        return 'break'

    def submit(self,event=None):
        if not self.dialog.running:self.dialog.add()
        return 'break'

    def escape(self,event=None):
        if self.expanded:return self.toggle()

    def toggle(self,event=None):
        if self.dialog.running and not self.expanded:return 'break'
        if self.expanded:
            self.place_forget()
            self.pack(fill='x',pady=(0,4),before=self.dialog.bar)
            self.expand.configure(text='展开编辑',icon='link')
            self.grip.place(relx=.5,rely=.5,anchor='center')
            self.reset.pack(side='right',padx=3)
        else:
            self.pack_forget()
            self.place(x=0,y=0,relwidth=1,relheight=1)
            self.tk.call('raise',self._w)
            self.expand.configure(text='收起编辑',icon='back')
            self.grip.place_forget()
            self.reset.pack_forget()
        self.expanded=not self.expanded
        self.text.focus_set()
        self.schedule()
        return 'break'



def tooltip(widget,message):
    pending=None
    bubble=None
    def hide(event=None):
        nonlocal pending,bubble
        if pending:widget.after_cancel(pending)
        if bubble:bubble.destroy()
        pending=bubble=None
    def show():
        nonlocal bubble,pending
        pending=None
        if not widget.winfo_ismapped():return
        top=widget.winfo_toplevel()
        bubble=tk.Label(top,text=message,padx=10,pady=6,bd=0,font=('PingFang SC',10))
        bubble._theme_custom=True
        bubble.apply_theme=lambda:bubble.configure(bg=color('#202823'),fg=color('#ffffff'))
        bubble.apply_theme()
        x=widget.winfo_rootx()-top.winfo_rootx()
        y=widget.winfo_rooty()-top.winfo_rooty()
        w,h=bubble.winfo_reqwidth(),bubble.winfo_reqheight()
        x=max(5,min(top.winfo_width()-w-5,x+(widget.winfo_width()-w)//2))
        y=y-h-6 if y>h+8 else y+widget.winfo_height()+6
        bubble.place(x=x,y=y)
        bubble.lift()
    def enter(event):
        nonlocal pending
        hide()
        pending=widget.after(550,show)
    widget.bind('<Enter>',enter,add='+')
    for seq in ('<Leave>','<ButtonPress-1>','<Unmap>','<Destroy>'):
        widget.bind(seq,hide,add='+')


def command_panel(app):
    root=app.root
    if getattr(app,'command_window',None) and app.command_window.winfo_exists():
        app.command_window.lift()
        return 'break'
    def editor():
        app.open_batch()
        return app.batch_dialog.editor
    def expand():
        view=editor()
        if not view.expanded:view.toggle()
        view.text.focus_set()
    def reset():
        view=editor()
        if view.expanded:view.toggle()
        view.auto()
    actions=[
        ('批量下载 · 展开编辑链接',expand),
        ('批量下载 · 恢复自动高度',reset),
        ('批量下载 · 导入 TXT',lambda:editor().dialog.import_btn.invoke()),
        ('批量下载 · 查看任务队列',lambda:editor().dialog.tree.focus_set() if not editor().expanded else app.batch_dialog.editor.toggle()),
        ('单条下载 · 输入视频链接',lambda:(app.show_page('home'),app.input.focus_set())),
        ('打开保存目录',app.open_folder),('更改保存目录',app.choose_folder),
        ('设置 · 文件夹布局与解析方式',lambda:app.show_page('settings')),
        ('运行日志',app.show_log),
        ('切换深浅主题',lambda:app.theme_manager.set('light' if app.theme_manager.mode=='dark' else 'dark')),
        ('关于 · 版本与更新',lambda:app.show_page('about'))]
    win=app.command_window=tk.Toplevel(root)
    if IS_MAC:
        try:win.tk.call('wm','iconphoto',win._w,app.mark)
        except tk.TclError:pass
    else:
        try:win.iconbitmap(str(app.asset_dir/'app.ico'))
        except tk.TclError:pass
    win.title(f'搜索操作  ·  {shortcut("K")}')
    win.transient(root)
    win.geometry(f'460x334+{max(0,root.winfo_rootx()+(root.winfo_width()-460)//2)}+{max(0,root.winfo_rooty()+80)}')
    win.resizable(False,False)
    query=tk.StringVar()
    entry=ttk.Entry(win,textvariable=query,font=('PingFang SC',13))
    entry.pack(fill='x',padx=14,pady=12)
    choices=tk.Listbox(win,bd=0,highlightthickness=0,activestyle='none',exportselection=False,
                       font=('PingFang SC',12),bg='#ffffff',fg='#202823')
    choices.pack(fill='both',expand=True,padx=14)
    ttk.Label(win,text='输入关键词筛选     ↑ ↓ 选择     Enter 执行     Esc 关闭',foreground='#697d72').pack(pady=10)
    shown=[]
    def select(index):
        choices.selection_clear(0,'end')
        if shown:
            index=index%len(shown)
            choices.selection_set(index)
            choices.see(index)
        return 'break'
    def filter_items(*args):
        shown[:]=[item for item in actions if query.get().strip().lower() in item[0].lower()]
        choices.delete(0,'end')
        for label,_ in shown:choices.insert('end','   '+label)
        if not shown:choices.insert('end','   没有匹配的操作')
        select(0)
    def run(event):
        if shown and choices.curselection():
            action=shown[choices.curselection()[0]][1]
            win.destroy()
            root.after_idle(action)
        return 'break'
    for key,d in (('<Up>',-1),('<Down>',1)):
        entry.bind(key,lambda e,d=d:select((choices.curselection() or [0])[0]+d))
    choices.bind('<ButtonRelease-1>',run)
    win.bind('<Escape>',lambda e:win.destroy())
    win.bind('<Return>',run)
    query.trace_add('write',filter_items)
    filter_items()
    win.grab_set()
    entry.focus_set()
    return 'break'
