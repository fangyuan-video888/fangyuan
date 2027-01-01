from urllib.parse import urlparse
from platform_utils import cache_dir, tools_dir


def is_bilibili(url):
    p = urlparse(url)
    host = (p.hostname or '').lower()
    return p.scheme in ('http', 'https') and (host == 'b23.tv' or host == 'bilibili.com' or host.endswith('.bilibili.com'))


def bilibili_options():
    return {'ffmpeg_location': str(tools_dir()), 'cachedir': str(cache_dir() / 'bilibili'),
            'noplaylist': True, 'socket_timeout': 20, 'retries': 2, 'merge_output_format': 'mp4'}


def normalize_bilibili(url):
    p = urlparse(url)
    if p.hostname == 'm.bilibili.com' and p.path.startswith('/video/'):
        return p._replace(netloc='www.bilibili.com').geturl()
    return url


def bilibili_format(height=None):
    condition = f'[height={height}]' if height is not None else ''
    return f'bestvideo{condition}+bestaudio/best{condition}'
