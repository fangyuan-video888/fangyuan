from platform_utils import cache_dir, qjs_exe, tools_dir


def youtube_options():
    return {'js_runtimes': {'quickjs': {'path': qjs_exe()}},
            'ffmpeg_location': str(tools_dir()), 'cachedir': str(cache_dir() / 'YouTube'),
            'noplaylist': True, 'socket_timeout': 20, 'retries': 2,
            'extractor_retries': 1, 'merge_output_format': 'mp4'}


def youtube_format(height=None):
    condition = f'[height={height}]' if height is not None else ''
    return f'bestvideo{condition}[ext=mp4]+bestaudio[ext=m4a]/bestvideo{condition}+bestaudio/best{condition}'
