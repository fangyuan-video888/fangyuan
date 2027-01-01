import tkinter as tk
from tkinter import ttk
import webbrowser
from glass_ui import GlassButton

RELEASE_PAGE = 'https://github.com/fangyuan-video888/fangyuan/releases/latest'


class UpdateDialog:
    def __init__(self, parent, manifest, current_version, start, cancel):
        self.window = tk.Toplevel(parent)
        self.window.title('方源视频助手 · 在线更新')
        self.window.geometry('720x520')
        self.window.minsize(650, 450)
        self.window.configure(bg='#f2f3f5')
        self.window.transient(parent)
        self.running = False
        self.cancelled = False
        self.start_callback, self.cancel_callback = start, cancel
        self.window.protocol('WM_DELETE_WINDOW', self.close)
        top = ttk.Frame(self.window, padding=(24, 20))
        top.pack(fill='x')
        ttk.Label(top, text='新版本 v' + manifest.get('display_version', manifest['version']), font=('PingFang SC', 20)).pack(side='left')
        GlassButton(top, '前往发布页', lambda: webbrowser.open(RELEASE_PAGE), icon='link').pack(side='right')
        ttk.Label(self.window, text='当前版本：' + current_version, foreground='#7d8c83').pack(anchor='w', padx=24)
        footer=ttk.Frame(self.window)
        footer.pack(side='bottom',fill='x')
        viewport=ttk.Frame(self.window,padding=(24,14))
        viewport.pack(fill='both',expand=True)
        self.canvas=tk.Canvas(viewport,bg='#f2f3f5',highlightthickness=0)
        scrollbar=ttk.Scrollbar(viewport,orient='vertical',command=self.canvas.yview)
        scrollbar.pack(side='right',fill='y')
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(side='left',fill='both',expand=True)
        content=ttk.Frame(self.canvas)
        self.content_window=self.canvas.create_window((0,0),window=content,anchor='nw')
        content.bind('<Configure>',lambda event:self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        def resize(event):
            self.canvas.itemconfigure(self.content_window,width=event.width)
            for label in self.section_bodies:label.configure(wraplength=max(100,event.width-48))
        self.canvas.bind('<Configure>',resize)
        def wheel(event):
            bounds=self.canvas.bbox('all')
            if not bounds or bounds[3]<=self.canvas.winfo_height():return
            direction=(-1 if event.num==4 else 1) if getattr(event,'num',None) in (4,5) else (-1 if event.delta>0 else 1)
            self.canvas.yview_scroll(direction*3,'units')
            return 'break'
        self.window.bind('<MouseWheel>',wheel)
        self.window.bind('<Button-4>',wheel)
        self.window.bind('<Button-5>',wheel)
        sections = manifest.get('sections')
        if not isinstance(sections, dict):
            sections = {'新增功能': str(manifest.get('notes') or '请前往发布页查看说明。')}
        self.section_buttons = []
        self.section_bodies = []
        for name in ('修复问题', '新增功能', '优化改进'):
            body = str(sections.get(name) or '本次无新增说明。')[:1500]
            box = ttk.Frame(content)
            box.pack(fill='x', pady=3)
            button = GlassButton(box, name, None, icon='next', width=138)
            button.pack(anchor='w')
            text = ttk.Label(box, text=body, wraplength=620, justify='left', padding=(24, 8))
            def toggle(button=button, text=text, name=name):
                if text.winfo_manager():
                    text.pack_forget()
                    button.configure(icon='next')
                else:
                    text.pack(fill='x')
                    button.configure(icon='down')
            button.configure(command=toggle)
            self.section_buttons.append(button)
            self.section_bodies.append(text)
        more = ttk.Label(content, text='查看更多', foreground='#397ac1', cursor='hand2')
        more.pack(anchor='w', pady=12)
        more.bind('<Button-1>', lambda event: webbrowser.open(RELEASE_PAGE))
        self.status = tk.StringVar(value='点击更新后下载，校验完成将安装并重新启动。')
        ttk.Label(footer, textvariable=self.status, wraplength=650).pack(anchor='w', padx=24, pady=6)
        self.progress = ttk.Progressbar(footer, maximum=100)
        self.progress.pack(fill='x', padx=24, pady=10)
        bottom = ttk.Frame(footer, padding=(24, 4, 24, 18))
        bottom.pack(fill='x')
        self.update_button = GlassButton(bottom, '更新', self.begin, accent=True, icon='home', width=116)
        self.update_button.pack(side='right')
        self.cancel_button = GlassButton(bottom, '取消', self.close)
        self.cancel_button.pack(side='right', padx=10)
        if hasattr(parent,'_theme_manager'):parent._theme_manager.apply()

    def exists(self):
        return bool(self.window.winfo_exists())

    def begin(self):
        if self.running:
            return
        if not self.start_callback():
            self.status.set('正在进行其他操作，请完成后再更新。')
            return
        self.running, self.cancelled = True, False
        self.update_button.configure(state='disabled')
        self.status.set('正在下载更新…')

    def close(self):
        if self.running:
            self.cancelled = True
            self.cancel_callback()
            self.status.set('正在取消下载，请稍候…')
            self.cancel_button.configure(state='disabled')
        else:
            self.window.destroy()

    def set_progress(self, percent, text):
        self.progress['value'] = percent
        self.status.set(text)

    def failed(self, text):
        self.running = False
        self.update_button.configure(state='normal')
        self.cancel_button.configure(state='normal')
        if self.cancelled:
            self.window.destroy()
        else:
            self.status.set(text)
