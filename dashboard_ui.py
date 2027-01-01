"""Compact desktop shell. Parsing and download workers remain in app.py."""
import tkinter as tk
from tkinter import ttk
from glass_ui import GlassButton,GlassSurface,GlassMetric
from text_menu import attach_text_menu
from ui_theme import ThemeManager
from dashboard_widgets import NavItem, GroupTitle, Membership, Panel, Landscape, Appearance, download_header
from recent_ui import Recent
from glass_ui import rounded
from ui_theme import color
from support_page import build_support
from control_art import bitmap, symbol
from platform_utils import IS_MAC, IS_WIN, SHORTCUT, shortcut

FONT='PingFang SC'
LATIN='Helvetica Neue'


def bind_shortcut(widget,key,handler):
    """Bind <Control-x> and, on macOS, also <Command-x>."""
    bindings=[f'<Control-{key}>']
    if IS_MAC:bindings.append(f'<Command-{key}>')
    for sequence in bindings:widget.bind(sequence,handler)


def build(a,version):
    if IS_MAC:
        height=min(800,max(650,a.root.winfo_screenheight()-140))
        a.root.geometry(f"1060x{height}");a.root.minsize(900,620)
    else:
        a.root.geometry(f"1120x{min(800,max(660,a.root.winfo_screenheight()-100))}");a.root.minsize(960,660)
    ttk.Style().configure('.',font=(FONT,11))
    shell=ttk.Frame(a.root);shell.pack(fill='both',expand=True)
    sidebar=tk.Frame(shell,bg='#ffffff',width=220,padx=12,pady=16)
    sidebar.pack(side='left',fill='y');sidebar.pack_propagate(False)
    a.pages={};a.nav_buttons={}
    main=ttk.Frame(shell,padding=(26,0,26,8));main.pack(side='left',fill='both',expand=True)
    def toggle_sidebar(event=None):
        if sidebar.winfo_manager():sidebar.pack_forget()
        else:sidebar.pack(side='left',fill='y',before=main)
        return 'break'
    bind_shortcut(a.root,'b',toggle_sidebar)
    brand=tk.Frame(sidebar,bg='#ffffff');brand.pack(fill='x',pady=(6,20),padx=9)
    a.mark=tk.PhotoImage(file=str(a.asset_dir/'mark.png')).subsample(2)
    tk.Label(brand,image=a.mark,bg='#ffffff',bd=0).pack(side='left',padx=(0,9))
    tk.Label(brand,text='方源视频助手',bg='#ffffff',fg='#202823',font=(FONT,15,'bold')).pack(anchor='w')
    tk.Label(brand,text='v'+version+'   ·   山湖版 Ⅱ',bg='#ffffff',fg='#697d72',font=(FONT,10)).pack(anchor='w')
    footer=ttk.Frame(main);footer.pack(side='bottom',fill='x',pady=(10,0))
    a.progress=ttk.Progressbar(footer,maximum=100)
    line=ttk.Frame(footer);line.pack(fill='x')
    def progress_state(*args):
        if a.busy and not a.progress.winfo_manager():a.progress.pack(fill='x',pady=(0,6),before=line)
        elif not a.busy:a.progress.pack_forget()
    a.status.trace_add('write',lambda *args:a.root.after_idle(progress_state))
    fold=ttk.Label(line,text='≡',foreground='#697d72',font=(FONT,17),cursor='hand2')
    fold.pack(side='left',padx=(4,12))
    fold.bind('<Button-1>',toggle_sidebar)
    fold.configure(takefocus=True)
    fold.bind('<Return>',toggle_sidebar)
    from batch_editor import command_panel,tooltip
    bind_shortcut(a.root,'k',lambda e:command_panel(a))
    quick=GlassButton(line,f'搜索操作   {SHORTCUT}K',lambda:command_panel(a),icon='search',width=152,height=32,kind='plain',font=(FONT,10))
    quick.pack(side='right')
    tooltip(fold,'点击折叠侧栏，右键打开视图菜单')
    view=tk.Menu(a.root,tearoff=False)
    view.add_command(label='单条下载',accelerator=shortcut('1'),command=lambda:show('home'))
    view.add_command(label='批量下载',accelerator=shortcut('2'),command=lambda:show('batch'))
    view.add_command(label='定位链接输入框',accelerator=shortcut('L'),command=lambda:focus_link())
    view.add_command(label='刷新最近保存',accelerator='F5',command=lambda:a.recent.refresh())
    view.add_separator()
    view.add_command(label='显示或隐藏侧栏',accelerator=shortcut('B'),command=toggle_sidebar)
    def fold_menu(event):
        view.tk_popup(event.x_root,event.y_root)
        return 'break'
    for sequence in ('<Button-2>','<Button-3>'):
        fold.bind(sequence,fold_menu)
    fold.bind('<space>',lambda e:view.tk_popup(fold.winfo_rootx(),fold.winfo_rooty()))
    if not IS_MAC:a.root.bind('<Alt-v>',lambda e:view.tk_popup(fold.winfo_rootx(),fold.winfo_rooty()))
    a.status_label=ttk.Label(line,textvariable=a.status,foreground='#697d72',wraplength=655,font=(FONT,10))
    a.status_label.configure(anchor='w',width=1,wraplength=650)
    line.bind('<Configure>',lambda e:a.status_label.configure(wraplength=max(300,e.width-200)))
    a.status_label.pack(side='left',fill='x',expand=True)
    def focus_link(e=None):
        a.show_page('home')
        a.input.focus_set()
        a.input.tag_add('sel','1.0','end-1c')
        return 'break'
    bind_shortcut(a.root,'l',focus_link)
    bind_shortcut(a.root,'Key-1',lambda e:show('home'))
    bind_shortcut(a.root,'Key-2',lambda e:show('batch'))
    stage=ttk.Frame(main);stage.pack(fill='both',expand=True);stage.rowconfigure(0,weight=1);stage.columnconfigure(0,weight=1)
    for name in ('home','settings','about','support'):
        page=ttk.Frame(stage);page.grid(row=0,column=0,sticky='nsew');a.pages[name]=page
    def show(name):
        if name=='batch':a.open_batch();return
        if name=='home' and getattr(a,'current_page',None)!='home':a.recent.refresh()
        a.pages[name].tkraise();a.current_page=name
        for key,button in a.nav_buttons.items():button.select(key==name)
    a.show_page=show
    for name,label in [('home','单条下载'),('batch','批量下载'),('settings','设置'),('log','运行日志'),('about','关于'),('support','支持作者')]:
        if name in ('home','settings'):
            GroupTitle(sidebar,'工作区' if name=='home' else '更多').pack(fill='x',pady=(0 if name=='home' else 12,3))
        command=a.show_log if name=='log' else lambda name=name:show(name)
        button=NavItem(sidebar,label,command,icon=name)
        button.pack(fill='x')
        a.nav_buttons[name]=button
    a.support_btn=a.nav_buttons['support']
    lower=tk.Frame(sidebar,bg='#ffffff');lower.pack(side='bottom',fill='x')
    a.gpt_logo=tk.PhotoImage(file=str(a.asset_dir/'gpt.png')).subsample(8,8)
    a.membership_btn=Membership(lower,a)
    a.membership_btn.pack(fill='x')
    a.theme_box=Appearance(lower,a);a.theme_box.pack(fill='x',pady=(12,0))
    home=a.pages['home']
    a.landscape=Landscape(home,a)
    a.landscape.pack(fill='x')
    input_surface=tk.Canvas(home,height=137,width=1,highlightthickness=0,bd=0)
    input_surface.pack(fill='x')
    a.input_surface=input_surface
    def compose(event=None):
        w,h=input_surface.winfo_width(),input_surface.winfo_height()
        input_surface.configure(bg=color('#f2f3f5'))
        input_surface.delete('all')
        if w<20:return
        rounded(input_surface,1,-24,w-1,h-2,22,fill=color('#e5e7e6'),outline='')
        rounded(input_surface,1,-25,w-1,h-5,22,fill=color('#ffffff'),outline=color('#3b82f6' if a.root.focus_get() is a.input else '#e1e6e2'))
        input_surface.create_line(20,69,w-20,69,fill=color('#e1e6e2'))
        bitmap(input_surface,'link-icon',symbol('link',color('#697d72'),16),27,27)
    input_surface._theme_custom=True
    input_surface.apply_theme=compose
    input_surface.bind('<Configure>',compose)
    a.input=tk.Text(input_surface,height=2,font=(FONT,12),wrap='word',bg='#ffffff',fg='#27302d',insertbackground='#238553',relief='flat',highlightthickness=0,padx=12,pady=10)
    a.input.place(x=40,y=3,relwidth=1,width=-100,height=63)
    a.clear_btn=GlassButton(input_surface,'清空',lambda:a.input.delete('1.0','end'),width=58,height=36,font=(FONT,10),canvas_bg='#ffffff',fill='#f5f7f7')
    def clear_state(*args):
        if not a.busy and a.input.get('1.0','end-1c'):
            a.clear_btn.place(relx=1,x=-71,y=17)
        else:a.clear_btn.place_forget()
    a.clear_state=clear_state
    a.input.bind('<FocusIn>',compose,add='+')
    a.input.bind('<FocusOut>',compose,add='+')
    a.input_hint=tk.Label(a.input,text='在这里粘贴视频链接或分享文案',bg='#ffffff',fg='#b0b9bf',font=(FONT,12),bd=0);a.input_hint.place(x=1,y=7)
    a.input_hint.bind('<Button-1>',lambda e:a.input.focus_set());attach_text_menu(a.input,a.input_hint)
    a.input.bind('<FocusIn>',lambda e:a.input_hint.place_forget(),add='+');a.input.bind('<FocusOut>',lambda e:a.refresh_input_hint(),add='+');a.input.bind('<<Modified>>',a.input_changed)
    actions=tk.Frame(input_surface,bg='#ffffff')
    a.input_actions=actions
    actions.place(x=14,y=79,relwidth=1,width=-28,height=46)
    a.show_link_input=a.input.focus_set
    a.paste_btn=GlassButton(actions,'粘贴链接',lambda:paste(a),width=128,height=46,icon='paste',canvas_bg='#ffffff',fill='#edf3ff')
    a.paste_btn.pack(side='left')
    a.parse_btn=GlassButton(actions,'开始解析',a.parse,accent=True,width=148,height=46,icon='play',canvas_bg='#ffffff')
    a.parse_btn.pack(side='right')
    bind_shortcut(a.input,'k',lambda e:command_panel(a))
    bind_shortcut(a.input,'Return',lambda event: (a.parse_btn.invoke(), 'break')[1])
    a.stop_btn=GlassButton(actions,'取消任务',a.cancel.set,state='disabled',icon='stop',kind='danger',width=118,canvas_bg='#ffffff')
    a.shortcut=tk.Label(actions,text=shortcut('Enter'),bg='#ffffff',fg='#7d8c83',font=(LATIN,11))
    a.shortcut.pack(side='right',padx=12)
    a.detail_host=ttk.Frame(home);a.detail_host.pack(fill='both',expand=True,pady=(15,0))
    a.empty=ttk.Frame(a.detail_host);a.empty.pack(fill='both',expand=True)
    download_header(a.empty,a)
    a.recent=Recent(a.empty,a)
    a.recent.pack(fill='both',expand=True)
    a.root.bind('<F5>',lambda e:a.recent.refresh())
    a.recent.bind('<Map>',lambda e:a.recent.refresh())
    def responsive(event):
        wanted=max(123,min(210,int((event.height-560)*.4)+130))
        if a.result.winfo_manager():wanted=max(104,min(166,event.height-488))
        if int(a.landscape.cget('height'))!=wanted:a.landscape.configure(height=wanted)
    home.bind('<Configure>',responsive)
    a.result=ttk.Frame(a.detail_host)
    a.title=tk.StringVar(value='等待视频信号…')
    title=ttk.Label(a.result,textvariable=a.title,font=(FONT,15,'bold'),foreground='#202823',width=1);title.pack(fill='x',pady=(0,2))
    a.author=tk.StringVar()
    ttk.Label(a.result,textvariable=a.author,foreground='#697d72',font=(FONT,10)).pack(anchor='w')
    cards=ttk.Frame(a.result);cards.pack(fill='x',pady=(5,1))
    for i,label in enumerate(['播放量','点赞','评论','分享']):
        card=GlassMetric(cards,label,a.metric_vars[i]);card.grid(row=0,column=i,sticky='nsew',padx=(0,6 if i<3 else 0));cards.columnconfigure(i,weight=1,uniform='card')
    ttk.Label(a.result,textvariable=a.play_source,wraplength=680,foreground='#7d8c83',font=(FONT,10)).pack(anchor='w',pady=5)
    row=ttk.Frame(a.result);row.pack(fill='x',pady=4)
    ttk.Label(row,text='画质',foreground='#697d72').pack(side='left',padx=(2,10))
    a.quality_box=ttk.Combobox(row,textvariable=a.quality,values=['自动 · 最高可用'],state='readonly',width=25);a.quality_box.pack(side='left')
    a.download_btn=GlassButton(row,'下载视频',lambda:a.download('video'),state='disabled',accent=True,width=150,icon='video');a.download_btn.pack(side='right')
    GlassButton(row,'打开目录',a.open_folder,width=124,icon='folder').pack(side='right',padx=8)
    companion_row=ttk.Frame(a.result);companion_row.pack(fill='x',pady=(0,8))
    a.companion_buttons=[]
    for label,mode in [('下载音频',  'audio')]:
        button=GlassButton(companion_row,label,lambda m=mode:a.download(m),state='disabled',height=48,icon=mode)
        button.pack(side='left',fill='x',expand=True);a.companion_buttons.append(button)
    def reveal(*args):
        if a.title.get()=='等待视频信号…':
            a.result.pack_forget();a.empty.pack(fill='both',expand=True)
            a.landscape.configure(height=max(123,min(210,int((home.winfo_height()-560)*.4)+130)))
        else:
            a.empty.pack_forget();a.result.pack(fill='both',expand=True)
            a.landscape.configure(height=max(104,min(166,home.winfo_height()-488)))
    a.title.trace_add('write',reveal)
    build_preferences(a,version)
    a.log=tk.Text(a.root,state='disabled')
    build_support(a,a.pages['support'])
    if IS_WIN:
        from window_frame import setup
        setup(a,main,brand)
    a.theme_manager=ThemeManager(a.root)
    a.stage=stage;show('home')
    def paste_on_page(e):
        if isinstance(e.widget,(tk.Text,tk.Entry,ttk.Entry,ttk.Combobox)):return
        if a.current_page=='home':paste(a)
        elif a.current_page=='batch':
            box=a.batch_dialog.input
            box.focus_set()
            box.event_generate('<<Paste>>')
    for sequence in ('<Control-v>',) if not IS_MAC else ('<Command-v>',):
        a.root.bind(sequence,paste_on_page,add='+')
    a.root.after(100,a.drain);a.root.after(1800,a.check_updates_silently)


def paste(a):
    if a.busy:return
    try:text=a.root.clipboard_get()
    except tk.TclError:a.status.set('剪贴板没有文本，请复制视频分享链接。');return
    if not text.strip():a.status.set('剪贴板没有文本，请复制视频分享链接。');return
    a.show_page('home');a.show_link_input();a.input.delete('1.0','end');a.input.insert('1.0',text);a.input.focus_set();a.refresh_input_hint();a.refresh_api_state()
    a.status.set(f'已粘贴，按 {shortcut("Enter")} 开始解析。')



def build_preferences(a,version):
    def line(panel,title):
        row=tk.Frame(panel,bg='#ffffff')
        row.pack(fill='x',pady=2)
        tk.Label(row,text=title,bg='#ffffff',fg='#202823',font=(FONT,12),
                 width=18,anchor='w').pack(side='left')
        return row

    def label(parent,text,heading=False):
        widget=tk.Label(parent,text=text,bg='#ffffff',fg='#202823' if heading else '#697d72',
                        font=(FONT,14 if heading else 11,'bold' if heading else 'normal'),
                        justify='left',anchor='w',wraplength=630)
        widget.pack(anchor='w',pady=(3,4))
        return widget

    def action(parent,text,icon,command,**kwargs):
        return GlassButton(parent,text,command,icon=icon,canvas_bg='#ffffff',height=40,**kwargs)

    settings=a.pages['settings']
    header=ttk.Frame(settings)
    header.pack(fill='x',pady=(0,12))
    ttk.Label(header,text='设置',font=(FONT,20,'bold')).pack(side='left')
    ttk.Label(header,text='自动记住保存位置、文件夹布局和批量画质',foreground='#697d72',font=(FONT,10)).pack(side='right')

    storage=Panel(settings,143).body
    label(storage,'下载与保存',True)
    row=line(storage,'保存目录')
    action(row,'选择目录','folder',a.choose_folder,kind='tinted',width=116).pack(side='right',padx=(8,0))
    ttk.Entry(row,textvariable=a.folder,width=1).pack(side='left',fill='x',expand=True)
    row=line(storage,'文件夹布局')
    ttk.Combobox(row,textvariable=a.folder_layout,values=a.layouts,state='readonly',width=24).pack(side='left')

    platform=Panel(settings,202).body
    head=tk.Frame(platform,bg='#ffffff');head.pack(fill='x')
    action(head,'Cookie 获取说明','help',a.show_cookie_help,kind='plain',width=162).pack(side='right')
    label(head,'平台 Cookie',True)
    for key,title in [('douyin','抖音'),('wechat','视频号（元宝）'),('other','其他平台')]:
        row=line(platform,title)
        action(row,'清除','remove',lambda k=key:a.set_cookie(k,''),kind='danger',width=83).pack(side='right',padx=(3,0))
        action(row,'选择','folder',lambda k=key:a.choose_cookie(k),width=90).pack(side='right',padx=(6,0))
        ttk.Entry(row,textvariable=a.cookies[key],state='readonly',width=1).pack(side='left',fill='x',expand=True)

    parse=Panel(settings,108).body
    label(parse,'链接解析',True)
    row=tk.Frame(parse,bg='#ffffff');row.pack(fill='x',pady=3)
    a.mode_box=ttk.Combobox(row,textvariable=a.mode,values=['API 优先 · 后台备用','仅第三方 API','后台浏览器','浏览器窗口'],state='readonly',width=24)
    a.mode_box.pack(side='left')
    a.api_box=ttk.Combobox(row,textvariable=a.api_choice,values=['API1','API2'],state='disabled',width=8)
    a.api_box.pack(side='left',padx=8)
    a.mode_box.bind('<<ComboboxSelected>>',lambda e:a.refresh_api_state())
    a.cookie_btn=action(row,'使用 Cookie 解析当前链接','play',lambda:a.parse(browser=False),width=232,accent=True)
    a.cookie_btn.pack(side='right')
    ttk.Label(settings,text='Cookie 会按平台自动选用。公开合集可直接下载，视频号优先免登录解析。\n红果仅支持公开分享片段，暂不支持全集下载。',
              font=(FONT,10),foreground='#697d72').pack(anchor='w',padx=6)

    about=a.pages['about']
    hero=Panel(about,118).body
    tk.Label(hero,image=a.mark,bg='#ffffff',bd=0).pack(side='left',padx=(4,15))
    a.update_btn=action(hero,'检查更新','retry',a.check_updates,width=135,accent=True)
    a.update_btn.pack(side='right',padx=4)
    label(hero,'方源视频助手',True)
    label(hero,'版本 '+version+'   ·   山湖版 Ⅱ')
    details=Panel(about,247).body
    label(details,'下载与音轨',True)
    label(details,'支持单条和批量下载，清晰度和互动数据以平台返回为准。')
    label(details,'「下载视频」保存带原声的视频与图文图片；「下载音频」只保存独立 MP3 音轨。')
    label(details,'视频平台支持抖音、YouTube、TikTok、快手、哔哩哔哩、皮皮虾、视频号、红果；图文支持抖音和快手。')
    label(details,'保存目录、文件夹布局和批量画质会自动记住；静音视频无法导出音轨。')
    label(details,'此版本为 macOS Apple 芯片版，不含字幕识别与字幕导出。')
    tools=tk.Frame(details,bg='#ffffff');tools.pack(fill='x',pady=(6,0))
    action(tools,'更新日志','log',a.show_changelog,width=132).pack(side='left')
    action(tools,'打开保存目录','folder',a.open_folder,width=158).pack(side='left',padx=8)
    ttk.Label(about,text='仅下载自有或获授权内容。此软件仅供开发测试，请在 24 小时内自行删除。',foreground='#697d72',font=(FONT,10)).pack(anchor='w',padx=6)
