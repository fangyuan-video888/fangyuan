import tkinter as tk
from ui_theme import color
import ui_theme
from control_art import bitmap, shape, symbol, focused, track_focus, pointer_focus
from types import SimpleNamespace

BG = '#f2f3f5'

def blend(a,b,amount):
    a=a.lstrip('#');b=b.lstrip('#')
    return '#'+''.join(f'{round(int(a[i:i+2],16)*(1-amount)+int(b[i:i+2],16)*amount):02x}' for i in (0,2,4))

def rounded(canvas, x1, y1, x2, y2, radius, **kwargs):
    radius=max(0,min(radius,(x2-x1)/2,(y2-y1)/2))
    points = [x1+radius,y1,x2-radius,y1,x2,y1,x2,y1+radius,x2,y1+radius,x2,y2-radius,
              x2,y2,x2-radius,y2,x2-radius,y2,x1+radius,y2,x1,y2,x1,y2-radius,x1,y2-radius,x1,y1+radius,x1,y1,x1+radius,y1]
    return canvas.create_polygon(points, smooth=True, splinesteps=24, **kwargs)


class GlassButton(tk.Canvas):
    _theme_custom=True
    def apply_theme(self):
        self.configure(bg=color(self.canvas_base))
        self.draw()

    def __init__(self, parent, text, command, state='normal', accent=False, **kwargs):
        accent = accent or kwargs.pop('style', None) == 'Accent.TButton'
        self.canvas_base=kwargs.pop('canvas_bg',BG)
        self.button_font=kwargs.pop('font',('PingFang SC',11,'bold' if accent else 'normal'))
        self.button_fill=kwargs.pop('fill',None)
        self.icon=kwargs.pop('icon',None)
        self.kind=kwargs.pop('kind','primary' if accent else 'tinted' if self.button_fill else 'regular')
        self.radius=kwargs.pop('radius',12)
        width=kwargs.pop('width',max(90,len(text)*14+34+(21 if self.icon else 0)))
        height=kwargs.pop('height',44)
        super().__init__(parent,width=width,height=height,bg=color(self.canvas_base),highlightthickness=0,bd=0)
        self.text, self.command, self.button_state, self.accent = text, command, state, accent
        self.hover = False
        self.pressed = False
        self.bind('<Enter>', lambda e: self.set_hover(True))
        self.bind('<Leave>', lambda e: self.set_hover(False))
        self.bind('<ButtonPress-1>', self.press)
        self.bind('<ButtonRelease-1>', self.release)
        track_focus(self,self.draw)
        self.bind('<Return>', lambda e: self.invoke())
        self.bind('<space>', lambda e: self.invoke())
        self.bind('<Configure>', lambda e: self.draw())
        self.configure(takefocus=state!='disabled')
        self.draw()

    def configure(self, cnf=None, **kwargs):
        if 'command' in kwargs:self.command=kwargs.pop('command')
        if 'icon' in kwargs:
            self.icon=kwargs.pop('icon')
            self.draw()
        if 'text' in kwargs:
            self.text=kwargs.pop('text')
            self.draw()
        if 'state' in kwargs:
            self.button_state = kwargs.pop('state')
            kwargs['takefocus']=self.button_state!='disabled'
            if self.button_state=='disabled':self.pressed=False
            self.draw()
        return super().configure(cnf, **kwargs)

    config = configure

    def set_hover(self, value):
        self.hover = value
        self.draw()

    def press(self, event):
        if self.button_state != "disabled":
            pointer_focus(self)
            self.pressed = True
            self.draw()

    def release(self, event):
        activate = self.pressed and 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        self.pressed = False
        self.draw()
        if activate:
            self.invoke()

    def invoke(self):
        if self.button_state != 'disabled':
            self.command()

    def draw(self):
        self.delete('all')
        w=self.winfo_width() if self.winfo_width()>1 else int(self.cget('width'))
        h=self.winfo_height() if self.winfo_height()>1 else int(self.cget('height'))
        if min(w,h)<10:return
        disabled=self.button_state=='disabled'
        dark=ui_theme.MODE=='dark'
        active=self.hover and not disabled
        down=self.pressed and active
        blue=color('#3b82f6')
        muted=color('#697d72')
        edge=shadow=base2=None
        if disabled:
            base=color('#e5eaed')
            ink=ic=color('#9ba7ae')
        elif self.kind=='primary':
            base,base2=('#1962E1','#164EDA') if not dark else ('#2469DB','#1B51C7')
            shadow='#0041BC'
            ink=ic='#FFFFFF'
        elif self.kind=='danger':
            base='#422837' if dark else '#FFEEF1'
            ink=ic='#FFABBA' if dark else '#B62645'
        elif self.kind=='tinted':
            base=color(self.button_fill or '#edf3ff')
            ink=ic=blue if self.button_fill!='#f5f7f7' else muted
        elif self.kind=='plain':
            base=color(self.canvas_base)
            ink=ic=blue
        else:
            base=color('#ffffff')
            base2='#232D43' if dark else '#FBFCFF'
            edge=color('#e1e6e2')
            shadow='#03070F' if dark else '#ADBFD9'
            ink=color('#202823')
            ic={'video':blue,'audio':('#BAA3FE' if dark else '#7744C3')}.get(self.icon,blue)
        if active:
            if self.kind=='primary':
                tint='#001B67';fraction=.26 if down else .103
            else:
                tint=ic;fraction=.17 if down else .075
                if edge:edge=blend(edge,ic,.40)
            base=blend(base,tint,fraction)
            if base2:base2=blend(base2,tint,fraction)
        ring=blue if focused(self) and not disabled else None
        panel=shape(w,h,min(self.radius,(h-6)//2),base,base2,edge,
                    None if down else shadow,ring)
        bitmap(self,'plate',panel,w//2,h//2+int(down))
        y=h//2+int(down)
        label=self.create_text(w//2+(12 if self.icon else 0),y,text=self.text,font=self.button_font,fill=ink)
        if self.icon:
            x=self.bbox(label)[0]-14
            bitmap(self,'icon',symbol(self.icon,ic,16 if h<=40 else 18),x,y)
        self.configure(cursor='' if disabled else 'hand2')


class GlassMetric(tk.Canvas):
    _theme_custom=True
    def apply_theme(self):
        self.configure(bg=color(BG))
        self.draw()

    def __init__(self, parent, label, variable):
        super().__init__(parent, bg=color(BG), height=84, width=120, highlightthickness=0)
        self.label, self.variable = label, variable
        variable.trace_add('write', lambda *args: self.draw())
        self.bind('<Configure>', lambda e: self.draw())

    def draw(self):
        self.delete('all')
        w = max(120, self.winfo_width())
        rounded(self,3,2,w-3,78,16,fill=color('#ffffff'),outline=color('#e1e6e2'))
        symbols={'播放量':('play','#216BE1'),'点赞':('heart','#CD3762'),'评论':('comment','#8855C8'),'分享':('share','#098274')}
        if self.label in symbols:
            name,ink=symbols[self.label]
            if color('#ffffff')!='#FFFFFF':ink=blend(ink,'#ffffff',.44)
            bitmap(self,'metric-icon',symbol(name,ink,15),w-27,24)
        self.create_text(18, 23, text=self.label, anchor='w', fill=color('#7a8992'), font=('PingFang SC', 10))
        value=self.variable.get()
        size=min(18,int((w-32)/max(1,len(value))/.78))
        self.create_text(18,52,text=value,anchor='w',fill=color('#202d25'),font=('PingFang SC',size,'bold'))


class GlassSurface(tk.Canvas):
    _theme_custom=True
    def apply_theme(self):
        self.configure(bg=color(BG))
        self.redraw(SimpleNamespace(width=max(1,self.winfo_width()),height=max(1,self.winfo_height())))

    def __init__(self, parent, height=80, fill='#ffffff'):
        super().__init__(parent, bg=color(BG), height=height, highlightthickness=0)
        self.surface_fill = fill
        self.embedded = None
        self.bind('<Configure>', self.redraw)

    def embed(self, widget):
        self.embedded = self.create_window(12, 8, window=widget, anchor='nw')

    def redraw(self, event):
        self.delete('surface')
        rounded(self,3,2,event.width-3,event.height-6,18,fill=color(self.surface_fill),outline=color('#e1e6e2'),tags='surface')
        self.tag_lower('surface')
        if not hasattr(self,'item_colors'):self.item_colors={}
        for item in self.find_all():
            if 'surface' in self.gettags(item) or self.type(item)!='text':continue
            if item not in self.item_colors:self.item_colors[item]=self.itemcget(item,'fill')
            self.itemconfigure(item,fill=color(self.item_colors[item]))
        if self.embedded:
            self.itemconfigure(self.embedded, width=max(1,event.width-24), height=max(1,event.height-18))
