"""macOS platform helpers (Windows branches kept only so logic can be checked on a PC)."""
import os
import subprocess
import sys
from pathlib import Path

APP_NAME = 'FangyuanVideoAssistant'
IS_MAC = sys.platform == 'darwin'
IS_WIN = os.name == 'nt'
MODIFIER = 'Command' if IS_MAC else 'Control'
SHORTCUT = '⌘' if IS_MAC else 'Ctrl'


def shortcut(key):
    """Human readable shortcut label, e.g. '⌘ + Enter' on macOS."""
    return f'{SHORTCUT} + {key}'


def data_dir():
    if IS_MAC:
        return Path.home() / 'Library' / 'Application Support' / APP_NAME
    base = os.environ.get('LOCALAPPDATA') or os.environ.get('APPDATA')
    return (Path(base) / APP_NAME) if base else (Path.home() / '.fangyuan')


def cache_dir():
    if IS_MAC:
        return Path.home() / 'Library' / 'Caches' / APP_NAME
    return data_dir() / 'cache'


def default_download_dir():
    if IS_MAC:
        return Path.home() / 'Downloads' / '方源视频助手'
    for drive in ('D:/', 'C:/'):
        if Path(drive).is_dir():
            return Path(drive) / '抖音解析'
    return Path.home() / 'Downloads' / '方源视频助手'


def _bundle_root():
    if getattr(sys, 'frozen', False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


def assets_dir():
    return _bundle_root() / 'assets'


def tools_dir():
    return _bundle_root() / 'tools'


def ffmpeg_exe():
    return str(tools_dir() / ('ffmpeg.exe' if IS_WIN else 'ffmpeg'))


def qjs_exe():
    return str(tools_dir() / ('qjs.exe' if IS_WIN else 'qjs'))


def open_path(path):
    path = str(path)
    if IS_MAC:
        subprocess.Popen(['open', path])
    elif IS_WIN:
        os.startfile(path)
    else:
        subprocess.Popen(['xdg-open', path])


def reveal_file(path):
    path = Path(path)
    if IS_MAC:
        subprocess.Popen(['open', '-R', str(path)])
    elif IS_WIN:
        subprocess.Popen(['explorer.exe', '/select,', str(path)])
    else:
        subprocess.Popen(['xdg-open', str(path.parent)])


def no_window_kwargs():
    if IS_WIN:
        return {'creationflags': getattr(subprocess, 'CREATE_NO_WINDOW', 0)}
    return {}
