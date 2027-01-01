"""Serial batch queue; the worker never reads or changes Tk widgets."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import csv, os, ctypes
from tkinter import font
from dashboard_widgets import download_header
from glass_ui import GlassButton, GlassSurface
from batch_editor import LinkEditor, tooltip
from platform_utils import IS_MAC, IS_WIN, open_path, reveal_file, shortcut


def select_file(path):
    if not IS_WIN:
        reveal_file(path)
        return
    shell=ctypes.windll.shell32
    pidl=ctypes.c_void_p()
    if shell.SHParseDisplayName(str(path),None,ctypes.byref(pidl),0,None)!=0:
        raise OSError('无法定位文件')
    try:
        parent=ctypes.c_void_p()
        if shell.SHParseDisplayName(str(path.parent),None,ctypes.byref(parent),0,None)!=0:
            raise OSError('无法定位目录')
        try:
            shell.ILFindLastID.restype=ctypes.c_void_p
            child=ctypes.c_void_p(shell.ILFindLastID(pidl))
            if shell.SHOpenFolderAndSelectItems(parent,1,ctypes.byref(child),0)!=0:
                os.startfile(str(path.parent))
        finally:
            ctypes.windll.ole32.CoTaskMemFree(parent)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(pidl)


class BatchDialog:
    def __init__(self, app, collect, host=None):
        self.app, self.collect = app, collect
        self.embedded=host is not None
        if self.embedded:
            self.window=ttk.Frame(host)
            self.window.pack(fill='both',expand=True)
        else:
            self.window=tk.Toplevel(app.root)
            self.window.title('批量解析下载')
            self.window.geometry('880x610')
            self.window.configure(bg='#f2f3f5')
        self.rows = {}
        self.modes = {}
        self.running = False
        if not self.embedded:self.window.protocol('WM_DELETE_WINDOW', self.close)
        frame = ttk.Frame(self.window, padding=0 if self.embedded else 16)
        frame.pack(fill='both', expand=True)
        if self.embedded:
            download_header(frame, app, batch=True)
        else:
            ttk.Label(frame, text='批量下载', font=('PingFang SC', 21, 'bold')).pack(anchor='w')
        if not self.embedded:
            ttk.Label(frame, text='粘贴多个分享链接，或导入 TXT 文件。重复链接会自动跳过。', foreground='#697d72').pack(pady=(0, 10))
        self.editor=LinkEditor(frame,self)
        self.input=self.editor.text
        self.bar=bar=ttk.Frame(frame);bar.pack(fill='x')
        self.add_btn=GlassButton(bar,text='加入任务',command=self.add,icon='add',width=116,fill='#edf3ff');self.add_btn.pack(side='left')
        self.list_btn=GlassButton(bar,text="导入抖音主页 / 合集",width=177,icon='batch',command=self.download_list);self.list_btn.pack(side="left",padx=6)
        self.import_btn=GlassButton(bar,text='导入 TXT',width=110,icon='import',command=self.import_txt);self.import_btn.pack(side='left',padx=6)
        self.clear_btn=GlassButton(bar,text='清空任务',width=112,icon='trash',kind='danger',command=self.clear);self.clear_btn.pack(side='left')
        GlassButton(bar,text='导出结果',width=112,icon='export',command=self.export).pack(side='right')
        table=ttk.Frame(frame)
        # Reserve footer space before allocating the table.

        self.tree=ttk.Treeview(table,columns=('url','state','detail'),show='headings',height=4)
        for col,label,width in [('url','视频链接',283),('state','状态',84),('detail','结果   ·   单击已完成的行定位文件',310)]:
            self.tree.heading(col,text=label,anchor='center' if col=='state' else 'w');self.tree.column(col,width=width,minwidth=76 if col=='state' else 140,stretch=col=='detail',anchor='center' if col=='state' else 'w')
        self.paths={}
        self.dragged=False
        self.tip=None
        self.tip_job=None
        self.hover_cell=None
        self.measure=font.Font(font=ttk.Style().lookup('Treeview','font') or 'TkDefaultFont')
        self.tree.bind('<Motion>',self.hover)
        self.tree.bind('<Leave>',self.hide_tip)
        self.tree.bind('<Unmap>',self.hide_tip)
        self.tree.bind('<MouseWheel>',self.hide_tip,add='+')
        self.tree.bind('<Shift-MouseWheel>',self.scroll_x)
        self.tree.bind('<Return>',lambda e:self.reveal(self.tree.focus()))
        self.tree.bind('<Control-c>',self.copy_detail)
        if IS_MAC:self.tree.bind('<Command-c>',self.copy_detail)
        self.tree.bind('<Button-2>',self.menu)
        self.tree.bind('<Button-3>',self.menu)
        self.drag_item=None
        self.tree.bind('<ButtonPress-1>',self.drag_start,add='+')
        self.tree.bind('<B1-Motion>',self.reorder,add='+')
        self.tree.bind('<ButtonRelease-1>',self.drag_end,add='+')
        self.tree.bind('<Alt-Up>',lambda e:self.move_selected(-1))
        self.tree.bind('<Alt-Down>',lambda e:self.move_selected(1))
        vertical=ttk.Scrollbar(table,orient='vertical',command=self.tree.yview)
        vertical.pack(side='right',fill='y');self.tree.configure(yscrollcommand=vertical.set)
        self.tree.pack(side='left',fill='both',expand=True)
        scroll=ttk.Scrollbar(frame,orient='horizontal',command=self.tree.xview)
        self.tree.configure(xscrollcommand=scroll.set)
        row=ttk.Frame(frame);row.pack(side='bottom',fill='x',pady=(8,0))
        self.quality=app.batch_quality
        ttk.Label(row,text='画质上限').pack(side='left')
        self.quality_box=ttk.Combobox(row,textvariable=self.quality,state='readonly',values=app.batch_limits,width=12)
        self.quality_box.pack(side='left',padx=8)
        self.start_btn=GlassButton(row,text='仅下载视频',width=143,icon='video',accent=True,command=self.start)
        self.start_btn.pack(side='right')
        self.bundle_btn=GlassButton(row,text='下载音频',width=135,icon='audio',command=lambda:self.start(kind='audio'))
        self.bundle_btn.pack(side='right',padx=5)
        self.retry_btn=GlassButton(row,text='重试失败/取消',width=144,icon='retry',command=lambda:self.start(True))
        self.retry_btn.pack(side='right')
        self.cancel_btn=GlassButton(row,text='停止下载',kind='danger',icon='stop',width=143,command=app.cancel.set,state='disabled')
        tooltip(self.start_btn,'保存带原声的视频（图文作品保存全部图片），不生成独立音轨')
        tooltip(self.bundle_btn,'只保存独立 MP3 音轨；临时下载的视频在提取完成后自动删除')
        tooltip(self.retry_btn,'按每个任务上次选择的下载方式重试')
        self.summary=tk.StringVar(value='等待添加任务')
        self.layout_hint=tk.StringVar()
        def show_layout(*_):
            mode=app.folder_layout.get()
            self.layout_hint.set('当前布局：所有视频同文件夹。视频存为「标题 [id] - 视频」，音频存为「标题 [id] - 音频.mp3」，图文各建独立文件夹。'
                                 if mode==app.layouts[0] else '当前布局：每个视频一个文件夹。视频（视频.扩展名）与音轨（音轨.mp3）放在作品文件夹内，图文同样独立成文件夹。')
        show_layout()
        app.folder_layout.trace_add('write',show_layout)
        ttk.Label(frame,textvariable=self.layout_hint,foreground='#697d72',font=('PingFang SC',10)).pack(side='bottom',anchor='w',pady=(4,0))
        ttk.Label(frame,textvariable=self.summary,foreground='#697d72',font=('PingFang SC',10),wraplength=660).pack(side='bottom',anchor='w',pady=(4,0))
        scroll.pack(side='bottom',fill='x')
        table.pack(fill='both',expand=True,pady=(8,0))
        self.empty_hint=tk.Label(self.tree,text='还没有任务   ·   粘贴链接后点击「加入任务」，或直接导入 TXT 文件',
                                 bg='#ffffff',fg='#697d72',font=('PingFang SC',11),cursor='hand2')
        self.empty_hint.bind('<Button-1>',lambda e:self.input.focus_set())
        self.empty_hint.place(relx=.5,rely=.5,y=18,anchor='center')
        if hasattr(app,'theme_manager'):app.theme_manager.apply()

    def scroll_x(self,event):
        self.hide_tip()
        self.tree.xview_scroll(-60 if event.delta>0 else 60,'units')
        return 'break'

    def reveal(self,item):
        path=self.paths.get(item)
        if not path:return
        self.hide_tip()
        try:
            if path.is_file():
                select_file(path)
            elif path.is_dir():
                open_path(path)
            elif path.parent.is_dir():
                open_path(path.parent)
                self.toast('文件已移动或删除，已打开原保存目录')
            else:self.toast('原保存目录已不存在')
        except OSError:self.toast('无法打开保存目录，请检查文件位置')

    def copy_detail(self,event=None):
        item=self.tree.focus()
        if item:
            value=str(self.paths.get(item) or self.tree.set(item,'detail') or self.tree.set(item,'url'))
            self.tree.clipboard_clear()
            self.tree.clipboard_append(value)
            self.toast('已复制完整路径' if item in self.paths else '已复制内容')
        return 'break'

    def menu(self,event):
        self.hide_tip()
        item=self.tree.identify_row(event.y)
        if not item:return
        self.tree.selection_set(item)
        self.tree.focus(item)
        menu=tk.Menu(self.tree,tearoff=False)
        if item in self.paths:menu.add_command(label='打开所在位置',command=lambda:self.reveal(item))
        menu.add_command(label='复制完整路径' if item in self.paths else '复制内容',command=self.copy_detail,accelerator=shortcut('C'))
        try:menu.tk_popup(event.x_root,event.y_root)
        finally:menu.grab_release()

    def hide_tip(self,event=None):
        if self.tip_job:self.tree.after_cancel(self.tip_job)
        if self.tip:self.tip.destroy()
        self.tip=self.tip_job=self.hover_cell=None
        if event:self.tree.configure(cursor='')

    def hover(self,event):
        tree=self.tree
        item=tree.identify_row(event.y)
        column=tree.identify_column(event.x)
        if not item or tree.identify_region(event.x,event.y)!='cell':
            self.hide_tip(event)
            return
        if self.hover_cell==(item,column):return
        self.hide_tip()
        self.hover_cell=(item,column)
        tree.configure(cursor='hand2' if item in self.paths else '')
        def show():
            self.tip_job=None
            bounds=tree.bbox(item,column)
            if not bounds:return
            value=str(self.paths[item]) if item in self.paths else tree.set(item,column)
            if not value or (item not in self.paths and self.measure.measure(value)<bounds[2]-14):return
            from ui_theme import color
            if item in self.paths:value=f'单击定位文件   ·   {shortcut("C")} 复制路径\n'+value
            host=self.window
            tip=self.tip=tk.Label(host,text=value,wraplength=min(610,host.winfo_width()-52),justify='left',
                                  padx=12,pady=9,font=('PingFang SC',11),bd=0)
            tip._theme_custom=True
            tip.apply_theme=lambda:tip.configure(bg=color('#202823'),fg=color('#ffffff'))
            tip.apply_theme()
            x=tree.winfo_rootx()-host.winfo_rootx()+event.x
            y=tree.winfo_rooty()-host.winfo_rooty()+bounds[1]
            h=tip.winfo_reqheight()
            tip.place(x=max(6,min(x,host.winfo_width()-tip.winfo_reqwidth()-8)),
                      y=y-h-5 if y>h+6 else y+bounds[3]+5)
            tip.lift()
        self.tip_job=tree.after(350,show)

    def drag_start(self,event):
        self.hide_tip()
        self.dragged=False
        self.press_xy=event.x,event.y
        self.drag_item=self.tree.identify_row(event.y) if self.tree.identify_region(event.x,event.y)=='cell' else None

    def drag_end(self,event):
        item=self.drag_item
        self.drag_item=None
        self.tree.configure(cursor='')
        if item and not self.dragged and self.tree.identify_row(event.y)==item and self.tree.identify_region(event.x,event.y)=='cell':
            self.reveal(item)

    def reorder(self,event):
        if not self.drag_item:return
        x,y=self.press_xy
        if max(abs(event.x-x),abs(event.y-y))>=5:self.dragged=True
        if self.running or not self.dragged:return 'break'
        item=self.tree.identify_row(event.y)
        if item and item!=self.drag_item:
            self.tree.configure(cursor='sb_v_double_arrow')
            self.move(self.drag_item,self.tree.index(item))
        return 'break'

    def widen(self,column,value):
        width=min(2400,self.measure.measure(str(value)[:800])+38)
        if width>self.tree.column(column,'width'):self.tree.column(column,width=width)

    def move_selected(self,step):
        item=self.tree.focus()
        if item and not self.running:self.move(item,self.tree.index(item)+step)
        return 'break'

    def move(self,item,index):
        self.tree.move(item,'',max(0,min(len(self.rows)-1,index)))
        self.tree.see(item)
        lookup={iid:url for url,iid in self.rows.items()}
        self.rows={lookup[iid]:iid for iid in self.tree.get_children()}
        self.summary.set('已调整顺序，待下载任务按列表从上到下执行。')

    def toast(self,text):
        if getattr(self,'notice',None) and self.notice.winfo_exists():self.notice.destroy()
        from ui_theme import color
        self.notice=tk.Label(self.window,text=text,bg=color('#edf3ff'),fg=color('#3b82f6'),
                             padx=16,pady=9,font=('PingFang SC',12,'bold'))
        self.notice._theme_custom=True
        self.notice.apply_theme=lambda:self.notice.configure(bg=color('#edf3ff'),fg=color('#3b82f6'))
        self.notice.place(relx=.5,y=12,anchor='n')
        self.notice.after(2200,self.notice.destroy)

    def exists(self):
        return bool(self.window.winfo_exists())

    def close(self):
        if self.running:
            self.summary.set('请先点击停止，等待当前任务结束后关闭。')
        else:
            if self.embedded:
                self.app.show_page('home')
            else:self.window.destroy()

    def download_list(self):
        import re
        from douyin_list import collect
        if self.running or self.app.busy:
            return
        links = re.findall(r"https?://[^\s<>]+", self.input.get("1.0","end").replace(r"\:",":"))
        if len(links) != 1:
            self.summary.set("请粘贴一个抖音主页或合集分享链接。")
            return
        self.summary.set("正在读取列表，如需登录请在浏览器窗口完成。")
        self.set_running(True)
        cookie_path = self.app.cookies['douyin'].get()
        def worker():
            try:
                urls = collect(links[0].rstrip("，。！）,.)"),self.app.cancel,lambda msg:self.app.events.put(("list_status",msg)),cookie_path=cookie_path)
                self.app.events.put(("list_ready",urls))
            finally:
                self.app.events.put(("list_finished",None))
        self.app.start(worker)

    def run_collected(self, urls):
        if self.app.cancel.is_set():
            return
        if not urls:
            self.summary.set('未找到可添加的作品。')
            return
        self.enqueue(urls)
        self.input.delete('1.0','end')

    def add(self):
        if self.running:return
        urls=self.collect(self.input.get('1.0','end'))
        if not urls:
            self.toast('没有识别到支持的视频链接，请检查输入内容');return
        if self.editor.expanded:self.editor.toggle()
        self.enqueue(urls)
        self.input.delete("1.0","end")

    def enqueue(self,urls):
        added=0
        if urls:self.empty_hint.place_forget()
        for url in urls:
            if url not in self.rows:
                iid=self.tree.insert('', 'end',values=(url,'等待',''))
                self.widen('url',url)
                self.rows[url]=iid;added+=1
        self.toast(f"新增 {added} 条   ·   队列共 {len(self.rows)} 条")
        self.summary.set(f'新增 {added} 条任务，跳过 {len(urls)-added} 条重复链接，共 {len(self.rows)} 条。')
        self.summary.set(self.summary.get()+'  可拖动任务调整下载顺序。')

    def import_txt(self):
        path=filedialog.askopenfilename(parent=self.window,initialdir=self.app.folder.get(),filetypes=[('文本文件','*.txt')])
        if path:
            try:
                raw=Path(path).read_bytes()
                try: text=raw.decode('utf-8-sig')
                except UnicodeDecodeError: text=raw.decode('gb18030')
                self.input.insert('end','\n'+text);self.add()
            except Exception as exc: messagebox.showerror('导入失败',str(exc),parent=self.window)

    def clear(self):
        if self.running:return
        for iid in self.rows.values():self.tree.delete(iid)
        self.drag_item=None
        self.hide_tip()
        self.paths.clear()
        self.tree.column('url',width=283)
        self.tree.column('detail',width=310)
        self.tree.xview_moveto(0)
        self.rows.clear()
        self.modes.clear()
        self.summary.set('等待添加任务')
        self.empty_hint.place(relx=.5,rely=.5,y=18,anchor='center')

    def export(self):
        path=filedialog.asksaveasfilename(parent=self.window,initialdir=self.app.folder.get(),defaultextension='.csv',filetypes=[('结果表格','*.csv')])
        if path:
            with open(path,'w',newline='',encoding='utf-8-sig') as out:
                writer=csv.writer(out);writer.writerow(['链接','状态','结果'])
                for iid in self.rows.values():
                    # Prevent CSV spreadsheet formulas from executing as formulas.
                    writer.writerow(["'"+str(v) if str(v).startswith(('=','+','-','@')) else v for v in self.tree.item(iid,'values')])

    def start(self,retry=False,kind="video"):
        if self.app.busy:
            self.summary.set('请等待主界面当前任务完成。');return
        urls=[url for url,iid in self.rows.items() if self.tree.item(iid,'values')[1] in (('失败','已取消') if retry else ('等待',))]
        if not urls:
            self.summary.set('没有待执行任务，请加入链接或重试失败任务。');return
        cap=None if self.quality.get()=='最高可用' else int(self.quality.get()[:-1])
        if not retry:
            self.modes.update(dict.fromkeys(urls,kind))
        self.app.start_batch(urls,cap,self.modes.copy())

    def set_running(self,value):
        if value and self.editor.expanded:self.editor.toggle()
        self.running=value
        if value:
            self.start_btn.pack_forget()
            self.cancel_btn.pack(side='right',before=self.bundle_btn)
        else:
            self.cancel_btn.pack_forget()
            self.start_btn.pack(side='right',before=self.bundle_btn)
        for btn in (self.list_btn,self.add_btn,self.import_btn,self.clear_btn,self.start_btn,self.bundle_btn,self.retry_btn):btn.configure(state='disabled' if value else 'normal')
        self.quality_box.configure(state='disabled' if value else 'readonly')
        self.cancel_btn.configure(state='normal' if value else 'disabled')
        self.editor.expand.configure(state='disabled' if value else 'normal')

    def result(self,url,state,detail):
        if url not in self.rows:return
        item=self.rows[url]
        if self.hover_cell and self.hover_cell[0]==item:self.hide_tip()
        self.paths.pop(item,None)
        if state=='完成' and getattr(detail,'path',None):
            self.paths[item]=detail.path
        self.tree.item(item,values=(url,state,str(detail)))
        self.widen('detail',detail)
