"""Read a single public Pipixia share page's RENDER_DATA."""
import html
import json
import re
import urllib.request
from urllib.parse import urlparse, unquote

UA='Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36'


def is_pipixia(url):
    p=urlparse(url)
    host=(p.hostname or '').lower()
    return p.scheme in ('http','https') and (host=='pipix.com' or host.endswith('.pipix.com'))


def find_item(value,wanted):
    if isinstance(value,dict):
        ids=[str(value.get(k,'')) for k in ('item_id_str','item_id','itemId','id','group_id','groupId')]
        if wanted in ids and isinstance(value.get('video'),dict):return value
        for child in value.values():
            found=find_item(child,wanted)
            if found:return found
    elif isinstance(value,list):
        for child in value:
            found=find_item(child,wanted)
            if found:return found


def parse_page(page,url):
    match=re.search(r'/item/(\d+)',urlparse(url).path)
    if not match:raise ValueError('皮皮虾目前支持单个视频分享链接，不支持主页或直播。')
    wanted=match[1]
    render=re.search(r'<script\b[^>]*\bid=[\'"]RENDER_DATA[\'"][^>]*>(.*?)</script>',page,re.S)
    if not render:raise ValueError('皮皮虾页面没有返回视频信息，可能需要验证或作品已不可用。')
    data=json.loads(unquote(html.unescape(render[1])))
    item=find_item(data,wanted)
    if not item:raise ValueError('皮皮虾分享页未找到对应视频，暂不支持图集或受限作品。')
    formats=[];seen=set();video=item['video']
    for kind in ('video_download','video_high','video_mid','video_low','video_origin'):
        address=video.get(kind) or {}
        if not isinstance(address,dict):continue
        for row in address.get('url_list') or []:
            media=row.get('url') if isinstance(row,dict) else row
            if not isinstance(media,str) or urlparse(media).scheme not in ('http','https') or media in seen:continue
            seen.add(media)
            formats.append({'format_id':f'ppx-{len(formats)}','url':media,'ext':'mp4',
                'height':address.get('height'),'width':address.get('width'),
                'filesize':address.get('size'),'http_headers':{'User-Agent':UA,'Referer':url}})
    if not formats:raise ValueError('皮皮虾没有返回可用视频地址。')
    author=item.get('author') or {};stats=item.get('statistics') or item.get('stats') or {}
    info={'id':wanted,'title':item.get('content') or '皮皮虾视频','uploader':author.get('name') or author.get('nickname'),
          'platform':'pipixia','webpage_url':url,'ext':'mp4','formats':formats,
          'source_label':'皮皮虾本机解析','stats_source_label':'互动数据：皮皮虾分享页；未返回的数量显示未提供',
          'http_headers':{'User-Agent':UA,'Referer':url}}
    for target,aliases in [('view_count',('play_count','view_count')),('like_count',('digg_count','like_count')),
                           ('comment_count',('comment_count',)),('repost_count',('share_count',))]:
        for key in aliases:
            number=stats.get(key,item.get(key))
            if isinstance(number,(int,float)) and not isinstance(number,bool) and number>=0:
                info[target]=number;break
    return info


def extract_pipixia(url,cancel,status):
    if not is_pipixia(url):raise ValueError('不是有效的皮皮虾链接。')
    if cancel.is_set():raise ValueError('已取消解析。')
    status('正在读取皮皮虾视频分享页…')
    request=urllib.request.Request(url,headers={'User-Agent':UA,'Accept-Language':'zh-CN,zh;q=0.9'})
    with urllib.request.urlopen(request,timeout=20) as response:
        final=response.geturl()
        if not is_pipixia(final):raise ValueError('皮皮虾链接跳转到了不支持的网站。')
        body=response.read(8*1024*1024+1)
    if len(body)>8*1024*1024:raise ValueError('皮皮虾页面响应过大。')
    if cancel.is_set():raise ValueError('已取消解析。')
    return parse_page(body.decode('utf-8'),final)
