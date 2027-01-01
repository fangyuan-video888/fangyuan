"""Shared high-DPI drawing primitives for the Tk controls. All measurements are logical pixels."""
from functools import lru_cache
import math
from PIL import Image, ImageDraw, ImageFilter, ImageTk, ImageColor

S = 3


def mix(a, b, fraction):
    return '#' + ''.join(f'{round(x+(y-x)*fraction):02x}'
                        for x, y in zip(ImageColor.getrgb(a), ImageColor.getrgb(b)))


def bitmap(canvas, slot, image, x, y):
    cache = getattr(canvas, '_bitmaps', None)
    if cache is None:
        cache = canvas._bitmaps = {}
    if slot not in cache or cache[slot][0] is not image:
        cache[slot] = (image, ImageTk.PhotoImage(image, master=canvas))
    return canvas.create_image(x, y, image=cache[slot][1])


def _sail(lake):
    w,h = lake.size
    d = ImageDraw.Draw(lake, 'RGBA')
    def pt(x,y):
        return w+round(x*S), h+round(y*S)
    def poly(coords, ink):
        d.polygon([pt(*p) for p in coords],fill=ink)
    poly([(-90,0),(-60,-11),(-53,-9),(-35,-18),(-29,-15),(-9,-28),(0,-24),(0,0)],(164,231,255,54))
    poly([(-61,0),(-39,-8),(-30,-7),(-13,-13),(0,-21),(0,0)],(132,232,255,62))
    poly([(-90,0),(-74,-5),(-63,-4),(-45,-10),(-26,-3),(0,-12),(0,0)],(13,78,204,78))
    poly([(-30,-22),(-30,-10),(-38,-10)],(255,255,255,209))
    poly([(-28.5,-19),(-28.5,-10),(-22,-10)],(225,251,255,232))
    poly([(-40,-8.5),(-21,-8.5),(-24,-6),(-37,-6)],(244,254,255,224))
    for x,y in [(-50,-23),(-42,-27)]:
        d.line([pt(x-3,y-1),pt(x,y+.5),pt(x+3,y-1.5)],fill=(245,255,255,182),width=S)


@lru_cache(maxsize=160)
def shape(w,h,r,top,bottom=None,edge=None,shadow=None,ring=None,sail=False,inset=3):
    """Rounded control with independent edge, ambient shadow and keyboard highlight."""
    w,h=int(w),int(h)
    if min(w,h) <= 2*inset:
        return Image.new('RGBA',(max(1,w),max(1,h)))
    W,H=w*S,h*S
    bg=Image.new('RGBA',(W,H))
    margin=inset*S
    X,Y=W-2*margin,H-2*margin
    rad=min(round(r*S),X//2,Y//2)
    mask=Image.new('L',(X,Y))
    ImageDraw.Draw(mask).rounded_rectangle((0,0,X-1,Y-1),rad,fill=255)
    if shadow:
        layer=Image.new('RGBA',(W,H))
        layer.paste((*ImageColor.getrgb(shadow),63 if sail else 40),(margin+S,margin+S*2,W-margin+S,H-margin+S*2),mask)
        bg=layer.filter(ImageFilter.GaussianBlur(1.7*S))
    if top:
        if bottom and bottom!=top:
            ramp=Image.new('RGB',(2,1) if sail else (1,2))
            ramp.putdata([ImageColor.getrgb(top),ImageColor.getrgb(bottom)])
            surface=ramp.resize((X,Y),Image.Resampling.BILINEAR)
        else:
            surface=Image.new('RGB',(X,Y),top)
        if sail:_sail(surface)
        if edge:
            ImageDraw.Draw(surface).rounded_rectangle((0,0,X-1,Y-1),rad,outline=edge,width=S)
        bg.paste(surface,(margin,margin),mask)
    if ring:
        ImageDraw.Draw(bg).rounded_rectangle((0,0,W-1,H-1),rad+margin,outline=ring,width=2*S)
    return bg.resize((w,h),Image.Resampling.LANCZOS)


@lru_cache(maxsize=160)
def symbol(name,ink,size=18):
    """Stroke icons on a shared 24 unit grid. No dependency on Windows icon fonts."""
    scale=5
    im=Image.new('RGBA',(24*scale,24*scale))
    d=ImageDraw.Draw(im)
    def p(*v):return tuple(round(x*scale) for x in v)
    def line(*coords,width=2):
        points=[p(x,y) for x,y in zip(coords[::2],coords[1::2])]
        d.line(points,fill=ink,width=round(width*scale),joint='curve')
        a=width*scale/2-.3
        for x,y in points:
            d.ellipse((x-a,y-a,x+a,y+a),fill=ink)
    def rect(x,y,w,h,r=2):
        d.rounded_rectangle(p(x,y,x+w,y+h),r*scale,outline=ink,width=2*scale)
    def dot(x,y,r,fill=ink):d.ellipse(p(x-r,y-r,x+r,y+r),fill=fill)
    if name=='home':
        line(12,3,12,15);line(7,10,12,15,17,10)
        line(3,15,3,18,5,20,19,20,21,18,21,15)
    elif name=='batch':
        line(2,7,12,2.3,22,7,12,11.7,2,7)
        line(2,12,12,16.7,22,12);line(2,17,12,21.7,22,17)
    elif name=='settings':
        for x,y in [(8,6),(16,12),(10,18)]:
            line(3,y,x-2.5,y);line(x+2.5,y,21,y)
            d.ellipse(p(x-2.6,y-2.6,x+2.6,y+2.6),outline=ink,width=9)
    elif name=='log':
        rect(3,2,18,20,4);line(7,7,16,7);line(7,12,16,12);line(7,17,12,17)
    elif name in ('about','help'):
        d.ellipse(p(1.5,1.5,22.5,22.5),outline=ink,width=10)
        if name=='about':
            dot(12,7.5,1.3);line(10.5,11,12,11,12,17);line(10.5,17,13.5,17)
        else:
            d.arc(p(8,6,16,13),180,440,fill=ink,width=10);line(12,12,12,13.5);dot(12,17,1.25)
    elif name=='support':
        pts=[]
        for i in range(110):
            t=2*math.pi*i/110
            pts.append(p(12+10.3*math.sin(t)**3,11-(13*math.cos(t)-5*math.cos(2*t)-2*math.cos(3*t)-math.cos(4*t))*.60))
        d.polygon(pts,fill=ink)
    elif name=='sun':
        dot(12,12,5.3)
        for i in range(8):
            c=math.cos(math.pi*i/4);s=math.sin(math.pi*i/4)
            line(12+8*c,12+8*s,12+10*c,12+10*s)
    elif name=='moon':
        dot(11,13,9.3);dot(15.7,8.8,8.6,(0,0,0,0))
        line(17,3,17,8,width=1.6);line(14.5,5.5,19.5,5.5,width=1.6)
    elif name=='play':
        d.polygon([p(6,3),p(21,12),p(6,21)],fill=ink)
    elif name=='video':
        rect(1,5,15,14,3);line(15.5,10,21.5,6.5,21.5,17.5,15.5,14)
    elif name=='audio':
        line(8,17,8,6,20,3,20,14);dot(5.5,17.5,3.3);dot(17.5,14.5,3.3)
    elif name=='heart':
        pts=[]
        for i in range(120):
            t=2*math.pi*i/120
            x=16*math.sin(t)**3
            y=-(13*math.cos(t)-5*math.cos(2*t)-2*math.cos(3*t)-math.cos(4*t))
            pts.append(p(12+x*.66,12+y*.66))
        d.polygon(pts,fill=ink)
    elif name=='comment':
        d.rounded_rectangle(p(2,3,22,17),4*scale,outline=ink,width=2*scale)
        line(7,20,8.5,17,width=2);line(8,8,16,8,width=1.4);line(8,12,14,12,width=1.4)
    elif name=='share':
        line(13,5,21,12,13,19);line(21,12,4,12,width=2);line(4,12,4,20,21,20,width=2)
    elif name=='paste':
        rect(4,4,16,18,3);rect(8,1.5,8,5);line(8.5,11,15.5,11);line(8.5,15,13,15)
    elif name=='folder':
        line(2,7,2,5,3.5,3.5,9,3.5,11.5,6,20,6,22,8,22,18,20,20,4,20,2,18,2,7)
        line(3,9,21,9)
    elif name=='add':
        line(4,12,20,12);line(12,4,12,20)
    elif name in ('remove','stop'):
        if name=='stop':d.rounded_rectangle(p(4,4,20,20),10,fill=ink)
        else:
            line(5,5,19,19);line(19,5,5,19)
    elif name=='trash':
        line(3,6,21,6);line(9,3,15,3);line(5,6,6.5,20,17.5,20,19,6)
        line(10,10,10,16,width=1.6);line(14,10,14,16,width=1.6)
    elif name in ('import','export'):
        line(3,15,3,20,21,20,21,15)
        line(12,3,12,15)
        if name=='export':line(7,8,12,3,17,8)
        else:line(7,10,12,15,17,10)
    elif name=='retry':
        d.arc(p(2,2,22,22),202,522,fill=ink,width=10)
        line(3,3,3,9,9,9)
    elif name=='copy':
        rect(8,8,14,14,3);line(4,16,2.5,15,2.5,5,5,2.5,15,2.5,16,4)
    elif name=='link':
        line(5,19,19,5);line(6,5,19,5,19,18)
    elif name=='back':
        line(20,12,4,12);line(11,5,4,12,11,19)
    elif name=='search':
        d.ellipse(p(2,2,17,17),outline=ink,width=10);line(15,15,21,21)
    elif name=='photo':
        rect(2,3,20,18,3);dot(8,9,2);line(4,18,9,14,12,16,17,11,21,15)
    elif name=='down':line(5,9,12,16,19,9)
    elif name=='next':line(9,5,16,12,9,19)
    else:raise ValueError('Unknown control symbol: '+name)
    return im.resize((size,size),Image.Resampling.LANCZOS)


def focused(widget):
    return widget.focus_get() is widget and not getattr(widget,'_pointer_focus',False)


def track_focus(widget,redraw):
    def keyboard(event):
        if not getattr(widget,'_entering_by_pointer',False):
            widget._pointer_focus=False
        redraw()
    def key(event):
        widget._pointer_focus=False
        redraw()
    widget.bind('<FocusIn>',keyboard,add='+')
    widget.bind('<FocusOut>',lambda e:redraw(),add='+')
    widget.bind('<KeyPress>',key,add='+')


def pointer_focus(widget):
    widget._entering_by_pointer=True
    widget._pointer_focus=True
    widget.focus_set()
    widget.after_idle(lambda:setattr(widget,'_entering_by_pointer',False))

