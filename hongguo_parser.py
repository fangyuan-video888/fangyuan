"""Extract public Hongguo share-page media; not an entire-series downloader."""
import html,json,re,urllib.request
from urllib.parse import urlparse,parse_qs
UA='Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/131.0.0.0 Mobile Safari/537.36'
def is_hongguo(url):
 p=urlparse(url);h=p.hostname or ''
 return p.scheme=='https' and h=='novelquickapp.com' and (p.path.startswith('/s/') or p.path.startswith('/hongguo/'))
def parse_page(page,url):
 data=None
 for encoded in re.findall(r'data-fn-args="([^"]+)"',page):
  try:args=json.loads(html.unescape(encoded))
  except (ValueError,TypeError):continue
  if isinstance(args,list) and len(args)>2 and isinstance(args[2],dict) and isinstance(args[2].get('series_data'),dict):data=args[2];break
 if not data:raise ValueError('红果分享页没有返回视频信息。')
 row=data['series_data'];media=row.get('play_url') or '';host=urlparse(media).hostname or ''
 if urlparse(media).scheme!='https' or not (host=='qznovel.com' or host.endswith('.qznovel.com')):raise ValueError('红果未提供当前支持的公开视频地址。')
 meta=row.get('video_meta') or {};chapter=str(data.get('used_chapter_id') or parse_qs(urlparse(url).query).get('vid',[''])[0])
 if not chapter:raise ValueError('红果未返回章节标识。')
 order=data.get('chapter_order') or 1
 info={'id':chapter,'title':str(row.get('title') or '红果视频')+f' · 分享片段 第{order}集','platform':'hongguo','ext':'mp4','webpage_url':url,
 'formats':[{'format_id':'hongguo-share','url':media,'ext':'mp4','height':meta.get('height'),'width':meta.get('width'),'http_headers':{'User-Agent':UA,'Referer':'https://novelquickapp.com/'}}],
 'http_headers':{'User-Agent':UA,'Referer':'https://novelquickapp.com/'},'source_label':'红果 · 公开分享页片段（非全集）',
 'stats_source_label':'红果分享页片段；数量为整部剧数据，非本集播放量；暂不支持全集下载'}
 for target,key in [('like_count','like_count'),('comment_count','comment_count')]:
  value=row.get(key)
  if isinstance(value,int) and not isinstance(value,bool) and value>=0:info[target]=value
 return info
def extract_hongguo(url,cancel,status):
 if not is_hongguo(url):raise ValueError('请使用红果视频分享链接。')
 if cancel.is_set():raise ValueError('已取消解析。')
 status('正在解析红果分享页视频片段，当前不支持全集…')
 request=urllib.request.Request(url,headers={'User-Agent':UA})
 try:
  with urllib.request.urlopen(request,timeout=25) as response:
   final=response.geturl();body=response.read(4*1024*1024+1)
 except Exception:raise ValueError('红果分享页连接失败，请检查网络或更换链接。') from None
 if not is_hongguo(final) or len(body)>4*1024*1024:raise ValueError('红果页面返回异常。')
 if cancel.is_set():raise ValueError('已取消解析。')
 return parse_page(body.decode('utf-8'),final)
