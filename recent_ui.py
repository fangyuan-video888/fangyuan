"""Bounded, read-only listing of the configured output folder."""
from datetime import datetime
from pathlib import Path
import heapq
import re
import subprocess
from functools import lru_cache
import os
import queue
import threading
import tkinter as tk
from tkinter import font
from glass_ui import rounded, blend
from ui_theme import color
from control_art import bitmap, symbol
from platform_utils import ffmpeg_exe, no_window_kwargs, reveal_file

FONT='PingFang SC'
LATIN='Helvetica Neue'
TYPES={ext:kind for kind,group in enumerate(('mp4 webm mov mkv m4v','mp3 m4a wav aac','jpg jpeg png webp')) for ext in group.split()}
ICONS=('video','audio','photo')

def latest(folder):
    if not folder.strip():return []
    found=[]
    dirs=[]
    def scan(path,top):
        with os.scandir(path) as files:
            for index,f in enumerate(files):
                if index>=4000:break
                try:
                    if f.is_symlink() or os.path.isjunction(f.path):continue
                    if top and f.is_dir():
                        if f.name.startswith(".fy-"):continue
                        dirs.append((f.stat().st_mtime,f.path))
                        continue
                    ext=Path(f.name).suffix[1:].lower()
                    if '.partial.' in f.name or ext not in TYPES or not f.is_file():continue
                    stat=f.stat()
                    found.append((stat.st_mtime,f.path,stat.st_size,ext))
                except OSError:continue
    scan(Path(folder).expanduser(),True)
    for _,path in heapq.nlargest(32,dirs):
        try:scan(path,False)
        except OSError:pass
    # Use the actual bundle name before stripping display-only tags or IDs.
    groups={}
    for ts,path,size,ext in heapq.nlargest(240,found):
        file=Path(path)
        stem=file.stem
        if stem in ('视频','音轨','音频'):
            key=file.parent
        elif re.search(r' - (视频|音轨|音频)$',stem):
            key=file.parent/stem.rsplit(' - ',1)[0]
        else:
            key=file
        if key not in groups:
            if len(groups)>=12:continue
            name=stem if key==file else key.name
            name=re.sub(r'\s*\[[\w-]{6,}\]$','',name)
            groups[key]=[ts,path,0,[],name.split('#')[0].strip() or name]
        row=groups[key]
        row[2]+=size
        if ext not in row[3]:row[3].append(ext)
        if TYPES[ext]<TYPES[Path(row[1]).suffix[1:].lower()]:row[1]=path
    return list(groups.values())


@lru_cache(maxsize=24)
def poster(path,stamp):
    # Only decode local video containers. Keep frames in memory.
    if Path(path).suffix.lower() not in ('.mp4','.mov','.m4v','.mkv','.webm'):return
    try:
        result=subprocess.run([ffmpeg_exe(),'-nostdin','-v','error','-protocol_whitelist','file',
            '-format_whitelist','mov,matroska,webm','-threads','1','-ss','1','-i',path,
            '-map','0:v:0','-frames:v','1','-vf','scale=88:50:force_original_aspect_ratio=increase,crop=88:50',
            '-f','rawvideo','-pix_fmt','rgb24','pipe:1'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            **no_window_kwargs(),timeout=4)
        if len(result.stdout)==88*50*3:return result.stdout
    except (OSError,subprocess.TimeoutExpired):
        return


class Recent(tk.Canvas):
    _theme_custom=True
    def __init__(self,parent,app):
        super().__init__(parent,width=1,height=1,highlightthickness=0,bd=0,takefocus=True)
        self.app=app
        self.count=0
        self.bind('<Destroy>',lambda e:self.stop_covers.set() if hasattr(self,'stop_covers') else None)
        self.rows=[]
        self.offset=0
        self.covers={}
        self.bind('<MouseWheel>',lambda e:self.scroll(-1 if e.delta>0 else 1))
        self.bind('<Button-4>',lambda e:self.scroll(-1))
        self.bind('<Button-5>',lambda e:self.scroll(1))
        self.hover=-1
        self.focus_row=0
        self.job=None
        self.pending=False
        self.mail=queue.SimpleQueue()
        self.note='正在读取保存目录…'
        self.face=font.Font(family=FONT,size=12,weight='bold')
        self.bind('<Configure>',lambda e:self.draw())
        self.bind('<Motion>',lambda e:self.point(e.y))
        self.bind('<Leave>',lambda e:self.point(-1))
        self.bind('<Button-1>',lambda e:self.open_row(self.index(e.y)))
        self.bind('<Return>',lambda e:self.open_row(self.focus_row))
        for seq in ('<FocusIn>','<FocusOut>'):self.bind(seq,lambda e:self.draw())
        self.bind('<Down>',lambda e:self.move_focus(1))
        self.bind('<Up>',lambda e:self.move_focus(-1))
        app.folder.trace_add('write',self.refresh)
        self.refresh()

    def refresh(self,*args):
        if args:
            self.rows=[]
            self.covers.clear()
            self.note='正在读取保存目录…'
            self.draw()
        if self.job:self.after_cancel(self.job)
        self.job=self.after(250,self.load)

    def load(self):
        self.job=None
        if self.pending:
            self.refresh()
            return
        folder=self.app.folder.get()
        mail=self.mail
        def read():
            try:mail.put((latest(folder),'下载完成后，文件会显示在这里'))
            except FileNotFoundError:mail.put(([],'下载完成后，文件会显示在这里'))
            except (ValueError,OSError):mail.put(([],'暂时无法读取，请检查保存目录'))
        self.pending=True
        threading.Thread(target=read,daemon=True).start()
        def poll():
            if mail.empty():
                self.after(80,poll)
                return
            self.pending=False
            rows,note=mail.get()
            if folder==self.app.folder.get():
                self.rows,self.note=rows,note
                self.offset=0
                self.covers={row[1]:self.covers[row[1]] for row in rows if row[1] in self.covers}
                self.load_covers(rows)
                self.hover=-1
                self.focus_row=0
                self.draw()
        poll()

    def load_covers(self,rows):
        if hasattr(self,'stop_covers'):self.stop_covers.set()
        stop=self.stop_covers=threading.Event()
        inbox=queue.SimpleQueue()
        def decode():
            for stamp,path,*_ in rows:
                if stop.is_set():return
                data=poster(path,stamp)
                if data:inbox.put((path,data))
            inbox.put(None)
        def paint():
            if stop.is_set():return
            while not inbox.empty():
                item=inbox.get()
                if item is None:return
                from PIL import Image, ImageTk, ImageDraw
                path,data=item
                image=Image.frombytes('RGB',(88,50),data)
                mask=Image.new('L',(264,150))
                ImageDraw.Draw(mask).rounded_rectangle((0,0,263,149),25,fill=255)
                image.putalpha(mask.resize((88,50),Image.Resampling.LANCZOS))
                self.covers[path]=ImageTk.PhotoImage(image)
                self.draw()
            self.after(70,paint)
        threading.Thread(target=decode,daemon=True).start()
        paint()

    def scroll(self,step):
        self.offset=max(0,min(len(self.rows)-self.count,self.offset+step))
        self.draw()

    def apply_theme(self):
        self.configure(bg=color('#f2f3f5'))
        self.draw()

    def index(self,y):
        idx=(y-5)//self.rh if hasattr(self,'rh') else -1
        return idx if 0<=idx<getattr(self,'count',0) else -1

    def point(self,y):
        idx=self.index(y)
        if self.hover!=idx:
            self.hover=idx
            self.configure(cursor='hand2' if idx>=0 else '')
            self.draw()

    def move_focus(self,step):
        if not 0<=self.focus_row+step<self.count:return self.scroll(step)
        self.focus_row+=step
        self.draw()

    def open_row(self,idx):
        if 0<=idx<self.count:
            try:
                path=Path(self.rows[self.offset+idx][1])
                if not path.is_file():raise FileNotFoundError()
                reveal_file(path.absolute())
            except OSError:
                self.app.status.set('无法打开该目录，请检查文件位置。')
                self.refresh()

    def draw(self):
        self.delete('all')
        w,h=self.winfo_width(),self.winfo_height()
        self.count=min(len(self.rows),max(0,(h-10)//76))
        if min(w,h)<30:return
        self.offset=max(0,min(self.offset,len(self.rows)-self.count))
        label=f'{self.offset+1} – {self.offset+self.count}   /   {len(self.rows)}' if 0<self.count<len(self.rows) else ''
        if self.app.range_label.get()!=label:self.app.range_label.set(label)
        self.rh=min(94,(h-10)//max(1,self.count))
        end=10+self.count*self.rh if self.count else min(h,220)
        rounded(self,1,1,w-1,end-2,20,fill=color('#ffffff'),outline=color('#e1e6e2'))
        if not self.count:
            bitmap(self,'empty',symbol('folder',color('#3b82f6'),30),w/2,end/2-19)
            self.create_text(w/2,end/2+22,text=self.note,font=(FONT,12),fill=color('#697d72'))
            return
        self.focus_row=min(self.focus_row,self.count-1)
        import ui_theme
        for i,(ts,filename,size,formats,name) in enumerate(self.rows[self.offset:self.offset+self.count]):
            y=5+i*self.rh
            cy=int(y+self.rh/2)
            active=self.hover==i or self.focus_get() is self and i==self.focus_row
            if i:self.create_line(122,y,w-24,y,fill=color('#e1e6e2'))
            if active:rounded(self,6,y+1,w-6,y+self.rh-1,16,fill=color('#edf3ff'),outline='')
            formats=sorted(formats,key=TYPES.get)
            if filename in self.covers:
                self.create_image(63,cy,image=self.covers[filename])
            else:
                rounded(self,19,cy-25,107,cy+25,14,fill=color('#edf3ff'),outline='')
                bitmap(self,f'type-{TYPES[formats[0]]}',symbol(ICONS[TYPES[formats[0]]],color('#3b82f6'),20),63,cy)
            if self.face.measure(name)>w-315:
                lo,hi=0,len(name)
                while hi-lo>1:
                    m=(lo+hi)//2
                    if self.face.measure(name[:m])<w-334:lo=m
                    else:hi=m
                name=name[:lo].rstrip()+'…'
            self.create_text(124,cy-13,text=name,font=self.face,anchor='w',fill=color('#202823'))
            x=124
            for ext in formats[:4]:
                ink=('#055CB8','#7533B1','#00715F')[TYPES[ext]]
                if ui_theme.MODE=='dark':ink=blend(ink,'#ffffff',.62)
                wash=blend(color('#ffffff'),ink,.14 if ui_theme.MODE=='dark' else .10)
                length=max(38,len(ext)*8+12)
                rounded(self,x,cy+4,x+length,cy+24,9,fill=wash,outline='')
                self.create_text(x+length/2,cy+14,text=ext.upper(),font=(LATIN,10,'bold'),fill=ink)
                x+=length+6
            amount=f'{size/1048576:.1f} MB' if size>1048576 else f'{size/1024:.1f} KB'
            self.create_text(x+6,cy+14,text=amount,font=(LATIN,11),anchor='w',fill=color('#697d72'))
            try:when=datetime.fromtimestamp(ts).strftime('%m/%d    %H:%M')
            except (ValueError,OverflowError,OSError):when=''
            self.create_text(w-67,cy,text=when,anchor='e',font=(LATIN,12),fill=color('#697d72'))
            bitmap(self,'arrow',symbol('next',color('#3b82f6' if active else '#7d8c83'),12),w-33,cy)
