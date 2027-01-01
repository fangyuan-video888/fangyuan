"""Small vector controls for the compact shell; colors follow the app theme."""
import tkinter as tk
from glass_ui import GlassButton
from ui_theme import color

from control_art import bitmap, shape, symbol, mix, focused, track_focus, pointer_focus
import ui_theme


TONES = {
    'home': ('#1562D7','#85BFFF'), 'batch': ('#6850CF','#B7A6FF'),
    'settings': ('#406590','#ADCEFD'), 'log': ('#087F7A','#67DED6'),
    'about': ('#2265C6','#8BC4FF'), 'support': ('#D33D67','#FF91AC')
}


class NavItem(tk.Canvas):
    _theme_custom=True
    def __init__(self,parent,label,command,icon='home'):
        super().__init__(parent,height=51,width=188,bg=color('#ffffff'),highlightthickness=0,bd=0,
                         cursor='hand2',takefocus=True)
        self.label,self.command,self.icon=label,command,icon
        self.selected=self.hover=self.pressed=False
        self.bind('<Configure>',lambda e:self.draw())
        track_focus(self,self.draw)
        self.bind('<Enter>',lambda e:self.set_hover(True))
        self.bind('<Leave>',lambda e:self.set_hover(False))
        self.bind('<ButtonPress-1>',self.press)
        self.bind('<ButtonRelease-1>',self.release)
        self.bind('<Return>',self.activate)
        self.bind('<space>',self.activate)
        for key,step in (('<Up>',-1),('<Down>',1)):
            self.bind(key,lambda e,d=step:self.step(d))
        self.draw()

    def step(self,direction):
        siblings=[w for w in self.master.winfo_children() if isinstance(w,NavItem)]
        siblings[(siblings.index(self)+direction)%len(siblings)].focus_set()
        return 'break'

    def press(self,event):
        pointer_focus(self)
        self.pressed=True
        self.draw()

    def release(self,event):
        run=self.pressed and 0<=event.x<self.winfo_width() and 0<=event.y<self.winfo_height()
        self.pressed=False
        self.draw()
        if run:self.activate()

    def activate(self,event=None):
        self.command()
        return 'break'

    def set_hover(self,value):self.hover=value;self.draw()
    def select(self,value):self.selected=value;self.draw()
    def apply_theme(self):self.configure(bg=color('#ffffff'));self.draw()

    def draw(self):
        self.delete('all')
        w=self.winfo_width()
        if w<8:return
        dark=ui_theme.MODE=='dark'
        tone=TONES[self.icon][dark]
        ring=color('#3b82f6') if focused(self) else None
        down=self.pressed and self.hover
        y=25+int(down)
        if self.selected:
            start,end=('#1B5ADE','#236BCE') if not dark else ('#254AC2','#246CCD')
            amount=.19 if down else .07 if self.hover else 0
            bg=shape(w,51,14,mix(start,'#092976',amount),mix(end,'#092976',amount),
                     shadow='#215BC9',ring=ring,sail=True,inset=4)
            bitmap(self,'base',bg,w//2,25)
            ink=tone='#ffffff'
        else:
            if self.hover or ring:
                bg=shape(w,51,14,mix(color('#ffffff'),tone,.15 if down else .07) if self.hover else None,ring=ring,inset=4)
                bitmap(self,'base',bg,w//2,25)
            chip=shape(31,31,10,mix(color('#ffffff'),tone,.16 if dark else .105),inset=0)
            bitmap(self,'chip',chip,29,y)
            ink=color('#202823')
        bitmap(self,'icon',symbol(self.icon,tone,21 if self.selected else 18),29,y)
        self.create_text(57,y,text=self.label,anchor='w',fill=ink,
                         font=('PingFang SC',12,'bold' if self.selected else 'normal'))


class GroupTitle(tk.Canvas):
    _theme_custom=True
    def __init__(self,parent,label):
        super().__init__(parent,height=25,width=1,bd=0,highlightthickness=0)
        self.label=label
        self.bind('<Configure>',lambda e:self.apply_theme())

    def apply_theme(self):
        self.configure(bg=color('#ffffff'))
        self.delete('all')
        item=self.create_text(14,12,text=self.label,anchor='w',font=('PingFang SC',10,'bold'),fill=color('#697d72'))
        x=self.bbox(item)[2]+12
        if self.winfo_width()>x+12:
            self.create_line(x,12,self.winfo_width()-12,12,fill=color('#e1e6e2'))


class Landscape(tk.Canvas):
    _theme_custom=True
    def __init__(self,parent,app,batch=False):
        from PIL import Image
        self.images=[]
        for name in ('day','night'):
            with Image.open(app.asset_dir/f'lake-{name}.jpg') as img:
                self.images.append(img.copy())
        self.batch=batch
        self.key=None
        super().__init__(parent,height=136 if batch else 182,width=1,bd=0,highlightthickness=0)
        self.bind('<Configure>',lambda e:self.apply_theme())
        self.apply_theme()

    def apply_theme(self):
        import ui_theme
        from PIL import Image,ImageTk,ImageDraw
        w,h=self.winfo_width(),self.winfo_height()
        dark=ui_theme.MODE=='dark'
        self.configure(bg=color('#f2f3f5'))
        if w<5 or (w,h,dark)==self.key:return
        self.key=(w,h,dark)
        # Keep the sun circular and the sailboat above the lower edge.
        scene=self.images[int(dark)]
        sw=min(w,round(h*6.1))
        sh=max(h,round(sw/4.5))
        art=scene.resize((sw,sh),Image.Resampling.LANCZOS)
        top=round((sh-h)*.53)
        art=art.crop((0,top,sw,top+h))
        if sw<w:
            sky=art.crop((0,0,1,h)).resize((w,h))
            sky.paste(art,(w-sw,0))
            art=sky
        mask=Image.new('L',(w*2,h*2))
        ImageDraw.Draw(mask).rounded_rectangle((0,0,w*2-1,h*2-1 if self.batch else h*2+50),44,fill=255)
        art.putalpha(mask.resize((w,h),Image.Resampling.LANCZOS))
        self.photo=ImageTk.PhotoImage(art)
        self.delete('all')
        self.create_image(0,0,image=self.photo,anchor='nw')
        cy=h*.48
        self.create_text(28,cy-16,text='批量下载' if self.batch else '单条下载',anchor='w',
                         font=('PingFang SC',25,'bold'),fill='#ffffff' if dark else '#112d57')
        self.create_text(30,cy+24,text='粘贴多个链接或导入 TXT，自动跳过重复项' if self.batch else '视频与独立音轨（MP3），可分开下载',
                         anchor='w',fill='#dbebff' if dark else '#233f66',font=('PingFang SC',11))


class Appearance(tk.Canvas):
    _theme_custom=True
    def __init__(self,parent,app):
        self.app=app
        super().__init__(parent,height=46,width=1,highlightthickness=0,bd=0,cursor='hand2',takefocus=True)
        self.bind('<Button-1>',self.pick)
        for key in ('<space>','<Return>'):
            self.bind(key,lambda e:app.theme_manager.set('light' if ui_theme.MODE=='dark' else 'dark'))
        self.bind('<Left>',lambda e:app.theme_manager.set('light'))
        self.bind('<Right>',lambda e:app.theme_manager.set('dark'))
        self.bind('<Configure>',lambda e:self.apply_theme())
        track_focus(self,self.apply_theme)

    def pick(self,event):
        pointer_focus(self)
        self.app.theme_manager.set('dark' if event.x>=self.winfo_width()/2 else 'light')

    def apply_theme(self):
        self.configure(bg=color('#ffffff'));self.delete('all')
        w=self.winfo_width()
        if w<12:return
        dark=ui_theme.MODE=='dark'
        ring=color('#3b82f6') if focused(self) else None
        bitmap(self,'rail',shape(w,46,21,color('#f5f7f7'),ring=ring),w//2,23)
        for i,(glyph,text) in enumerate([('sun','浅色'),('moon','深色')]):
            x=int(6+(w-12)*(i+.5)/2)
            on=i==int(dark)
            if on:
                bitmap(self,'pill',shape(w//2,40,17,'#455471' if dark else '#FFFFFF',shadow='#22386A'),x,23)
            ink=color('#202823' if on else '#697d72')
            tint=('#FFBD52' if dark else '#D78000') if not i else ('#C3C6FF' if dark else '#6764C2')
            bitmap(self,glyph,symbol(glyph,tint if on else color('#697d72'),18),x-18,23)
            self.create_text(x+11,23,text=text,font=('PingFang SC',11,'bold' if on else 'normal'),fill=ink)


def download_header(parent,app,batch=False):
    from tkinter import ttk
    from glass_ui import GlassButton
    if batch:
        Landscape(parent,app,True).pack(fill='x',pady=(0,8))
    header=ttk.Frame(parent)
    header.pack(fill='x',pady=(0,6))
    ttk.Label(header,text='保存位置' if batch else '最近保存',font=('PingFang SC',13 if batch else 15,'bold')).pack(side='left')
    if not batch:
        app.range_label=tk.StringVar()
        ttk.Label(header,textvariable=app.range_label,font=('Helvetica Neue',10),foreground='#697d72').pack(side='left',padx=12)
    GlassButton(header,'更改目录',app.choose_folder,width=112,icon='folder',height=38,font=('PingFang SC',10)).pack(side='right')
    path=ttk.Label(header,textvariable=app.folder,width=1,takefocus=True,anchor='e',foreground='#697d72',cursor='hand2',font=('PingFang SC',10))
    path.pack(side='left',fill='x',expand=True,padx=12)
    path.bind('<Return>',lambda event:app.open_folder())
    path.bind('<Button-1>',lambda event:app.open_folder())


class Membership(GlassButton):
    def __init__(self,parent,app):
        self.logo=app.gpt_logo
        super().__init__(parent,'会员充值入口',app.open_membership,canvas_bg='#ffffff',height=94,width=1)

    def draw(self):
        self.delete('all')
        w=self.winfo_width()
        if w<20:return
        self.configure(cursor='hand2')
        accent=color('#3b82f6')
        wash=mix(color('#ffffff'),accent,.13 if self.hover else .055)
        ring=accent if focused(self) else None
        bitmap(self,'surface',shape(w,94,16,wash,edge=color('#e1e6e2'),ring=ring),w//2,47)
        bitmap(self,'iconbg',shape(38,38,12,'#FFFFFF',inset=0),34,34)
        self.create_image(34,34,image=self.logo)
        self.create_text(61,22,text='GPT Plus 会员',anchor='w',font=('PingFang SC',11,'bold'),fill=color('#202823'))
        self.create_text(61,43,text='第三方代充 · 125 元/月',anchor='w',font=('PingFang SC',9),fill=color('#697d72'))
        self.create_line(16,58,w-16,58,fill=color('#e1e6e2'))
        self.create_text(w/2-10,74,text=self.text,font=('PingFang SC',10,'bold'),fill=accent)
        bitmap(self,'external',symbol('link',accent,15),w//2+39,74)


class Panel(tk.Canvas):
    _theme_custom=True
    def __init__(self,parent,height):
        super().__init__(parent,bd=0,highlightthickness=0,height=height,width=1)
        self.pack(fill='x',pady=(0,10))
        self.body=tk.Frame(self,bg='#ffffff')
        self.body.place(x=19,y=10,relwidth=1,width=-38,relheight=1,height=-20)
        self.bind('<Configure>',lambda e:self.apply_theme())

    def apply_theme(self):
        self.configure(bg=color('#f2f3f5'))
        self.delete('all')
        w,h=self.winfo_width(),self.winfo_height()
        if w>5 and h>5:
            bitmap(self,'panel',shape(w,h,18,color('#ffffff'),edge=color('#e1e6e2'),inset=1),w//2,h//2)
