"""Channels parsing using the user's own Yuanbao Netscape session."""
import hashlib
import http.cookiejar
import json
import re
import urllib.request
from urllib.parse import urlparse,parse_qs,urlencode

UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36'

def is_wechat(url):
 p=urlparse(url)
 return p.scheme=='https' and ((p.hostname=='weixin.qq.com' and p.path.startswith('/sph/')) or (p.hostname=='channels.weixin.qq.com' and p.path.startswith('/finder-preview/pages/')))

def extract_authenticated(url,cookie,cancel,status):
 if not is_wechat(url):raise ValueError('请使用视频号单个作品分享链接。')
 if not cookie:raise ValueError('视频号需要自己的元宝登录 Cookie，请选择 Netscape 格式文件。')
 jar=http.cookiejar.MozillaCookieJar(cookie)
 try:jar.load(ignore_discard=True,ignore_expires=True)
 except Exception:raise ValueError('元宝 Cookie 文件不是有效的 Netscape 格式。') from None
 scoped=http.cookiejar.CookieJar()
 for c in jar:
  if c.domain.lstrip('.') in ('yuanbao.tencent.com','tencent.com'):scoped.set_cookie(c)
 if not list(scoped):raise ValueError('文件中未找到元宝 Cookie，请从已登录的元宝网站重新导出。')
 opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(scoped))
 def post(address,payload,referer,client):
  if cancel.is_set():raise ValueError('已取消解析。')
  host=urlparse(address).hostname
  req=urllib.request.Request(address,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json','User-Agent':UA,'Origin':'https://'+host,'Referer':referer,'x-source':'web','x-requested-with':'XMLHttpRequest'})
  try:
   with client.open(req,timeout=30) as response:
    raw=response.read(4*1024*1024+1)
   if len(raw)>4*1024*1024:raise ValueError('响应过大。')
   return json.loads(raw)
  except Exception:raise ValueError('视频号请求失败，请检查网络及元宝 Cookie 是否仍有效。') from None
 status('正在使用自己的元宝会话解析视频号…')
 parsed=post('https://yuanbao.tencent.com/api/weixin/get_parse_result',{'type':'video_channel_url','url':url,'scene':1},'https://yuanbao.tencent.com/',opener)
 data=parsed.get('data') or {}
 if parsed.get('code')!=0 or not isinstance(data,dict):raise ValueError('元宝未能解析该作品，请重新导出登录 Cookie 或更换链接。')
 preview=data.get('playable_url') or ''
 if urlparse(preview).scheme!='https' or urlparse(preview).hostname!='channels.weixin.qq.com':raise ValueError('平台未返回视频号预览地址。')
 q=parse_qs(urlparse(preview).query);eid=q.get('eid',[''])[0];token=q.get('token',[''])[0]
 if not eid or not token:raise ValueError('平台未返回可用的作品授权信息。')
 status('正在获取视频号视频和互动数据…')
 # No Yuanbao cookies are passed to Channels or media hosts.
 feed=post('https://channels.weixin.qq.com/finder-preview/api/feed/get_feed_info?'+urlencode({'_pageUrl':preview}),{'baseReq':{'generalToken':token},'exportId':eid},preview,urllib.request.build_opener())
 if cancel.is_set():raise ValueError('已取消解析。')
 return feed_result(feed,data,url,'视频号 · 自己的元宝会话')

def feed_result(feed,data,url,source):
 payload=feed.get('data') or {};details=payload.get('feedInfo') or {}
 if feed.get('errCode')!=0:raise ValueError('视频号未返回可用作品。')
 if details.get('decodeKey'):raise ValueError('该作品返回加密视频，当前版本暂不支持，请换一个公开作品。')
 formats=[];seen=set()
 for key in ('videoUrl','originVideoUrl','h264VideoInfo','h265VideoInfo'):
  row=details.get(key);media=row.get('videoUrl') if isinstance(row,dict) else row
  if not isinstance(media,str) or media in seen:continue
  p=urlparse(media);host=p.hostname or ''
  if p.scheme!='https' or not any(host==d or host.endswith('.'+d) for d in ('qq.com','qqvideo.tc.qq.com','qpic.cn','video.qq.com')):continue
  seen.add(media);formats.append({'format_id':'wx-'+str(len(formats)),'url':media,'ext':'mp4','http_headers':{'User-Agent':UA,'Referer':'https://channels.weixin.qq.com/'}})
 if not formats:raise ValueError('视频号未返回当前支持的下载地址，暂不支持图集或直播。')
 result={'id':hashlib.sha256(url.encode()).hexdigest()[:16],'title':details.get('description') or data.get('desc') or '视频号视频','uploader':(payload.get('authorInfo') or {}).get('nickname') or data.get('author'),'platform':'wechat','formats':formats,'ext':'mp4','webpage_url':url,'source_label':source,'stats_source_label':'互动数据：视频号返回；播放量未提供，万单位保留平台显示值','http_headers':{'User-Agent':UA,'Referer':'https://channels.weixin.qq.com/'}}
 for target,field in [('like_count','likeCountFmt'),('comment_count','commentCountFmt'),('repost_count','forwardCountFmt')]:
  value=details.get(field)
  if isinstance(value,(int,float)):result[target]=value
  elif isinstance(value,str) and value.strip():result[target+'_text']=value.strip()
 return result


def extract_wechat(url,cookie,cancel,status):
 if not is_wechat(url):raise ValueError('请使用视频号单个作品分享链接。')
 if cancel.is_set():raise ValueError('已取消解析。')
 status('正在尝试免 Cookie 解析视频号…')
 try:
  public=urllib.request.build_opener()
  with public.open(urllib.request.Request(url,headers={'User-Agent':UA}),timeout=20) as response:
   preview=response.geturl()
  if not is_wechat(preview) or urlparse(preview).hostname!='channels.weixin.qq.com':raise ValueError('无可用预览。')
  q=parse_qs(urlparse(preview).query)
  body={'baseReq':{'generalToken':q.get('token',[''])[0]}}
  if q.get('id'):
   match=re.match(r'[A-Za-z0-9]+',q['id'][0])
   if not match:raise ValueError('无作品信息。')
   body['shortUri']=match[0]
  elif q.get('eid'):body['exportId']=q['eid'][0]
  else:raise ValueError('无作品信息。')
  address='https://channels.weixin.qq.com/finder-preview/api/feed/get_feed_info?'+urlencode({'_pageUrl':preview})
  request=urllib.request.Request(address,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','User-Agent':UA,'Origin':'https://channels.weixin.qq.com','Referer':preview})
  with public.open(request,timeout=20) as response:
   raw=response.read(4*1024*1024+1)
  if len(raw)>4*1024*1024:raise ValueError('响应过大。')
  feed=json.loads(raw)
  if cancel.is_set():raise ValueError('已取消解析。')
  return feed_result(feed,{},url,'视频号 · 免 Cookie 解析')
 except Exception:
  if cancel.is_set():raise ValueError('已取消解析。') from None
  if not cookie:raise ValueError('免 Cookie 未取得可下载地址。请选择自己的元宝 Cookie 后重试；点击“Cookie 获取说明”查看步骤。') from None
 status('免 Cookie 未取得下载地址，正在使用自己的元宝会话…')
 return extract_authenticated(url,cookie,cancel,status)
