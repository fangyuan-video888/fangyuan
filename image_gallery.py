"""Ordered image galleries, shared by platform adapters."""
from chinese_text import simplified
import urllib.request
from pathlib import Path

def image_urls(rows):
    result=[]
    if not isinstance(rows,list):return result
    for row in rows:
        if isinstance(row,dict):
            row=row.get('url') or row.get('url_list') or row.get('display_image') or row.get('image')
            if isinstance(row,dict):row=row.get('url_list') or row.get('url')
            if isinstance(row,list):row=next((v for v in row if isinstance(v,str) and v.startswith(('https://','http://'))),None)
        if isinstance(row,str) and row.startswith(('https://','http://')) and row not in result:result.append(row)
    return result

def download_gallery(info,target,cancel,status):
    target=Path(target);target.mkdir(parents=True,exist_ok=True)
    images=image_urls(info.get('images',[]))
    if not images:raise ValueError('没有可下载的图片。')
    for index,url in enumerate(images,1):
        if cancel.is_set():raise ValueError('已取消，已下载图片保留。')
        status(f'正在下载图片 {index}/{len(images)}')
        req=urllib.request.Request(url,headers=info.get('http_headers') or {'User-Agent':'Mozilla/5.0'})
        tmp=target/f'图片_{index:03d}.part'
        try:
            with urllib.request.urlopen(req,timeout=30) as response:
                head=response.read(32)
                ext=('.jpg' if head.startswith(b'\xff\xd8\xff') else '.png' if head.startswith(b'\x89PNG') else '.webp' if head[:4]==b'RIFF' and head[8:12]==b'WEBP' else '.gif' if head.startswith(b'GIF8') else '.vvic' if head[4:12]==b'ftypvvic' else '.avif' if head[4:12]==b'ftypavif' else None)
                if not ext:raise ValueError(f'第{index}张图片返回了无效内容，请重新解析。')
                with tmp.open('wb') as out:
                    out.write(head)
                    while True:
                        if cancel.is_set():raise ValueError('已取消，已下载图片保留。')
                        chunk=response.read(65536)
                        if not chunk:break
                        out.write(chunk)
            tmp.replace(target/f'图片_{index:03d}{ext}')
        finally:
            tmp.unlink(missing_ok=True)
    (target/'图文说明.txt').write_text(simplified(str(info.get('title') or ''))+'\n'+str(info.get('webpage_url') or '')+'\n图片保持平台原始格式；VVIC 格式需要兼容的查看器。',encoding='utf-8')
    return f'已保存 {len(images)} 张图片：{target}'
