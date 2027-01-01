"""In-app author support page; the original QR image is never modified."""
import os,shutil,math
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from PIL import Image,ImageTk
from glass_ui import GlassButton,rounded,blend
from ui_theme import color
from platform_utils import open_path

class RoundedPoster(tk.Canvas):
    """Clip only the on-screen poster corners; keep the original QR file intact."""
    _theme_custom=True
    def __init__(self,parent,photo):
        self.photo=photo
        super().__init__(parent,width=photo.width()+20,height=photo.height()+16,highlightthickness=0,bd=0)
        self.apply_theme()
    def apply_theme(self):
        bg=color('#f2f3f5');self.configure(bg=bg);self.delete('all')
        left,top=10,4;right=left+self.photo.width();bottom=top+self.photo.height();radius=28
        for offset,amount in ((7,.04),(5,.05),(3,.06)):
            rounded(self,left-1,top+offset,right+1,bottom+offset,radius+1,fill=blend(bg,'#24383e',amount),outline='')
        self.create_image(left,top,image=self.photo,anchor='nw')
        corners=[
            ([(left,top)],left+radius,top+radius,270,180),
            ([(right,top)],right-radius,top+radius,360,270),
            ([(right,bottom)],right-radius,bottom-radius,90,0),
            ([(left,bottom)],left+radius,bottom-radius,180,90),
        ]
        for points,cx,cy,start,end in corners:
            for i in range(33):
                angle=math.radians(start+(end-start)*i/32)
                points.append((cx+radius*math.cos(angle),cy+radius*math.sin(angle)))
            self.create_polygon(*[value for point in points for value in point],fill=bg,outline=bg)

def build_support(a,parent):
    header=ttk.Frame(parent);header.pack(fill='x',pady=(0,2))
    GlassButton(header,'返回首页',lambda:a.show_page('home'),icon='back').pack(side='left')
    ttk.Label(parent,text='谢谢你的支持',font=('PingFang SC',22,'bold')).pack(pady=(0,1))
    ttk.Label(parent,text='如果方源视频助手帮到了你，欢迎请作者喝杯咖啡。',foreground='#697d72').pack(pady=(0,8))
    image_path=a.asset_dir/'author-support.jpg'
    with Image.open(image_path) as original:
        display=original.copy();display.thumbnail((326,326),Image.Resampling.LANCZOS)
        a.support_photo=ImageTk.PhotoImage(display)
    a.support_image=RoundedPoster(parent,a.support_photo)
    a.support_image.pack(pady=5)
    ttk.Label(parent,text='使用手机微信扫描赞赏码 · 自愿支持，金额随心',foreground='#697d72',font=('PingFang SC',10)).pack(pady=(2,3))
    row=ttk.Frame(parent);row.pack()
    def original():
        try:open_path(image_path)
        except OSError as exc:messagebox.showerror('查看原图',str(exc),parent=a.root)
    def save():
        target=filedialog.asksaveasfilename(parent=a.root,title='保存作者赞赏码',initialfile='soong的赞赏码.jpg',defaultextension='.jpg',filetypes=[('JPEG 图片','*.jpg')])
        if target:
            try:shutil.copyfile(image_path,target)
            except OSError as exc:messagebox.showerror('保存赞赏码',str(exc),parent=a.root)
            else:a.status.set('赞赏码已保存，感谢你的支持。')
    GlassButton(row,'查看原图',original,icon='photo').pack(side='left',padx=6)
    GlassButton(row,'保存赞赏码',save,icon='home',accent=True).pack(side='left',padx=6)
    ttk.Label(parent,text='赞赏不会影响软件功能，也不解锁额外权限。',font=('PingFang SC',9),foreground='#7d8c83').pack(pady=3)
