"""Read a single 快手 video's official public share-page data."""
import hashlib
import json
import re
import urllib.request
from urllib.parse import urlparse

UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 Version/16.0 Mobile/15E148 Safari/604.1'


def is_kuaishou(url):
    host = (urlparse(url).hostname or '').lower()
    return any(host == root or host.endswith('.' + root) for root in ('kuaishou.com', 'gifshow.com', 'chenzhongtech.com'))


def parse_page(page, original_url):
    match = re.search(r'window\.INIT_STATE\s*=\s*', page)
    if not match:
        raise ValueError('快手 分享页未返回视频数据，请换用新复制的视频分享链接。')
    state = json.JSONDecoder().raw_decode(page[match.end():])[0]
    photos = [value['photo'] for value in state.values() if isinstance(value, dict) and isinstance(value.get('photo'), dict)]
    wanted = re.search(r'/(?:short-video|long-video|photo)/([\w-]+)', original_url)
    if wanted:
        photos = [p for p in photos if wanted[1] in str(p.get('share_info', '')) or wanted[1] == str(p.get('photoId', ''))]
    if len(photos) != 1:
        raise ValueError('快手 目前支持单个视频，请使用视频分享链接。')
    photo = photos[0]
    manifest = photo.get('manifest') or {}
    if isinstance(manifest, str):
        manifest = json.loads(manifest)
    formats, seen = [], set()
    headers = {'User-Agent': UA, 'Referer': original_url}
    def add(url, row):
        if not isinstance(url, str) or urlparse(url).scheme not in ('http', 'https') or url in seen:
            return
        seen.add(url)
        formats.append({'url': url, 'ext': 'mp4', 'format_id': f'ks-{len(formats)}',
                        'height': row.get('height'), 'width': row.get('width'), 'fps': row.get('frameRate'),
                        'filesize': row.get('fileSize'), 'tbr': row.get('avgBitrate'),
                        'http_headers': headers})
    for group in manifest.get('adaptationSet') or []:
        for row in group.get('representation') or []:
            if row.get('hidden') or row.get('mute'):
                continue
            # Official backup CDN links are more widely reachable than regional CDN links.
            for address in (row.get('backupUrl') or []) + [row.get('url')]:
                add(address, row)
    if not formats:
        for row in photo.get('mainMvUrls') or []:
            add(row.get('url'), photo)
    atlas=next((v.get('atlas') for v in state.values() if isinstance(v,dict) and v.get('photo') is photo),None) or {}
    cdns=atlas.get('cdn') or []
    from image_gallery import image_urls
    images=image_urls([('https://'+cdns[0]+path if isinstance(path,str) and path.startswith('/') and cdns else path) for path in atlas.get('list') or []])
    if not formats and not images:
        raise ValueError('快手没有返回可下载的视频或图片。')
    info = {'id': str(photo.get('photoId') or hashlib.sha256(original_url.encode()).hexdigest()[:16]),
            'title': photo.get('caption') or '快手 视频', 'uploader': photo.get('userName'),
            'platform': 'kuaishou', 'webpage_url': original_url, 'formats': formats, 'ext': 'mp4',
            'http_headers': headers, 'source_label': '快手 本机解析',
            'stats_source_label': '互动数据：快手 分享页；缺失项显示未提供'}
    if images:info.update(images=images,media_type='gallery')
    for target, source in [('view_count', 'viewCount'), ('like_count', 'likeCount'), ('comment_count', 'commentCount'), ('repost_count', 'shareCount')]:
        number = photo.get(source)
        if isinstance(number, (int, float)) and not isinstance(number, bool) and number >= 0:
            info[target] = number
    return info


def extract_kuaishou(url, cancelled=None, status=None):
    if not is_kuaishou(url):
        raise ValueError('不是有效的 快手 分享链接。')
    if cancelled is not None and cancelled.is_set():
        raise ValueError('已取消解析。')
    if status:
        status('正在读取 快手 视频分享页…')
    request = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'zh-CN,zh;q=0.9'})
    with urllib.request.urlopen(request, timeout=20) as response:
        final_url = response.geturl()
        if not is_kuaishou(final_url):
            raise ValueError('快手 分享链接跳转到不支持的网站。')
        body = response.read(8 * 1024 * 1024 + 1)
    if len(body) > 8 * 1024 * 1024:
        raise ValueError('快手 页面响应过大。')
    if cancelled is not None and cancelled.is_set():
        raise ValueError('已取消解析。')
    return parse_page(body.decode('utf-8'), final_url)
