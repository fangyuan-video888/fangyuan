import hashlib
import json
import re
import urllib.parse
import urllib.request
import urllib.error
import ssl
import time

ENDPOINT = 'https://api.qsy.ink/api/douyin'
APIS = {'API1': (ENDPOINT, 'key', 'QSY'), 'API2': ('https://d7.l.cd/', 'k', 'API2')}


def parse_response(payload, original_url, provider="QSY"):
    if not isinstance(payload, dict):
        raise ValueError("接口没有返回有效 JSON 对象。")
    if str(payload.get('code')) not in ('0', '200') or not isinstance(payload.get('data'), dict):
        raise ValueError('第三方接口解析失败：' + str(payload.get('msg') or '未知错误')[:200])
    data = payload['data']
    formats, seen = [], set()
    play_text = None
    for row in data.get('video_list') or []:
        if not isinstance(row, dict):
            continue
        label = str(row.get('level') or '')
        play_match = re.search(r'播放量[：:]\s*([\d.,]+\s*[万亿wWkKmM]?)', label)
        if play_match:
            play_text = play_match.group(1).strip()
        quality = re.search(r'(\d{3,4})\s*[pP]', label)
        url = row.get('url')
        if not quality or not isinstance(url, str) or not url.startswith(('https://', 'http://')) or url in seen:
            continue
        seen.add(url)
        fps = re.search(r'(\d+)\s*FPS', label, re.I)
        size = row.get('size')
        formats.append({'url': url, 'ext': 'mp4', 'height': int(quality.group(1)),
                        'fps': int(fps.group(1)) if fps else None,
                        'filesize': size if isinstance(size, int) and 0 < size < 100 * 1024**3 else None,
                        'format_id': f'api-{len(formats)}'})
    if not formats:
        url = data.get('url')
        if isinstance(url, str) and url.startswith(('https://', 'http://')):
            formats.append({'url': url, 'ext': 'mp4', 'format_id': 'api-default'})
    from image_gallery import image_urls
    images = image_urls(data.get('images') or data.get('image_list') or [])
    if not formats and not images:
        raise ValueError('接口没有返回可用视频或图片地址。')
    match = re.search(r'/(?:video|note)/(\d+)', original_url)
    info = {'id': match.group(1) if match else str(data.get('vid') or hashlib.sha256(original_url.encode()).hexdigest()[:16]),
            'title': data.get('title') or '抖音视频', 'uploader': None,
            'formats': formats, 'ext': 'mp4', 'webpage_url': original_url,
            'source_label': provider + ' 第三方接口', 'play_count_text': play_text,
            'play_count_source': '第三方 ' + provider + ' · 未独立验证'}
    if images:
        info.update(images=images, media_type='gallery', platform='douyin')
    stats = data.get('statistics') if isinstance(data.get('statistics'), dict) else {}
    for target, aliases in [('like_count', ('like_count', 'digg_count')),
                            ('comment_count', ('comment_count',)),
                            ('repost_count', ('share_count', 'repost_count'))]:
        for source in (stats, data):
            value = next((source.get(key) for key in aliases if isinstance(source.get(key), (int, float)) and not isinstance(source.get(key), bool)), None)
            if value is not None:
                info[target] = value
                break
    if any(key in info for key in ('like_count', 'comment_count', 'repost_count')):
        info['stats_source_label'] = '互动数据：' + provider + ' 第三方接口'
    return info


def supplement_stats(info, browser_info):
    if str(info['id']).isdigit() and str(info['id']) != str(browser_info['id']):
        raise ValueError('视频 ID 不一致，未合并互动数据。')
    result = dict(info)
    for key in ('like_count', 'comment_count', 'repost_count'):
        if result.get(key) is None and browser_info.get(key) is not None:
            result[key] = browser_info[key]
    if not result.get('uploader'):
        result['uploader'] = browser_info.get('uploader')
    result['stats_source_label'] = '互动数据：抖音页面补充；已返回的 API 数据保留'
    result['source_label'] = info.get('source_label', 'API') + ' + 后台互动补充'
    return result


def api_error_message(exc):
    reason = str(exc)
    if isinstance(exc, urllib.error.HTTPError):
        return f'解析服务返回 HTTP {exc.code}' + ('；服务端拒绝了当前请求，可切换另一个 API 或使用后台浏览器。' if exc.code == 403 else '')
    if 'SSL' in reason or 'TLS' in reason:
        return '与解析服务的安全连接中断（TLS/SSL），可能是网络、代理或服务端连接问题'
    if 'timed out' in reason.lower() or isinstance(exc, TimeoutError):
        return '解析服务连接超时'
    return str(exc)[:180]


def extract_api(url, cancelled=None, status=None, api='API1'):
    if api not in APIS:
        raise ValueError('请选择 API1 或 API2。')
    endpoint, key_name, provider = APIS[api]
    request_url = endpoint + '?' + urllib.parse.urlencode({key_name: 'DYYY', 'url': url})
    req = urllib.request.Request(request_url, headers={'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'})
    for attempt in range(3):
        if cancelled is not None and cancelled.is_set():
            raise ValueError('已取消解析。')
        try:
            with urllib.request.urlopen(req, timeout=15, context=ssl.create_default_context()) as response:
                body = response.read(5 * 1024 * 1024 + 1)
            break
        except (urllib.error.URLError, TimeoutError, ConnectionError, ssl.SSLError) as exc:
            retryable = not isinstance(exc, urllib.error.HTTPError) or exc.code in (429, 500, 502, 503, 504)
            if attempt == 2 or not retryable:
                raise ValueError(api_error_message(exc)) from exc
            if status:
                status(f'API 连接中断，正在重试 {attempt + 2}/3…')
            if cancelled is not None:
                if cancelled.wait(0.5 * (attempt + 1)):
                    raise ValueError('已取消解析。')
            else:
                time.sleep(0.5 * (attempt + 1))
    if len(body) > 5 * 1024 * 1024:
        raise ValueError('接口响应超过允许大小。')
    return parse_response(json.loads(body.decode('utf-8-sig')), url, provider)
