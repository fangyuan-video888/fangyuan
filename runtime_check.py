"""Packaging smoke check. Runs without logging credentials; reports never go inside the .app bundle."""
import json
import os
import sys
import traceback
from pathlib import Path


def report_dir():
    value = os.environ.get('FANGYUAN_CHECK_DIR')
    if value:
        path = Path(value)
    else:
        from platform_utils import cache_dir
        path = cache_dir() / 'check'
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_report(name, report):
    (report_dir() / name).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')


def check_douyin():
    import threading
    from api_parser import extract_api
    from browser_parser import extract_browser
    report={}
    url=sys.argv[2]
    for name,run in [('API1',lambda:extract_api(url,threading.Event(),None,'API1')),('browser',lambda:extract_browser(url,threading.Event(),lambda _:None,hidden=True))]:
        try:
            info=run()
            report[name]={'ok':True,'id':info.get('id'),'formats':len(info.get('formats',[]))}
        except Exception:
            report[name]={'ok':False,'traceback':traceback.format_exc()}
    write_report('douyin-check.json', report)
    return 0 if all(row['ok'] for row in report.values()) else 1


def check_runtime():
    report={'ok':False}
    try:
        import ssl
        ssl.create_default_context()
        import yt_dlp
        from bilibili_parser import bilibili_options
        from pipixia_parser import is_pipixia
        from updater import VERSION,DISPLAY_VERSION,update_url
        from platform_utils import assets_dir,tools_dir
        assets=assets_dir()
        tools=tools_dir()
        changelog=(assets/'changelog.txt').read_text(encoding='utf-8-sig')
        first_entry=next(line.strip() for line in changelog.splitlines() if line.strip() and not line.startswith('方源视频助手'))
        assert first_entry.split()[0] == DISPLAY_VERSION, '程序内更新日志与当前版本不一致'
        assert 'update-mac.json' in update_url(), '更新清单地址不是 macOS 专用清单'
        options={'quiet':True,'allowed_extractors':['youtube.*','tiktok.*','douyin','bilibili.*','generic','end']}
        with yt_dlp.YoutubeDL(options) as ydl:
            names=['Youtube','YoutubeYtBe','TikTok','Douyin','BiliBili','Generic']
            for name in names:ydl.get_info_extractor(name)
        import websocket
        from yt_dlp_ejs import yt
        from curl_cffi import requests
        # macOS build: only ffmpeg (video merge + MP3 extraction) and QuickJS (yt-dlp JS runtime).
        for tool in ('ffmpeg','qjs'):
            path=tools/tool
            assert path.is_file() and os.access(path,os.X_OK), f'缺少可执行文件 {path}'
        assert not (tools/'whisper').exists() and not (tools/'models').exists(), 'macOS 版不应包含语音识别组件'
        assert (assets/'app.icns').is_file(), '缺少应用图标 app.icns'
        for name in ('app.png','mark.png','gpt.png','author-support.jpg','cookie_help.txt','changelog.txt','update_config.json'):
            assert (assets/name).is_file(), f'缺少资源 {name}'
        import media_bundle
        assert hasattr(media_bundle,'extract_audio') and not hasattr(media_bundle,'export_companions')
        assert is_pipixia('https://h5.pipix.com/s/test/')
        import app
        app.App.check_updates_silently=lambda self:None
        desktop=app.App()
        desktop.root.withdraw()
        desktop.root.update_idletasks()
        assert DISPLAY_VERSION in desktop.root.title()
        from dashboard_ui import paste
        assert desktop.pages['home'].winfo_exists()
        assert len(desktop.layouts)==2
        assert desktop.download_btn.text=='下载视频', desktop.download_btn.text
        assert [b.text for b in desktop.companion_buttons]==['下载音频']
        desktop.support_btn.command()
        desktop.root.update_idletasks()
        assert desktop.current_page=='support' and desktop.support_image.winfo_exists()
        assert (assets/'author-support.jpg').is_file()
        desktop.show_page('home')
        desktop.open_batch()
        if not desktop.batch_dialog.embedded:
            desktop.batch_dialog.window.withdraw()
        desktop.root.update_idletasks()
        assert desktop.batch_dialog.start_btn.text=='仅下载视频'
        assert desktop.batch_dialog.bundle_btn.text=='下载音频'
        desktop.show_cookie_help()
        for child in desktop.root.winfo_children():
            if child.winfo_class()=='Toplevel':child.withdraw()
        desktop.root.update_idletasks()
        assert app.share_url('https://weixin.qq.com/sph/test')=='https://weixin.qq.com/sph/test'
        assert app.share_url('https://novelquickapp.com/s/test')=='https://novelquickapp.com/s/test'
        assert (assets/'cookie_help.txt').is_file()
        for mode in ['dark','light']:
            desktop.theme_manager.set(mode,save=False)
            desktop.root.update_idletasks()
            from ui_theme import PALETTES
            assert str(desktop.status_label.cget('foreground'))==PALETTES[mode]['muted']
            assert desktop.recent.cget('bg')==PALETTES[mode]['bg']
            assert len(desktop.landscape.images)==2
            from control_art import shape,symbol
            assert all(symbol(key,'#234567').getbbox() for key in desktop.nav_buttons)
            assert all(symbol(key,'#234567').getbbox() for key in ('play','heart','comment','share'))
            assert shape(182,51,14,'#1B5ADE','#236BCE',sail=True).getbbox()
            assert desktop.input.cget('bg') == PALETTES[mode]['surface']
        desktop.root.destroy()
        report={'ok':True,'version':DISPLAY_VERSION,'update_version':VERSION,'extractors':names}
    except Exception:
        report['error']=traceback.format_exc()
    write_report('runtime-check.json', report)
    return 0 if report['ok'] else 1


def check_audio():
    """Validate standalone MP3 export with the bundled ffmpeg: --check-audio <source.mp4> <silent.mp4> <outdir>."""
    report={'ok':False}
    try:
        assert len(sys.argv)==5
        import hashlib,shutil,threading
        from media_bundle import extract_audio,run_process
        from platform_utils import ffmpeg_exe
        source=Path(sys.argv[2]);silent=Path(sys.argv[3]);folder=Path(sys.argv[4]);folder.mkdir(parents=True,exist_ok=True)
        cancel=threading.Event()
        def sha256(path):
            with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
        video=folder/'视频.mp4';shutil.copy2(source,video);before=sha256(video)
        mp3=extract_audio(video,folder/'音轨.mp3',cancel,lambda text:None)
        assert mp3.is_file() and mp3.stat().st_size>0
        assert sha256(video)==before, '导出音频不应修改原视频'
        assert not list(folder.glob('*.partial.*'))
        run_process([ffmpeg_exe(),'-nostdin','-v','error','-i',str(mp3),'-f','null','-'],cancel)
        # A silent video must produce a clear error instead of an empty file.
        silent_copy=folder/'静音.mp4';shutil.copy2(silent,silent_copy)
        try:
            extract_audio(silent_copy,folder/'静音.mp3',cancel,lambda text:None)
        except ValueError as exc:
            assert '没有音轨' in str(exc), str(exc)
        else:
            raise AssertionError('静音视频不应导出音频')
        assert not (folder/'静音.mp3').exists()
        report={'ok':True,'mp3_bytes':mp3.stat().st_size,'video_unchanged':True,'mp3_decodes':True,'silent_video_rejected':True}
    except Exception:report['error']=traceback.format_exc()
    write_report('audio-check.json', report)
    return 0 if report['ok'] else 1


def check_screenshots():
    """Capture real screenshots of the packaged app on macOS: --check-screenshots <outdir>.
    The window is hidden between two full-screen captures; the pixels that changed locate
    the real window (title bar included), which is then cropped out and saved as PNG."""
    report={'ok':False,'shots':[]}
    scratch=None;root=None
    try:
        assert sys.platform=='darwin', '界面截图只能在 macOS 上运行'
        assert len(sys.argv)==3, '用法：--check-screenshots <输出目录>'
        import shutil,subprocess,tempfile,time
        import tkinter as tk
        outdir=Path(sys.argv[2]);outdir.mkdir(parents=True,exist_ok=True)
        import app
        app.App.check_updates_silently=lambda self:None
        desktop=app.App()
        root=desktop.root
        sw,sh=root.winfo_screenwidth(),root.winfo_screenheight()
        report['screen']=[sw,sh]
        scratch=Path(tempfile.mkdtemp(prefix='fangyuan-shot-'))
        def settle(seconds):
            end=time.time()+seconds
            while time.time()<end:
                root.update()
                time.sleep(0.05)
            root.update_idletasks();root.update()
        def float_window(win):
            win.deiconify();win.lift()
            try:win.attributes('-topmost',True)
            except tk.TclError:pass
        float_window(root);settle(0.8)
        width,height=root.winfo_width(),root.winfo_height()
        root.geometry('+%d+%d'%(max(0,(sw-width)//2),max(0,(sh-height)//2-24)))
        settle(0.5)
        subprocess.run(['/usr/bin/caffeinate','-u','-t','1'],check=False)
        def capture(name):
            target=scratch/name
            if target.exists():target.unlink()
            proc=subprocess.run(['/usr/sbin/screencapture','-x','-t','png',str(target)],capture_output=True,text=True)
            assert proc.returncode==0 and target.is_file(), f'screencapture 失败：{(proc.stderr or "").strip()[:300]}'
            return tk.PhotoImage(file=str(target))
        def different(a,b):
            if isinstance(a,str) or isinstance(b,str):return str(a).lower()!=str(b).lower()
            return max(abs(int(a[i])-int(b[i])) for i in range(3))>10
        def shoot(name,window=None):
            win=window or root
            settle(0.7)
            shown=capture('shown.png')
            x,y=win.winfo_rootx(),win.winfo_rooty()
            cw,ch=win.winfo_width(),win.winfo_height()
            assert cw>200 and ch>150, f'窗口尺寸异常（{name}）：{cw}x{ch}'
            win.withdraw();settle(0.7)
            hidden=capture('hidden.png')
            float_window(win);settle(0.7)
            assert (shown.width(),shown.height())==(hidden.width(),hidden.height()), '两次截屏尺寸不一致（屏幕休眠或分辨率变化）'
            scale=shown.width()/float(sw)
            # Pixels that changed while the window was hidden mark the real window area on screen.
            lx0=max(0,int((x-90)*scale));ly0=max(0,int((y-110)*scale))
            lx1=min(shown.width(),int((x+cw+90)*scale));ly1=min(shown.height(),int((y+ch+110)*scale))
            step=max(1,min(lx1-lx0,ly1-ly0)//240)
            tw=max(1,(lx1-lx0)//step);th=max(1,(ly1-ly0)//step)
            def thumb(img):
                out=tk.PhotoImage(width=tw,height=th)
                out.tk.call(out,'copy',img,'-from',lx0,ly0,lx1,ly1,'-subsample',step,step,'-to',0,0)
                return out
            before,after=thumb(shown),thumb(hidden)
            total=changed=0
            fx0=fy0=10**9;fx1=fy1=-1
            for yy in range(th):
                for xx in range(tw):
                    total+=1
                    if different(before.get(xx,yy),after.get(xx,yy)):
                        changed+=1
                        fx0=min(fx0,xx);fx1=max(fx1,xx)
                        fy0=min(fy0,yy);fy1=max(fy1,yy)
            ratio=changed/max(1,total)
            assert changed>0 and ratio>=0.10, f'截图里没看到应用窗口（{name}）：隐藏前后画面差异 {ratio:.3f}'
            pad=step/scale+4
            cx0=max(0,int((lx0+fx0*step)/scale-pad));cy0=max(0,int((ly0+fy0*step)/scale-pad))
            cx1=min(sw,int((lx0+(fx1+1)*step)/scale+pad+1));cy1=min(sh,int((ly0+(fy1+1)*step)/scale+pad+1))
            dx0=int(cx0*scale);dy0=int(cy0*scale);dx1=min(shown.width(),int(cx1*scale));dy1=min(shown.height(),int(cy1*scale))
            image=tk.PhotoImage(width=dx1-dx0,height=dy1-dy0)
            image.tk.call(image,'copy',shown,'-from',dx0,dy0,dx1,dy1,'-to',0,0)
            target=outdir/(name+'.png')
            image.write(str(target),format='png')
            entry={'name':name,'file':target.name,'width':image.width(),'height':image.height(),'bytes':target.stat().st_size,'visible_diff':round(ratio,3)}
            report['shots'].append(entry)
            print('screenshot',name,image.width(),'x',image.height(),target.stat().st_size,'bytes','diff',round(ratio,3))
        def center_dialog(win):
            win.update_idletasks()
            dw,dh=win.winfo_width(),win.winfo_height()
            rx,ry=root.winfo_rootx(),root.winfo_rooty()
            rw,rh=root.winfo_width(),root.winfo_height()
            win.geometry('+%d+%d'%(max(0,rx+(rw-dw)//2),max(0,ry+(rh-dh)//2)))
        for mode in ('light','dark'):
            desktop.theme_manager.set(mode,save=False)
            desktop.show_page('home')
            shoot('home-'+mode)
            desktop.show_page('settings')
            shoot('settings-'+mode)
            desktop.open_batch()
            shoot('batch-'+mode)
            desktop.batch_dialog.close()
            desktop.support_btn.command()
            shoot('support-'+mode)
            desktop.show_page('home');settle(0.4)
            before=set(root.winfo_children())
            desktop.show_cookie_help()
            added=[w for w in root.winfo_children() if w not in before and w.winfo_class()=='Toplevel']
            assert added, 'Cookie 获取说明窗口没有打开'
            center_dialog(added[0]);float_window(added[0])
            shoot('cookie-help-'+mode,added[0])
            added[0].destroy();settle(0.3)
            before=set(root.winfo_children())
            desktop.show_changelog()
            added=[w for w in root.winfo_children() if w not in before and w.winfo_class()=='Toplevel']
            assert added, '更新日志窗口没有打开'
            center_dialog(added[0]);float_window(added[0])
            shoot('changelog-'+mode,added[0])
            added[0].destroy();settle(0.3)
        report['ok']=len(report['shots'])==12
        if not report['ok']:report['error']=f'截图数量不足：{len(report["shots"])}/12'
    except Exception:
        report['error']=traceback.format_exc()
    finally:
        if root is not None:
            try:root.destroy()
            except Exception:pass
        if scratch is not None:
            import shutil
            shutil.rmtree(scratch,ignore_errors=True)
    write_report('screenshots.json',report)
    return 0 if report['ok'] else 1
