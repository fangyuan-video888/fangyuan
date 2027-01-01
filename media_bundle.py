"""File naming and MP3 audio extraction for the macOS build (no subtitle recognition)."""
from pathlib import Path
import hashlib
import re
import subprocess
import tempfile
import time

from platform_utils import ffmpeg_exe, no_window_kwargs


def video_name(info):
    """Folder / shared-file prefix: '<title> [<id>]' with Windows/macOS safe characters."""
    def safe(value, limit):
        value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', str(value)).strip(' .')[:limit].rstrip(' .')
        if not value or value.upper().split('.')[0] in {'CON', 'PRN', 'AUX', 'NUL',
                                                         *(f'COM{i}' for i in range(1, 10)),
                                                         *(f'LPT{i}' for i in range(1, 10))}:
            value = '视频_' + value
        return value
    ident = info.get('id') or hashlib.sha256(str(info.get('webpage_url') or info.get('title')).encode()).hexdigest()[:12]
    return safe(info.get('title') or '未命名视频', 55) + ' [' + safe(ident, 28) + ']'


def video_folder(base, info):
    folder = Path(base).resolve() / video_name(info)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def run_process(args, cancel, timeout=14400):
    if cancel.is_set():
        raise ValueError('已取消任务，已生成的文件保留。')
    with tempfile.TemporaryFile() as error:
        p = subprocess.Popen([str(x) for x in args], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=error, **no_window_kwargs())
        started = time.monotonic()
        try:
            while p.poll() is None:
                if cancel.wait(.2):
                    raise ValueError('已取消任务，已生成的文件保留。')
                if time.monotonic() - started > timeout:
                    raise ValueError('处理超时，已下载的文件保留。')
            if p.returncode:
                error.seek(0, 2)
                error.seek(max(0, error.tell() - 1800))
                detail = error.read().decode('utf-8', errors='replace')
                raise ValueError('音频提取失败（代码 ' + str(p.returncode) + '）：' + detail[-600:])
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()


def extract_audio(video, target, cancel, status=None):
    """Extract the first audio track to a standalone MP3; the source video is not modified."""
    video = Path(video)
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if status:
        status('视频已下载，正在导出独立音轨（MP3）…')
    temporary = target.with_name(target.stem + '.partial.mp3')
    try:
        run_process([ffmpeg_exe(), '-nostdin', '-y', '-v', 'error', '-i', video,
                     '-map', '0:a:0', '-vn', '-c:a', 'libmp3lame', '-q:a', '2', temporary], cancel)
        if not temporary.is_file() or not temporary.stat().st_size:
            raise ValueError('视频没有可用的音轨，无法导出音频。')
        temporary.replace(target)
    except ValueError as exc:
        if cancel.is_set():
            temporary.unlink(missing_ok=True)
            raise
        message = str(exc)
        if 'matches no streams' in message or 'Output file does not contain any stream' in message:
            temporary.unlink(missing_ok=True)
            raise ValueError('该视频没有音轨（静音视频），无法导出音频。') from None
        raise
    finally:
        if cancel.is_set():
            temporary.unlink(missing_ok=True)
    return target
