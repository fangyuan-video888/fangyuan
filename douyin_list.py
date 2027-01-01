"""Collect videos from the public list loaded by a Douyin profile or mix page."""
import base64
from http.cookiejar import MozillaCookieJar, LoadError
import json
import re
import time
from urllib.parse import urlsplit, parse_qs
from browser_parser import CDP, browser_port, local_json


def page_scope(url):
    p = urlsplit(url)
    if p.scheme != 'https' or not (p.hostname in ('www.iesdouyin.com','douyin.com') or (p.hostname or '').endswith('.douyin.com')):
        return None
    special = re.fullmatch(r'/share/playlet/detail/(\d+)/?', p.path)
    if special:
        return ('playlet', special[1])
    m = re.fullmatch(r'/(?:share/)?(user|collection|mix)/([\w-]+)/?', p.path)
    if m:
        return ('user' if m[1] == 'user' else 'mix', m[2])


def douyin_cookies(path):
    jar = MozillaCookieJar(path)
    try:
        jar.load(ignore_discard=True, ignore_expires=True)
    except (OSError, LoadError, ValueError, UnicodeError):
        raise ValueError("无法读取 Cookie，请在设置中选择 Netscape 格式的抖音 Cookie 文件。") from None
    cookies = []
    for entry in jar:
        if not entry.name or entry.value is None:
            continue
        host = entry.domain.lower().lstrip(".")
        if (entry.expires not in (None, 0) and entry.is_expired()) or not (host == "douyin.com" or host.endswith(".douyin.com")):
            continue
        item = dict(name=entry.name, value=entry.value, url="https://" + host + "/", path=entry.path or "/",
                    secure=entry.secure, httpOnly=entry.has_nonstandard_attr("HTTPOnly"))
        if entry.domain_initial_dot:
            item["domain"] = entry.domain
        if entry.expires not in (None, 0):
            item["expires"] = entry.expires
        cookies.append(item)
    if not cookies:
        raise ValueError("文件中没有有效期内的抖音 Cookie，请重新选择文件。")
    return cookies


def collect(url, cancel, status, cookie_path=""):
    if not page_scope(url) and not (urlsplit(url).scheme == 'https' and urlsplit(url).hostname == 'v.douyin.com'):
        raise ValueError('请粘贴抖音主页或合集分享链接。')
    cookies = douyin_cookies(cookie_path) if cookie_path else []
    port = browser_port(bool(cookies))
    controller = CDP(local_json(port, '/json/version')['webSocketDebuggerUrl'])
    context = None
    target = None
    tab = None
    try:
        options = {"url":"about:blank"}
        if cookies:
            context = controller.call("Target.createBrowserContext", {"disposeOnDetach":True})["browserContextId"]
            options["browserContextId"] = context
            try:
                controller.call("Storage.setCookies", {"cookies":cookies, "browserContextId":context})
            except Exception:
                raise ValueError("浏览器无法载入所选抖音 Cookie，请重新导出。") from None
        target = controller.call('Target.createTarget', options)['targetId']
        tab = CDP(next(t for t in local_json(port,'/json/list') if t.get('id') == target)['webSocketDebuggerUrl'])
        tab.call('Network.enable')
        tab.call('Page.navigate', {'url':url})
        pending = {}
        videos = {}
        deadline = time.monotonic() + 120
        next_scroll = 0
        scope = page_scope(url)
        while time.monotonic() < deadline:
            if cancel.is_set():
                raise ValueError('已停止收集。')
            if time.monotonic() >= next_scroll:
                result = tab.call('Runtime.evaluate', {'expression':'location.href','returnByValue':True})
                current_url = result['result'].get('value','')
                scope = page_scope(current_url) or scope
                if scope and scope[0]=='user' and urlsplit(current_url).hostname=='www.iesdouyin.com':
                    tab.call('Page.navigate',{'url':'https://www.douyin.com/user/'+scope[1]})
                if scope:
                    if scope[0] == 'user':
                        tab.call('Runtime.evaluate', {'expression': """Array.from(document.querySelectorAll('a[href*="/video/"],a[href*="/note/"]')).filter(a=>a.getClientRects().length).pop()?.scrollIntoView({block:'end'})"""})
                    tab.call('Input.dispatchMouseEvent', {'type':'mouseWheel','x':400,'y':400,'deltaX':0,'deltaY':700})
                if scope and scope[0] == 'user':
                    login = tab.call('Runtime.evaluate', {'expression': "document.body?.innerText.includes('扫码登录')", 'returnByValue':True})
                    if login['result'].get('value'):
                        if cookies and videos:
                            status(f'已找到 {len(videos)} 个视频。若分页停滞，请检查抖音 Cookie 是否仍有效。')
                        else:
                            status(f'已找到 {len(videos)} 个视频。页面提示登录，请在独立浏览器窗口完成后继续。')
                next_scroll = time.monotonic() + 1
            event = tab.event() or {}
            params = event.get('params',{})
            if event.get('method') == 'Network.responseReceived':
                p = urlsplit(params['response']['url'])
                if p.hostname in ('www.douyin.com','douyin.com','www.iesdouyin.com') and p.path.rstrip('/') in ('/aweme/v1/web/aweme/post','/aweme/v1/web/mix/aweme','/web/api/playlet/item/list'):
                    pending[params['requestId']] = p
            if event.get('method') != 'Network.loadingFinished':
                continue
            p = pending.pop(params['requestId'],None)
            if not p:
                continue
            current = page_scope(tab.call('Runtime.evaluate',{'expression':'location.href','returnByValue':True})['result'].get('value',''))
            if not current or (scope and scope != current):
                continue
            scope = current
            kind, ident = scope
            key = {'user':'sec_user_id','mix':'mix_id','playlet':'playlet_id'}[kind]
            if parse_qs(p.query).get(key) != [ident]:
                continue
            body = tab.call('Network.getResponseBody',{'requestId':params['requestId']})
            data = json.loads(base64.b64decode(body['body']) if body.get('base64Encoded') else body['body'])
            if not isinstance(data.get('aweme_list'),list):
                continue
            for item in data['aweme_list']:
                vid = str(item.get('aweme_id',''))
                if vid.isdecimal() and item.get('video') and not item.get('images'):
                    videos[vid] = 'https://www.douyin.com/video/'+vid
            status(f'已找到 {len(videos)} 个视频')
            if data.get('has_more') in (False,0) and videos:
                return list(videos.values())
        if cookies:
            raise ValueError(f'未能完整读取列表（已找到 {len(videos)} 个视频）。请重新导出抖音 Cookie，或清空 Cookie 路径后在独立浏览器窗口中登录验证。')
        raise ValueError(f'未确认列表已加载完毕（找到 {len(videos)} 个视频）。请确认分享页可访问，并在窗口中完成登录或验证后重试。')
    finally:
        if tab:tab.ws.close()
        try:
            if context:controller.call('Target.disposeBrowserContext',{'browserContextId':context})
            elif target:controller.call('Target.closeTarget',{'targetId':target})
        finally:controller.ws.close()
