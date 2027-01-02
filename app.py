import os
import re
import sys
if __name__ == '__main__' and sys.argv[1:] == ['--check-runtime']:
    from runtime_check import check_runtime
    sys.exit(check_runtime())
if __name__ == '__main__' and sys.argv[1:2] == ['--check-douyin']:
    from runtime_check import check_douyin
    sys.exit(check_douyin())
if __name__ == '__main__' and sys.argv[1:2] == ['--check-audio']:
    from runtime_check import check_audio
    sys.exit(check_audio())
if __name__ == '__main__' and sys.argv[1:2] == ['--check-screenshots']:
    from runtime_check import check_screenshots
    sys.exit(check_screenshots())
import json
import queue
import shutil
import hashlib
import time
import threading
import ctypes
import webbrowser
from pathlib import Path
from urllib.parse import urlparse
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import yt_dlp
from browser_parser import extract_browser
from api_parser import extract_api, supplement_stats
from glass_ui import GlassButton, GlassMetric, GlassSurface
from youtube_parser import youtube_options, youtube_format
from updater import DISPLAY_VERSION as VERSION, check_update, download_update, install_update
from update_ui import UpdateDialog
from kuaishou_parser import is_kuaishou, extract_kuaishou
from batch_ui import BatchDialog
from pipixia_parser import is_pipixia, extract_pipixia
from wechat_parser import is_wechat, extract_wechat
from hongguo_parser import is_hongguo, extract_hongguo
from bilibili_parser import is_bilibili, bilibili_options, bilibili_format, normalize_bilibili
from text_menu import attach_text_menu
from ui_theme import ThemeManager
from dashboard_ui import build as build_dashboard
from media_bundle import video_folder, video_name, extract_audio
from platform_utils import (IS_MAC, IS_WIN, cache_dir, data_dir, default_download_dir,
                            no_window_kwargs, open_path, reveal_file, tools_dir)

FONT = 'PingFang SC'
SHORTCUT = '⌘' if IS_MAC else 'Ctrl'

if IS_WIN:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def share_url(text):
    text = text.replace(r"\:", ":")
    for candidate in re.findall(r'https?://[^\s<>"\u3000\u4e00-\u9fff。，；！、）]+', text):
        candidate = candidate.rstrip('。，；！、）)]}')
        host = (urlparse(candidate).hostname or '').lower()
        if host == 'douyin.com' or host.endswith('.douyin.com') or host == 'iesdouyin.com' or host.endswith('.iesdouyin.com'):
            return candidate
        if host in ('youtu.be', 'youtube.com') or host.endswith('.youtube.com'):
            return candidate
        if is_kuaishou(candidate):
            return candidate
        if is_pipixia(candidate) or is_bilibili(candidate) or is_wechat(candidate) or is_hongguo(candidate):
            return candidate
        if host == 'tiktok.com' or host.endswith('.tiktok.com'):
            return candidate
    raise ValueError('请粘贴抖音、YouTube、TikTok、快手、皮皮虾、哔哩哔哩、视频号或红果链接，也可以粘贴分享文案。')


def batch_urls(text):
    text = text.replace(r"\:", ":")
    result = []
    for candidate in re.findall(r'https?://[^\s<>"\u3000\u4e00-\u9fff。，；！、）]+', text):
        try:
            url = share_url(candidate)
        except ValueError:
            continue
        if url not in result:
            result.append(url)
    return result


def batch_height(info, cap):
    if cap is None:
        return None
    heights = {f.get('height') for f in info.get('formats', [])
               if isinstance(f.get('height'), int) and f.get('url') and f.get('vcodec') != 'none'
               and (info.get('platform') in ('youtube','bilibili') or f.get('acodec') != 'none')}
    for height in sorted((h for h in heights if h <= cap), reverse=True):
        try:
            select_format(info, height)
            return height
        except ValueError:
            pass
    if not heights:
        return None
    raise ValueError(f'没有 {cap}p 或以下的可用画质，请改用最高可用。')


def is_youtube(url):
    host = (urlparse(url).hostname or '').lower()
    return host in ('youtu.be', 'youtube.com') or host.endswith('.youtube.com')


def is_tiktok(url):
    host = (urlparse(url).hostname or '').lower()
    return host == 'tiktok.com' or host.endswith('.tiktok.com')


def select_format(info, height=None):
    formats = info.get('formats') or [info]
    candidates = [f for f in formats if f.get('url') and f.get('vcodec') != 'none'
                  and (info.get('platform') in ('youtube','bilibili') or f.get('acodec') != 'none') and 'playwm' not in f['url'].lower()
                  and 'watermark' not in str(f.get('format_note', '')).lower()]
    if not candidates:
        raise ValueError('未找到可下载的无水印候选视频地址。')
    if height is not None:
        candidates = [f for f in candidates if f.get('height') == height]
        if not candidates:
            raise ValueError('所选清晰度不可用，请重新解析。')
    return max(candidates, key=lambda f: (f.get('height') or 0, f.get('tbr') or 0, f.get('fps') or 0))


class SavedResult(str):
    def __new__(cls, message, path):
        obj=str.__new__(cls,message)
        obj.path=Path(path).absolute()
        return obj


class App:
    def __init__(self):
        self.root = tk.Tk()
        if not IS_MAC:
            self.root.tk.call('tk', 'scaling', 1.25)
        self.root.title('方源视频助手 · '+VERSION+'  |  山湖版 Ⅱ')
        self.asset_dir = Path(getattr(sys, '_MEIPASS', Path(__file__).parent)) / 'assets'
        if not IS_MAC:
            try:
                self.root.iconbitmap(default=str(self.asset_dir / 'app.ico'))
                self.root.iconbitmap(str(self.asset_dir / 'app.ico'))
            except tk.TclError:
                pass
        self.root.geometry('1120x800')
        self.root.minsize(960, 660)
        self.root.configure(bg='#f2f3f5')
        self.events = queue.Queue()
        self.info = None
        self.batch_dialog = None
        self.busy = False
        self.pending_update = None
        self.update_dialog = None
        self.cancel = threading.Event()
        self.cookie_dir = data_dir()
        self.cookies = {}
        for platform in ('douyin', 'wechat', 'other'):
            try:
                path = (self.cookie_dir / (platform + '.path')).read_text(encoding='utf-8')
            except (OSError, UnicodeError):
                path = ''
            self.cookies[platform] = tk.StringVar(value=path)
        self.preferences = self.cookie_dir / 'downloads.json'
        try:
            prefs = json.loads(self.preferences.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            prefs = {}
        if not isinstance(prefs, dict):
            prefs = {}
        self.folder = tk.StringVar(value=prefs.get('folder') or str(default_download_dir()))
        # Two layouts: every work directly in the chosen folder, or one folder per work.
        layouts=('所有视频同文件夹','每个视频一个文件夹')
        self.layouts=layouts
        layout=prefs.get('layout')
        self.folder_layout=tk.StringVar(value=layout if layout in layouts else layouts[0])
        self.batch_limits=('最高可用','2160p','1440p','1080p','720p','540p')
        limit=prefs.get('batch_quality')
        self.batch_quality=tk.StringVar(value=limit if limit in self.batch_limits else self.batch_limits[0])
        self.active_shared_folder=True
        self.api_choice = tk.StringVar(value='API1')
        self.mode = tk.StringVar(value='API 优先 · 后台备用')
        self.quality = tk.StringVar(value='自动 · 最高可用')
        self.status = tk.StringVar(value='就绪')
        self.stats = tk.StringVar(value='播放量：—     点赞：—     评论：—     分享：—')
        self.metric_vars = [tk.StringVar(value='—') for _ in range(4)]
        self.play_source = tk.StringVar(value='等待解析数据')
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('.', background='#f2f3f5', foreground='#27302d', font=(FONT, 11))
        style.configure('TFrame', background='#f2f3f5')
        style.configure('Card.TFrame', background='#ffffff')
        style.configure('Card.TLabel', background='#ffffff', foreground='#78867d')
        style.configure('Metric.TLabel', background='#ffffff', foreground='#238553', font=(FONT, 20, 'bold'))
        style.configure('TLabel', background='#f2f3f5', foreground='#69786f')
        style.configure('TButton', padding=(13, 8), background='#ffffff', foreground='#31423a', borderwidth=1)
        style.map('TButton', background=[('active', '#eef3ef'), ('disabled', '#ffffff')], foreground=[('disabled', '#9ba59f')])
        style.configure('Accent.TButton', background='#07c160', foreground='#ffffff', font=(FONT, 11, 'bold'))
        style.map('Accent.TButton', background=[('active', '#06ad56'), ('disabled', '#dce8df')], foreground=[('disabled', '#97a29a')])
        style.configure('TEntry', fieldbackground='#ffffff', foreground='#27302d', insertcolor='#238553', padding=6)
        style.configure('TCombobox', fieldbackground='#ffffff', background='#eff2f3', foreground='#27302d', arrowcolor='#238553', padding=6)
        style.map('TCombobox', fieldbackground=[('readonly', '#ffffff')], foreground=[('readonly', '#27302d')])
        style.configure('Horizontal.TProgressbar', troughcolor='#ffffff', background='#07c160', bordercolor='#ffffff', thickness=5)
        self.root.option_add('*TCombobox*Listbox.background', '#ffffff')
        self.root.option_add('*TCombobox*Listbox.foreground', '#27302d')
        build_dashboard(self,VERSION)
        self.save_timer = None
        self.folder.trace_add('write', self.schedule_save)
        self.folder_layout.trace_add('write', self.schedule_save)
        self.batch_quality.trace_add('write',self.schedule_save)
        self.root.protocol('WM_DELETE_WINDOW', self.close_window)

    def schedule_save(self, *args):
        if self.save_timer:
            self.root.after_cancel(self.save_timer)
        self.save_timer = self.root.after(450, self.save_preferences)

    def save_preferences(self):
        self.save_timer = None
        prefs = {'folder':self.folder.get().strip(), 'layout':self.folder_layout.get(), 'batch_quality':self.batch_quality.get()}
        try:
            self.preferences.parent.mkdir(parents=True,exist_ok=True)
            temp = self.preferences.with_suffix(f'.{os.getpid()}.tmp')
            temp.write_text(json.dumps(prefs,ensure_ascii=False),encoding='utf-8')
            temp.replace(self.preferences)
        except OSError:
            self.status.set('无法保存目录偏好，请检查写入权限。')

    def close_window(self):
        if self.busy and not messagebox.askyesno('退出','任务还在运行，确定退出吗？'):
            return
        if self.save_timer:
            self.save_preferences()
        self.cancel.set()
        self.root.destroy()

    def refresh_input_hint(self):
        if not self.input.get('1.0', 'end-1c').strip() and self.root.focus_get() != self.input:
            self.input_hint.place(x=1, y=7)
        else:
            self.input_hint.place_forget()

    def check_updates(self):
        if self.busy:
            return
        self.status.set('正在检查在线更新…')
        def worker():
            try:
                self.events.put(('update_found', check_update()))
            except Exception as exc:
                self.events.put(('update_error', str(exc)))
        self.start(worker)

    def check_updates_silently(self):
        def worker():
            try:
                manifest = check_update()
                if manifest:
                    self.events.put(('update_notice', manifest))
            except Exception:
                pass
        threading.Thread(target=worker, daemon=True).start()

    def show_cookie_help(self):
        window=tk.Toplevel(self.root)
        window.title('Cookie 获取说明')
        window.geometry('760x620')
        bar=ttk.Frame(window,padding=12);bar.pack(fill='x')
        GlassButton(bar,text='打开元宝',icon='link',command=lambda:webbrowser.open('https://yuanbao.tencent.com/')).pack(side='left')
        extension_url = 'https://chromewebstore.google.com/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc'
        def copy_address():
            window.clipboard_clear()
            window.clipboard_append(extension_url)
            messagebox.showinfo('扩展地址', '地址已复制，可在 Edge 或 Chrome 地址栏粘贴打开。', parent=window)
        GlassButton(bar,text='打开导出扩展',icon='link',command=lambda:webbrowser.open(extension_url)).pack(side='left',padx=4)
        GlassButton(bar,text='商店搜索',icon='search',command=lambda:webbrowser.open('https://chromewebstore.google.com/search/cookies.txt')).pack(side='left',padx=4)
        GlassButton(bar,text='复制扩展地址',icon='copy',command=copy_address).pack(side='left',padx=4)
        frame=ttk.Frame(window,padding=12);frame.pack(fill='both',expand=True)
        text=tk.Text(frame,wrap='word',bg='#ffffff',fg='#27302d',font=(FONT,12),padx=12,pady=12)
        scrollbar=ttk.Scrollbar(frame,command=text.yview);scrollbar.pack(side='right',fill='y')
        text.configure(yscrollcommand=scrollbar.set);text.pack(fill='both',expand=True)
        text.insert('1.0',(self.asset_dir/'cookie_help.txt').read_text(encoding='utf-8'));text.configure(state='disabled')
        self.theme_manager.apply()

    def show_changelog(self):
        window = tk.Toplevel(self.root)
        window.title('方源视频助手 · 更新日志')
        window.geometry('700x460')
        text = tk.Text(window, wrap='word', bg='#f2f3f5', fg='#303b35', font=(FONT, 12), padx=18, pady=16)
        scrollbar = ttk.Scrollbar(window, command=text.yview)
        scrollbar.pack(side='right', fill='y')
        text.configure(yscrollcommand=scrollbar.set)
        text.pack(fill='both', expand=True)
        text.insert('1.0', (self.asset_dir / 'changelog.txt').read_text(encoding='utf-8'))
        text.configure(state='disabled')

    def begin_update(self, manifest):
        if self.busy:
            return False
        self.status.set('正在下载新版本…')
        def worker():
            try:
                staging = download_update(manifest, self.cancel, lambda percent, text: self.events.put(('progress', (percent, text))))
                self.events.put(('progress',(100,'正在验证新版能否正常启动…')))
                from updater import preflight
                preflight(staging,manifest)
                self.events.put(('update_ready', (staging, manifest)))
            except Exception as exc:
                self.events.put(('update_error', str(exc)))
        self.start(worker)
        return True

    def show_log(self):
        window = tk.Toplevel(self.root)
        window.title('解析日志')
        window.geometry('720x300')
        text = tk.Text(window, wrap='word', bg='#f2f3f5', fg='#303b35', font=(FONT, 11), padx=12, pady=12)
        text.pack(fill='both', expand=True)
        text.insert('1.0', self.log.get('1.0', 'end-1c') or '暂无错误或提示日志。')
        text.configure(state='disabled')

    def input_changed(self, event=None):
        if self.input.edit_modified():
            self.input.edit_modified(False)
            if not self.busy and self.title.get()!='等待视频信号…' and self.input.get('1.0','end-1c')!=getattr(self,'parsed_input',''):
                self.info=None
                self.title.set('等待视频信号…')
                self.author.set('')
                for button in [self.download_btn,*self.companion_buttons]:button.configure(state='disabled')
                self.status.set('链接已更改，请重新解析。')
            self.clear_state()
            self.refresh_input_hint()
            self.refresh_api_state()

    def refresh_api_state(self):
        try:
            url = share_url(self.input.get('1.0', 'end'))
            eligible = not (is_youtube(url) or is_tiktok(url) or is_kuaishou(url) or is_pipixia(url) or is_bilibili(url) or is_wechat(url) or is_hongguo(url))
        except ValueError:
            eligible = False
        eligible = eligible and self.mode.get() in ('API 优先 · 后台备用', '仅第三方 API') and not self.busy
        self.api_box.configure(state='readonly' if eligible else 'disabled')

    def open_membership(self):
        if not webbrowser.open('https://catfk.com/shop/song888', new=2):
            messagebox.showerror('打开链接失败', '请在浏览器打开：https://catfk.com/shop/song888')

    def choose_folder(self):
        value = filedialog.askdirectory(initialdir=self.folder.get() or str(Path.home()))
        if value:
            self.folder.set(value)

    def cookie_for(self, url):
        host = (urlparse(url).hostname or '').lower()
        if is_wechat(url):
            platform = 'wechat'
        elif host in ('douyin.com', 'iesdouyin.com') or host.endswith(('.douyin.com', '.iesdouyin.com')):
            platform = 'douyin'
        else:
            platform = 'other'
        return self.cookies[platform].get()

    def set_cookie(self, platform, value):
        try:
            self.cookie_dir.mkdir(parents=True, exist_ok=True)
            target = self.cookie_dir / (platform + '.path')
            if value:
                target.write_text(value, encoding='utf-8')
            else:
                target.unlink(missing_ok=True)
        except OSError as exc:
            messagebox.showerror('无法保存 Cookie 路径', str(exc))
            return
        self.cookies[platform].set(value)

    def choose_cookie(self, platform):
        value = filedialog.askopenfilename(filetypes=[('Netscape cookies', '*.txt'), ('所有文件', '*.*')])
        if value:
            self.set_cookie(platform, value)

    def open_folder(self):
        path = Path(self.folder.get()).expanduser()
        try:
            path.mkdir(parents=True, exist_ok=True)
            open_path(path)
        except OSError as exc:
            messagebox.showerror('打开目录失败', str(exc))

    def options(self, cookie):
        options = {'quiet': True, 'no_warnings': True, 'noplaylist': True, 'socket_timeout': 20,
                   'retries': 2, 'cachedir': str(cache_dir()),
                   'allowed_extractors':['youtube.*','tiktok.*','douyin','bilibili.*','generic','end']}
        if IS_WIN:
            options['windowsfilenames'] = True
        if cookie:
            if not Path(cookie).is_file():
                raise ValueError('Cookie 文件不存在。请选择 Netscape 格式的 cookies.txt。')
            # Load the supplied cookies without allowing yt-dlp to rewrite the source file.
            jar = yt_dlp.cookies.YoutubeDLCookieJar(cookie)
            jar.load(ignore_discard=True, ignore_expires=True)
            jar.filename = None
            options['_provided_cookiejar'] = jar
        return options

    def downloader(self, options):
        jar = options.pop('_provided_cookiejar', None)
        ydl = yt_dlp.YoutubeDL(options)
        if jar is not None:
            ydl.cookiejar = jar
        return ydl

    def start(self, worker):
        if self.busy:
            return
        self.busy = True
        self.clear_state()
        self.shortcut.pack_forget()
        self.stop_btn.pack(side='right',padx=8)
        self.stop_btn.configure(state='normal')
        self.input.configure(state='disabled')
        self.paste_btn.configure(state='disabled')
        self.api_box.configure(state='disabled')
        self.cancel.clear()
        self.parse_btn.configure(state='disabled')
        self.cookie_btn.configure(state='disabled')
        self.update_btn.configure(state='disabled')
        self.download_btn.configure(state='disabled')
        for button in getattr(self,'companion_buttons',[]):button.configure(state='disabled')
        self.progress['value'] = 0
        def run():
            try:
                worker()
            except Exception as exc:
                import traceback
                self.events.put(('log',traceback.format_exc()))
                error = str(exc).replace('ERROR: ', '')
                if 'cookie' in error.lower():
                    error += '\n视频平台可能要求最新 Cookie；可选择你自行导出的 Netscape 格式 Cookie 文件重试。'
                self.events.put(('error', error))
            finally:
                self.events.put(('done', None))
        threading.Thread(target=run, daemon=True).start()

    def extract_one(self, url, cookie, mode, api_choice, browser=True):
        if is_youtube(url):
            self.events.put(('status', '正在解析 YouTube 视频及清晰度…'))
            options = self.options(cookie)
            options.update(youtube_options())
            with self.downloader(options) as ydl:
                info = ydl.extract_info(url, download=False)
            info['platform'] = 'youtube'
            info['source_label'] = 'YouTube 本机解析'
            info['stats_source_label'] = '互动数据：YouTube；分享数通常未公开'
        elif is_bilibili(url):
            self.events.put(('status','正在解析哔哩哔哩视频和可用清晰度…'))
            options=self.options(cookie)
            options.update(bilibili_options())
            with self.downloader(options) as ydl:
                info=ydl.extract_info(normalize_bilibili(url),download=False)
            if not info or info.get('_type') in ('playlist','multi_video') or info.get('is_live'):
                raise ValueError('哔哩哔哩目前支持单个视频或具体分 P，请使用视频链接；不支持整个合集、番剧或直播。')
            info['platform']='bilibili'
            info['source_label']='哔哩哔哩本机解析'
            info['stats_source_label']='互动数据：哔哩哔哩；更高清晰度可能需要自己的登录 Cookie'
        elif is_hongguo(url):
            info=extract_hongguo(url,self.cancel,lambda message:self.events.put(('status',message)))
        elif is_wechat(url):
            info=extract_wechat(url,cookie,self.cancel,lambda message:self.events.put(('status',message)))
        elif is_pipixia(url):
            info=extract_pipixia(url,self.cancel,lambda message:self.events.put(('status',message)))
        elif is_kuaishou(url):
            info = extract_kuaishou(url, self.cancel, lambda message: self.events.put(('status', message)))
        elif is_tiktok(url):
            self.events.put(('status', '正在解析 TikTok 视频及互动数据…'))
            options = self.options(cookie)
            options.update({'ffmpeg_location': str(tools_dir()), 'cachedir': str(cache_dir() / 'TikTok')})
            try:
                with self.downloader(options) as ydl:
                    info = ydl.extract_info(url, download=False)
            except Exception as exc:
                raise ValueError('TikTok 解析失败：' + str(exc) + '\n请确认网络能访问 TikTok；如平台要求登录，可选择自己的 TikTok Cookie 文件重试。') from exc
            if not info or info.get('_type') in ('playlist', 'multi_video') or info.get('is_live'):
                raise ValueError('TikTok 目前支持单个视频，请使用视频链接，暂不支持主页、图集或直播。')
            info['platform'] = 'tiktok'
            info['source_label'] = 'TikTok 本机解析'
            info['stats_source_label'] = '互动数据：TikTok 返回数据；缺失项显示未提供'
        elif browser:
            callback = lambda message: self.events.put(('status', message))
            if mode in ('API 优先 · 后台备用', '仅第三方 API'):
                callback('正在调用 ' + api_choice + ' 接口，不打开浏览器…')
                try:
                    info = extract_api(url, self.cancel, callback, api=api_choice)
                except Exception as exc:
                    if mode == '仅第三方 API' or self.cancel.is_set():
                        raise
                    self.events.put(('log', 'API 连接失败（已自动重试），已切换备用浏览器：' + str(exc)[:200]))
                    info = extract_browser(url, self.cancel, callback, hidden=True)
                    info['source_label'] = '后台浏览器 · 备用解析成功'
                else:
                    missing = any(info.get(key) is None for key in ('like_count', 'comment_count', 'repost_count'))
                    if missing and info.get('media_type')!='gallery' and mode == 'API 优先 · 后台备用' and not self.cancel.is_set():
                        callback('API 解析成功，正在后台补充点赞、评论、分享数（最多 40 秒）…')
                        try:
                            extra = extract_browser(url, self.cancel, lambda message: callback('正在后台补充互动数据…'), hidden=True)
                            info = supplement_stats(info, extra)
                        except Exception as exc:
                            if self.cancel.is_set():
                                raise
                            self.events.put(('log', '视频解析成功，但互动数据补充失败：' + str(exc)[:180]))
                            info['stats_source_label'] = '互动补充未成功，缺失项显示未提供'
            else:
                info = extract_browser(url, self.cancel, callback, hidden=mode == '后台浏览器')
        else:
            if not cookie:
                raise ValueError('请选择 Netscape 格式 Cookie 文件，或点击“浏览器解析”。')
            with self.downloader(self.options(cookie)) as ydl:
                info = ydl.extract_info(url, download=False)
        if self.cancel.is_set():
            raise ValueError('已取消解析。')
        if not info or info.get('_type') in ('playlist', 'multi_video'):
            raise ValueError('请输入单个视频的分享链接。')
        return info, cookie if is_youtube(url) or is_tiktok(url) or is_bilibili(url) or not browser else ''

    def parse(self, browser=True):
        try:
            url = share_url(self.input.get('1.0', 'end'))
        except ValueError as exc:
            messagebox.showerror('链接错误', str(exc))
            return
        cookie = self.cookie_for(url)
        mode = self.mode.get()
        api_choice = self.api_choice.get()
        self.info = None
        self.parsed_input=self.input.get('1.0','end-1c')
        self.author.set('')
        self.download_btn.configure(text='下载视频')
        self.title.set('正在解析…')
        self.stats.set('播放量：—     点赞：—     评论：—     分享：—')
        for value in self.metric_vars:
            value.set('—')
        self.play_source.set('等待解析数据')
        self.quality_box.configure(values=['自动 · 最高可用'])
        self.quality.set('自动 · 最高可用')
        self.status.set('正在请求视频信息…')
        def worker():
            self.events.put(('info', self.extract_one(url, cookie, mode, api_choice, browser)))
        self.start(worker)

    def shared_layout(self):
        return self.folder_layout.get()==self.layouts[0]

    def _find_video(self, folder):
        found=[p for p in Path(folder).glob('视频.*') if p.suffix.lower() in ('.mp4','.mkv','.webm','.mov','.flv','.m4v')
               and not re.search(r'\.f[0-9]+\.',p.name) and p.is_file() and p.stat().st_size]
        return max(found,key=lambda p:p.stat().st_size) if found else None

    def download_one(self, info, cookie, height, folder, mode='video'):
        root=Path(folder).expanduser().resolve()
        root.mkdir(parents=True,exist_ok=True)
        if info.get('media_type')=='gallery':
            if mode=='audio':raise ValueError('这是图文作品，没有可下载的视频或音轨。')
            target=video_folder(root,info)
            from image_gallery import download_gallery
            message=download_gallery(info,target,self.cancel,lambda text:self.events.put(('status',text)))
            return SavedResult(message,target)
        shared=self.active_shared_folder
        prefix=video_name(info)
        if shared:
            if mode=='video':
                stem=prefix+' - 视频'
                for ext in ('.mp4','.webm','.mkv','.mov','.flv','.m4v'):
                    saved=root/(stem+ext)
                    if saved.is_file() and saved.stat().st_size:
                        return SavedResult('视频已存在：'+str(saved),saved)
                stage=root/('.fy-'+hashlib.sha256(stem.encode()).hexdigest()[:20])
                stage.mkdir(parents=True,exist_ok=True)
                try:
                    self.download_video(info,cookie,height,str(stage))
                    video=self._find_video(stage)
                    if not video:raise ValueError('视频没有下载完成，请重试。')
                    dest=root/(stem+video.suffix)
                    video.replace(dest)
                    return SavedResult('视频已保存：'+str(dest),dest)
                finally:
                    if not self.cancel.is_set():shutil.rmtree(stage,ignore_errors=True)
            # Standalone audio in the shared folder: temporary video, final MP3 only.
            dest=root/(prefix+' - 音频.mp3')
            if dest.is_file() and dest.stat().st_size:
                return SavedResult('音频已存在：'+str(dest),dest)
            return self._download_audio(info,cookie,height,root,root,dest)
        target=video_folder(root,info)
        if mode=='video':
            video=self._find_video(target)
            if video:
                return SavedResult('视频已存在：'+str(video),video)
            self.download_video(info,cookie,height,str(target))
            video=self._find_video(target)
            if not video:raise ValueError('视频没有下载完成，临时文件保留在 '+str(target))
            return SavedResult('视频已保存：'+str(video),video)
        dest=target/'音轨.mp3'
        if dest.is_file() and dest.stat().st_size:
            return SavedResult('音频已存在：'+str(dest),dest)
        return self._download_audio(info,cookie,height,root,target,dest)

    def _download_audio(self,info,cookie,height,stage_root,target_dir,dest):
        """Save an MP3 only. A video already in the work folder is reused; otherwise the
        temporary download is removed once the audio track has been extracted."""
        target_dir=Path(target_dir)
        reusable=self._find_video(target_dir) if target_dir!=Path(stage_root) else None
        if reusable:
            extract_audio(reusable,dest,self.cancel,lambda text:self.events.put(('status',text)))
            return SavedResult('音频已保存：'+str(dest),dest)
        stage=Path(stage_root)/('.fy-audio-'+hashlib.sha256(video_name(info).encode()).hexdigest()[:20])
        stage.mkdir(parents=True,exist_ok=True)
        try:
            video=self._find_video(stage)
            if not video:
                self.download_video(info,cookie,height,str(stage))
                video=self._find_video(stage)
            if not video:raise ValueError('视频没有下载完成，请重试。')
            mp3=extract_audio(video,stage/'音轨.mp3',self.cancel,lambda text:self.events.put(('status',text)))
            target_dir.mkdir(parents=True,exist_ok=True)
            mp3.replace(dest)
            return SavedResult('音频已保存：'+str(dest),dest)
        finally:
            if not self.cancel.is_set():shutil.rmtree(stage,ignore_errors=True)

    def download_video(self, info, cookie, height, folder):
        last_refresh = 0
        def hook(data):
            nonlocal last_refresh
            if self.cancel.is_set():
                raise ValueError('已取消下载；已下载的部分文件保留，可重试继续。')
            now = time.monotonic()
            if data.get('status') == 'downloading' and now-last_refresh < .2:
                return
            last_refresh = now
            total = data.get('total_bytes') or data.get('total_bytes_estimate') or 0
            received = data.get('downloaded_bytes') or 0
            percent = min(100,received*100/total) if total else 0
            parts = [f'{received/1048576:.1f} MB']
            if total:
                parts[0] = f'{percent:.0f}%   {received/1048576:.1f} / {total/1048576:.1f} MB'
            if data.get('speed'):
                parts.append(f"{data['speed']/1048576:.2f} MB/s")
            if data.get('eta') is not None:
                minutes, seconds = divmod(max(0,int(data['eta'])),60)
                parts.append(f'剩余 {minutes:02d}:{seconds:02d}')
            self.events.put(('progress',(percent,'   ·   '.join(parts))))
        selected = select_format(info, height)
        Path(folder).mkdir(parents=True, exist_ok=True)
        options = self.options(cookie)
        options.update({'outtmpl': str(Path(folder) / '视频.%(ext)s'),
                        'progress_hooks': [hook], 'overwrites': False})
        if info.get('platform') in ('youtube','bilibili'):
            bili=info.get('platform')=='bilibili'
            options.update(bilibili_options() if bili else youtube_options())
            options['format'] = bilibili_format(height) if bili else youtube_format(height)
            name='哔哩哔哩' if bili else 'YouTube'
            self.events.put(('status', f'正在下载 {name} 视频；高画质将自动合并音轨…'))
            with self.downloader(options) as ydl:
                if bili:
                    prepared=dict(info)
                    prepared.pop('requested_formats',None)
                    prepared.pop('requested_downloads',None)
                    ydl.process_ie_result(prepared,download=True)
                else:
                    ydl.download([info['webpage_url']])
            return name+' 视频下载完成，音视频已合并。'
        download_info = dict(info)
        download_info.update(selected)
        download_info.pop('requested_formats', None)
        download_info.pop('requested_downloads', None)
        with self.downloader(options) as ydl:
            ydl.process_info(download_info)
        return '下载完成，点击“打开目录”查看视频。'

    def download(self, mode='video'):
        if self.busy:return
        if not self.info:
            return
        info, cookie = self.info
        choice = self.quality.get()
        quality_match = re.match(r'(\d+)p', choice)
        height = int(quality_match.group(1)) if quality_match else None
        folder = self.folder.get().strip()
        if not folder:
            messagebox.showerror('保存目录', '请选择保存目录。')
            return
        self.active_shared_folder=self.shared_layout()
        self.status.set('准备下载音频（MP3）…' if mode=='audio' else '准备下载…')
        def worker():
            self.events.put(('saved', self.download_one(info, cookie, height, folder, mode)))
        self.start(worker)

    def open_batch(self):
        if self.batch_dialog and self.batch_dialog.exists():
            self.batch_dialog.window.tkraise()
        else:
            host=ttk.Frame(self.stage)
            host.grid(row=0,column=0,sticky='nsew')
            self.batch_dialog=BatchDialog(self,batch_urls,host=host)
        self.batch_dialog.window.master.tkraise()
        self.current_page='batch'
        for key,button in self.nav_buttons.items():button.select(key=='batch')
        self.batch_dialog.editor.schedule()

    def start_batch(self, urls, cap, modes=None):
        if self.busy:
            return
        folder = self.folder.get().strip()
        if not folder:
            messagebox.showerror('保存目录', '请选择保存目录。')
            return
        cookies = {url: self.cookie_for(url) for url in urls}
        mode, api = self.mode.get(), self.api_choice.get()
        try:
            Path(folder).expanduser().mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            messagebox.showerror('保存目录', str(exc))
            return
        jobs={url: (modes or {}).get(url,'video') for url in urls}
        self.batch_dialog.set_running(True)
        self.start(lambda: self.run_batch(urls, cap, folder, cookies, mode, api, jobs))

    def run_batch(self, urls, cap, folder, cookies, mode, api, jobs=None):
        success = failed = cancelled = 0
        try:
            for index, url in enumerate(urls):
                if self.cancel.is_set():
                    for pending in urls[index:]:
                        self.events.put(('batch_result', (pending, '已取消', '未开始下载')))
                        cancelled += 1
                    break
                self.events.put(('batch_result', (url, '解析中', f'{index+1}/{len(urls)}')))
                self.events.put(('progress', (0, f'批量任务 {index+1}/{len(urls)}：正在解析')))
                try:
                    info, media_cookie = self.extract_one(url, cookies[url], mode, api)
                    if self.cancel.is_set():
                        raise ValueError('已取消任务。')
                    kind=(jobs or {}).get(url,'video')
                    self.active_shared_folder=self.shared_layout()
                    if not info.get('id') and not info.get('webpage_url'):
                        info=dict(info,webpage_url=url)
                    height = batch_height(info, cap)
                    self.events.put(('batch_result', (url, '下载中', info.get('title') or '')))
                    result = self.download_one(info, media_cookie, height, folder, kind)
                    self.events.put(('batch_result', (url, '完成', result)))
                    success += 1
                except Exception as exc:
                    error = str(exc).replace('ERROR: ', '')
                    if self.cancel.is_set():
                        cancelled += 1
                        self.events.put(('batch_result', (url, '已取消', error)))
                    else:
                        failed += 1
                        self.events.put(('batch_result', (url, '失败', error)))
                    self.events.put(('log', f'批量任务 {index+1}：{error}'))
        finally:
            self.events.put(('batch_finished', f'批量任务结束：完成 {success}，失败 {failed}，取消 {cancelled}。'))

    def drain(self):
        while not self.events.empty():
            event, value = self.events.get()
            if event == 'update_notice':
                if self.busy:
                    self.pending_update = value
                else:
                    self.events.put(('update_found', value))
            elif event == 'update_found':
                if value is None:
                    self.status.set('当前已是最新版本：' + VERSION)
                    messagebox.showinfo('在线更新', '当前已是最新版本：' + VERSION)
                else:
                    if self.update_dialog and self.update_dialog.exists():
                        self.update_dialog.window.lift()
                    else:
                        self.update_dialog = UpdateDialog(self.root, value, VERSION,
                            lambda manifest=value: self.begin_update(manifest), self.cancel.set)
            elif event == 'update_ready':
                if self.cancel.is_set():
                    value[0].unlink(missing_ok=True)
                    if self.update_dialog and self.update_dialog.exists():
                        self.update_dialog.failed('已取消更新。')
                    self.status.set('已取消更新，旧程序未被替换。')
                    continue
                if self.update_dialog and self.update_dialog.exists():
                    self.update_dialog.set_progress(100, '校验完成，正在安装并重新启动…')
                try:
                    if self.save_timer:self.save_preferences()
                    install_update(*value)
                except Exception as exc:
                    if self.update_dialog and self.update_dialog.exists():
                        self.update_dialog.failed(str(exc))
                    messagebox.showerror('更新失败', str(exc))
                else:
                    self.root.destroy()
                    return
            elif event == 'update_error':
                if self.update_dialog and self.update_dialog.exists():
                    self.update_dialog.failed(value)
                self.status.set('更新检查或下载未完成：' + value)
                if not self.update_dialog or not self.update_dialog.exists():
                    if not self.cancel.is_set():
                        messagebox.showinfo('在线更新', value)
            elif event == 'info':
                self.info = value
                data = value[0]
                name = ' '.join(str(data.get('title') or '未命名视频').split())
                author = ' '.join(str(data.get('uploader') or '平台未提供').split())
                self.parsed_input=self.input.get('1.0','end-1c')
                self.title.set(name[:34]+'…' if len(name)>34 else name)
                self.author.set('作者  ·  '+author[:32])
                def count(key):
                    if data.get(key+'_text'):
                        return data[key+'_text']
                    if key == 'view_count' and data.get('play_count_text'):
                        return data['play_count_text']
                    number = data.get(key)
                    if key == 'view_count' and number == 0 and data.get('platform') not in ('youtube', 'tiktok', 'kuaishou','pipixia','bilibili'):
                        return '未公开'
                    return f'{number:,}' if isinstance(number, (int, float)) else '未提供'
                self.stats.set('     '.join(f'{label}：{count(key)}' for label, key in
                                           [('播放量', 'view_count'), ('点赞', 'like_count'), ('评论', 'comment_count'), ('分享', 'repost_count')]))
                for variable, key in zip(self.metric_vars, ['view_count', 'like_count', 'comment_count', 'repost_count']):
                    variable.set(count(key))
                platform_source = {'youtube': 'YouTube', 'tiktok': 'TikTok', 'kuaishou': '快手分享页','pipixia':'皮皮虾分享页','bilibili':'哔哩哔哩','wechat':'视频号','hongguo':'红果（本集播放量未提供）'}.get(data.get('platform'))
                self.play_source.set(('播放量来源：' + data.get('play_count_source', '第三方接口')) if data.get('play_count_text') else ('播放量来源：' + platform_source if platform_source else '播放量来源：抖音响应；缺失或返回 0 时，无法确认真实播放量。'))
                if data.get('stats_source_label'):
                    self.play_source.set(self.play_source.get() + '；' + data['stats_source_label'])
                heights = sorted({f.get('height') for f in data.get('formats', []) if isinstance(f.get('height'), int) and f.get('url') and f.get('vcodec') != 'none'}, reverse=True)
                choices = ['自动 · 最高可用']
                for height in heights:
                    try:
                        selected = select_format(data, height)
                    except ValueError:
                        continue
                    size = selected.get('filesize')
                    label = f'{height}p'
                    if selected.get('fps'):
                        label += f" · {selected['fps']} FPS"
                    if size:
                        label += f' · {size / 1048576:.1f} MB'
                    choices.append(label)
                gallery=data.get('media_type')=='gallery'
                self.download_btn.configure(text='下载全部图片' if gallery else '下载视频')
                if gallery:
                    choices=[f"图文 · {len(data.get('images',[]))} 张图片"]
                    self.quality.set(choices[0])
                else:self.quality.set(choices[0])
                self.quality_box.configure(values=choices)
                try:
                    if data.get('media_type')!='gallery':select_format(data)
                    self.status.set('解析完成  ·  ' + data.get('source_label', '本机浏览器或 Cookie') + ('  ·  可下载全部图片' if gallery else '  ·  选择清晰度后下载视频或音频'))
                except ValueError as exc:
                    self.status.set(str(exc))
            elif event == 'progress':
                self.progress['value'], status = value
                self.status.set(status)
                if self.update_dialog and self.update_dialog.exists() and self.update_dialog.running:
                    self.update_dialog.set_progress(*value)
            elif event == 'list_ready':
                self.root.after_idle(lambda urls=value:self.batch_dialog.run_collected(urls))
            elif event == 'list_finished':
                self.batch_dialog.set_running(False)
            elif event == 'list_status':
                self.batch_dialog.summary.set(value)
            elif event == 'batch_result':
                if self.batch_dialog and self.batch_dialog.exists():
                    self.batch_dialog.result(*value)
            elif event == 'batch_finished':
                if self.batch_dialog and self.batch_dialog.exists():
                    self.batch_dialog.set_running(False)
                    self.batch_dialog.summary.set(value)
                self.status.set(value)
            elif event == 'status':
                self.status.set(value)
            elif event == 'log':
                self.log.configure(state='normal')
                self.log.insert('end', value + '\n')
                self.log.see('end')
                self.log.configure(state='disabled')
            elif event in ('error', 'saved'):
                self.status.set(value)
                if event == 'error' and not self.info:
                    self.title.set('解析失败，请根据下方提示重试')
                self.log.configure(state='normal')
                self.log.insert('end', value + '\n')
                self.log.see('end')
                self.log.configure(state='disabled')
                if event == 'saved':
                    self.progress['value'] = 100
            elif event == 'done':
                self.busy = False
                self.clear_state()
                self.stop_btn.pack_forget()
                self.shortcut.pack(side='right',padx=12)
                self.recent.refresh()
                self.stop_btn.configure(state='disabled')
                self.input.configure(state='normal')
                self.paste_btn.configure(state='normal')
                self.progress.pack_forget()
                self.refresh_api_state()
                self.parse_btn.configure(state='normal')
                self.cookie_btn.configure(state='normal')
                self.update_btn.configure(state='normal')
                self.download_btn.configure(state='normal' if self.info else 'disabled')
                for button in self.companion_buttons:button.configure(state='normal' if self.info and self.info[0].get('media_type')!='gallery' else 'disabled')
                if self.pending_update:
                    self.events.put(('update_notice', self.pending_update))
                    self.pending_update = None
        self.root.after(100, self.drain)


if __name__ == '__main__':
    App().root.mainloop()
