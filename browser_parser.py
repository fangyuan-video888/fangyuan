"""Use a dedicated local Chromium browser profile to read a public video's loaded response."""
import base64
import json
import os
import queue
import re
import subprocess
import time
import urllib.request
from pathlib import Path

import websocket

from platform_utils import data_dir

UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36'
PROFILE = data_dir() / '浏览器数据'


def browser_candidates():
    """Chromium-based browsers that speak the DevTools protocol, in preference order."""
    if os.name == 'nt':
        roots = [Path(os.environ.get('PROGRAMFILES(X86)', r'C:\Program Files (x86)')),
                 Path(os.environ.get('PROGRAMFILES', r'C:\Program Files'))]
        return [root / 'Microsoft/Edge/Application/msedge.exe' for root in roots]
    applications = Path('/Applications')
    home = Path.home() / 'Applications'
    candidates = []
    for base in (applications, home):
        candidates += [base / 'Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
                       base / 'Google Chrome.app/Contents/MacOS/Google Chrome',
                       base / 'Chromium.app/Contents/MacOS/Chromium',
                       base / 'Brave Browser.app/Contents/MacOS/Brave Browser']
    return candidates


def browser_executable():
    return next((p for p in browser_candidates() if p.is_file()), None)


def find_video(data, wanted):
    if isinstance(data, dict):
        if str(data.get('aweme_id', '')) == wanted and isinstance(data.get('video'), dict):
            return data
        for value in data.values():
            result = find_video(value, wanted)
            if result:
                return result
    elif isinstance(data, list):
        for value in data:
            result = find_video(value, wanted)
            if result:
                return result


def normalize(item):
    video = item.get('video') or {}
    formats = []
    addresses = [video.get('play_addr'), video.get('play_addr_h264'), video.get('play_addr_bytevc1')]
    addresses += [row.get('play_addr') for row in video.get('bit_rate') or []]
    for address in addresses:
        if not isinstance(address, dict):
            continue
        for url in address.get('url_list') or []:
            if not url.startswith(('https://', 'http://')):
                continue
            if '/playwm/' in url:
                url = url.replace('/playwm/', '/play/')
            if any(f['url'] == url for f in formats):
                continue
            formats.append({'url': url, 'ext': 'mp4', 'format_id': str(len(formats)),
                            'height': address.get('height') or video.get('height'),
                            'width': address.get('width') or video.get('width'),
                            'http_headers': {'User-Agent': UA, 'Referer': 'https://www.douyin.com/'}})
    stats = item.get('statistics') or {}
    info = {'id': str(item['aweme_id']), 'title': item.get('desc') or str(item['aweme_id']),
            'uploader': (item.get('author') or {}).get('nickname'), 'formats': formats,
            'ext': 'mp4', 'webpage_url': f"https://www.douyin.com/video/{item['aweme_id']}",
            'http_headers': {'User-Agent': UA, 'Referer': 'https://www.douyin.com/'}}
    for target, source in [('view_count', 'play_count'), ('like_count', 'digg_count'),
                           ('comment_count', 'comment_count'), ('repost_count', 'share_count')]:
        value = stats.get(source)
        if isinstance(value, (int, float)):
            info[target] = value
    return info


class CDP:
    def __init__(self, url):
        self.ws = websocket.create_connection(url, timeout=1, suppress_origin=True,
                                               http_no_proxy=['127.0.0.1', 'localhost'])
        self.serial = 0
        self.events = queue.Queue()

    def call(self, method, params=None):
        self.serial += 1
        serial = self.serial
        self.ws.send(json.dumps({'id': serial, 'method': method, 'params': params or {}}))
        end = time.monotonic() + 12
        while time.monotonic() < end:
            try:
                msg = json.loads(self.ws.recv())
            except websocket.WebSocketTimeoutException:
                continue
            if msg.get('id') == serial:
                if 'error' in msg:
                    raise RuntimeError(msg['error'].get('message', '浏览器请求失败'))
                return msg.get('result', {})
            if 'method' in msg:
                self.events.put(msg)
        raise TimeoutError('浏览器响应超时，请关闭独立解析窗口后重试。')

    def event(self):
        if not self.events.empty():
            return self.events.get()
        try:
            msg = json.loads(self.ws.recv())
            return msg if 'method' in msg else None
        except websocket.WebSocketTimeoutException:
            return None


def local_json(port, path):
    # Local debugging traffic must not be sent through the system proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(f'http://127.0.0.1:{port}{path}', timeout=2) as response:
        return json.load(response)


def browser_port(hidden=False):
    profile = PROFILE.parent / ('后台浏览器数据' if hidden else PROFILE.name)
    profile.mkdir(parents=True, exist_ok=True)
    active = profile / 'DevToolsActivePort'
    if active.exists():
        try:
            port = int(active.read_text().splitlines()[0])
            local_json(port, '/json/version')
            return port
        except Exception:
            pass
    browser = browser_executable()
    if browser is None:
        raise ValueError('未找到 Microsoft Edge 或 Google Chrome。请安装其中一个后重试，或选择 Cookie 文件解析。')
    previous = active.stat().st_mtime_ns if active.exists() else None
    args = [str(browser), '--remote-debugging-port=0', '--remote-debugging-address=127.0.0.1',
            f'--user-data-dir={profile}', '--no-first-run', '--no-default-browser-check']
    args += ['--headless=new', '--disable-gpu'] if hidden else ['--new-window']
    args += ['about:blank']
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     stdin=subprocess.DEVNULL, start_new_session=(os.name != 'nt'))
    for _ in range(100):
        try:
            if active.exists() and active.stat().st_mtime_ns != previous:
                port = int(active.read_text().splitlines()[0])
                local_json(port, '/json/version')
                return port
        except Exception:
            pass
        time.sleep(0.25)
    raise ValueError('浏览器未启动解析连接。请关闭“独立解析窗口”后重试。')


def extract_browser(url, cancelled, status, hidden=False):
    status('正在后台解析，不显示浏览器窗口。' if hidden else '正在打开独立浏览器窗口；如有登录或验证码，请在该窗口完成。')
    port = browser_port(hidden)
    controller = CDP(local_json(port, '/json/version')['webSocketDebuggerUrl'])
    try:
        target_id = controller.call('Target.createTarget', {'url': 'about:blank'})['targetId']
    finally:
        controller.ws.close()
    tabs = local_json(port, '/json/list')
    tab = next((t for t in tabs if t.get('id') == target_id and t.get('webSocketDebuggerUrl')), None)
    if not tab:
        raise ValueError('未找到解析窗口，请关闭独立浏览器后重试。')
    cdp = CDP(tab['webSocketDebuggerUrl'])
    try:
        cdp.call('Network.enable', {'maxTotalBufferSize': 30000000, 'maxResourceBufferSize': 10000000})
        cdp.call('Page.enable')
        cdp.call('Page.navigate', {'url': url})
        match = re.search(r'/(?:video|note)/(\d+)', url)
        wanted = match.group(1) if match else None
        responses = {}
        end = time.monotonic() + (40 if hidden else 120)
        next_poll = 0
        found = None
        while time.monotonic() < end:
            if cancelled.is_set():
                raise ValueError('已取消浏览器解析。')
            event = cdp.event()
            if event:
                method, params = event.get('method'), event.get('params', {})
                if method == 'Page.frameNavigated' and not params.get('frame', {}).get('parentId'):
                    m = re.search(r'/(?:video|note)/(\d+)', params.get('frame', {}).get('url', ''))
                    if m:
                        wanted = m.group(1)
                if method == 'Network.responseReceived':
                    response = params.get('response', {})
                    response_url = response.get('url', '')
                    if '/aweme/' in response_url and response.get('status') == 200:
                        responses[params['requestId']] = response_url
                if method == 'Network.loadingFinished' and params.get('requestId') in responses:
                    request = params['requestId']
                    responses.pop(request, None)
                    try:
                        body = cdp.call('Network.getResponseBody', {'requestId': request})
                        text = base64.b64decode(body['body']).decode() if body.get('base64Encoded') else body['body']
                        payload = json.loads(text)
                        if wanted:
                            found = find_video(payload, wanted)
                    except (ValueError, RuntimeError, KeyError):
                        pass
            if found:
                return normalize(found)
            if time.monotonic() >= next_poll:
                result = cdp.call('Runtime.evaluate', {'expression': '''JSON.stringify({url:location.href,data:window._ROUTER_DATA||window.__INITIAL_STATE__||null})''', 'returnByValue': True})
                try:
                    payload = json.loads(result['result']['value'])
                    m = re.search(r'/(?:video|note)/(\d+)', payload['url'])
                    if m:
                        wanted = m.group(1)
                    if wanted:
                        found = find_video(payload.get('data'), wanted)
                except (ValueError, KeyError, TypeError):
                    pass
                if found:
                    return normalize(found)
                status('后台等待视频数据…最长 40 秒。如遇验证，请切换“浏览器窗口”重试。' if hidden else '等待页面的视频数据…请在独立浏览器窗口完成验证或登录。最长等待 120 秒。')
                next_poll = time.monotonic() + 3
        raise ValueError('后台未返回视频数据，可切换“浏览器窗口”完成验证后重试。' if hidden else '浏览器页面未返回该视频的数据。请确认视频仍可播放，完成登录/验证后重试；也可粘贴完整视频链接。')
    finally:
        if hidden:
            try:
                cdp.call('Page.navigate', {'url': 'about:blank'})
            except Exception:
                pass
        cdp.ws.close()
