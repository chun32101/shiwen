"""Visible WeChat reader plus offline HTML and single-file MHTML input. No login API."""
from collections import OrderedDict
from email import policy
from email.parser import BytesParser
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, urlencode
import base64
import json
import re
import subprocess
import threading

from bs4 import BeautifulSoup, Comment, NavigableString
import requests

import articles as ar
import accounts
import library as lib
import word_doc

MAX_IMAGE=10*1024*1024
MAX_PAGE=40*1024*1024
CDNS={'mmbiz.qpic.cn','mmbiz.qlogo.cn','mmbiz.qpic.com','wx.qlogo.cn'}


class Pause(Exception):
    pass


def permalink(raw):
    url=ar.article_url(raw)
    if not url:return ''
    p=urlsplit(url)
    if p.path.startswith('/s/'):return p._replace(query='').geturl()
    q=parse_qs(p.query)
    if not {'__biz','mid'}<=set(q):return ''
    return p._replace(query=urlencode({k:q[k][0] for k in ('__biz','mid','idx','sn','chksm') if k in q})).geturl()


def same_article(d,content):
    title=ar.clean(content.get('title'),450)
    owner=ar.clean(content.get('account'),150)
    def key(t):return ar.norm(t).replace('…','...').replace('\u200d','')
    if not title or d.get('title') and key(d['title'])!=key(title):
        raise ValueError('原文标题与目录不符，已跳过，请核对链接。')
    if d.get('account') and owner and key(owner)!=key(d['account']):
        raise ValueError('原文与所选公众号不符，已跳过。')
    if d.get('channel') and accounts.book_from_url(d['url']) not in ('',d['channel']):
        raise ValueError('原文链接与公众号编号不符。')
    meta=dict(title=title,account=owner or d.get('account',''),day=d.get('day') or ar.day(content.get('date')),
              url=permalink(d['url']))
    return meta,content['blocks']


class Browser:
    """A separate Windows viewer with standard pipes. Never imports cookies or drives verification."""
    def __init__(self):
        self.proc=None
        self.lock=threading.Lock()

    def close(self):
        with self.lock:
            p=self.proc
            if p and p.poll() is None:
                try:
                    p.stdin.write('quit\n')
                    p.stdin.flush()
                except (ValueError,OSError):pass

    def read(self,d,waiting,stop):
        with self.lock:
            if stop.is_set():raise Pause('已暂停。')
            if self.proc is None:
                helper=Path(__file__).parent/'wordview'/'ReaderWindow.exe'
                self.proc=subprocess.Popen([str(helper),str(lib.DB.parent)],stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,encoding='utf-8',bufsize=1,cwd=helper.parent)
            p=self.proc
        try:
            p.stdin.write(permalink(d['url'])+'\n')
            p.stdin.flush()
            while True:
                line=p.stdout.readline(28*1024*1024).strip()
                if not line:raise Pause('阅读窗口已关闭，已保留完成的文件。可继续下载。')
                if line=='error':raise Pause('阅读窗口初始化失败，请检查 Microsoft Edge WebView2 运行时，或转换已保存的网页。')
                if line=='skip':raise ValueError('已在阅读窗口跳过。')
                if line=='wait':
                    waiting()
                    continue
                return same_article(d,json.loads(line))
        except (BrokenPipeError,OSError,UnicodeError,json.JSONDecodeError):
            raise Pause('阅读窗口已关闭或正文过大，已暂停。') from None


def saved_page(raw):
    # Never navigate, run script or follow references in local archives.
    images={}
    location=''
    html=raw
    if re.search(br'(?im)^Content-Type:\s*multipart/related',raw[:8192]):
        mail=BytesParser(policy=policy.default).parsebytes(raw)
        html=None
        for part in mail.walk():
            mime=part.get_content_type()
            url=str(part.get('Content-Location','')).strip()
            if mime=='text/html' and html is None:
                html=part.get_payload(decode=True)
                location=url
            if mime.startswith('image/'):
                data=part.get_payload(decode=True)
                if not data or len(data)>MAX_IMAGE:continue
                if url:images[url]=data
                if part.get('Content-ID'):images['cid:'+str(part['Content-ID']).strip('<>')]=data
        if not html:raise ValueError('网页存档没有 HTML 正文。')
    s=BeautifulSoup(ar.decode(html),'html.parser')
    for node in s.select('script,style,template,noscript,button,form,input,[hidden],[aria-hidden="true"]'):
        node.decompose()
    for node in s.select('[style]'):
        if node.attrs and re.search(r'(?:^|;)\s*(?:display:\s*none|visibility:\s*hidden|opacity:\s*0(?:\.0+)?)\s*(?:!important)?\s*(?:;|$)',node.get('style',''),re.I):
            node.decompose()
    body=s.select_one('#js_content')
    if not body or s.select_one('#js_pay_area, #js_pay_content, #js_verify, .pay_reading_area, #verify_container'):
        raise ValueError('未找到可见的微信正文，请保存完整公开文章页。')
    def field(*selectors):
        for selector in selectors:
            el=s.select_one(selector)
            if el:
                text=el.get('content') or el.get_text('',strip=True)
                if text:return text
        return ''
    title=field('#activity-name','meta[property="og:title"]','title')
    if not title:raise ValueError('网页缺少文章标题。')
    meta=dict(title=ar.clean(title,450),account=ar.clean(field('#js_name','#profileBt a','#js_profile_qrcode strong'),150),
        day=ar.day(field('#publish_time','meta[property="article:published_time"]')),
        url=permalink(field('meta[property="og:url"]')) or permalink(location))
    pieces=[]
    buf=[]
    def flush():
        t=re.sub(r'\s+',' ',''.join(buf)).strip()
        if t:pieces.append(['text',t])
        buf.clear()
    def walk(node):
        if isinstance(node,Comment):return
        if isinstance(node,NavigableString):
            buf.append(str(node));return
        tag=node.name
        if tag=='img':
            flush()
            choices=[node.get('src',''),node.get('data-src','')]
            inline=next((u for u in choices if u in images or u.startswith('data:image/')),None)
            pieces.append(['image',inline or choices[-1] or choices[0]])
            return
        if tag in ('audio','video','iframe','mpvideo','mpvoice','mpaudio'):
            flush();pieces.append(['media','']);return
        block=tag in ('br','p','div','section','article','h1','h2','h3','h4','h5','h6','li','tr','pre','hr','blockquote','figure','figcaption')
        if block:flush()
        if tag in ('td','th'):buf.append('  ')
        for child in node.children:walk(child)
        if block:flush()
    walk(body)
    flush()
    return meta,pieces,images


def public_image(src):
    if src.startswith('//'):src='https:'+src
    p=urlsplit(src)
    if p.scheme not in ('http','https') or p.netloc.lower() not in CDNS:
        raise ValueError('非公开微信图片地址。')
    with requests.get(p._replace(scheme='https',fragment='').geturl(),timeout=(5,12),stream=True,allow_redirects=False) as r:
        if r.status_code!=200 or not r.headers.get('Content-Type','').lower().startswith('image/'):
            raise ValueError('图片不可用。')
        chunks=bytearray()
        for chunk in r.iter_content(65536):
            chunks.extend(chunk)
            if len(chunks)>MAX_IMAGE:raise ValueError('图片过大。')
        return bytes(chunks)


class Images:
    def __init__(self,stop):
        self.stop=stop
        self.cache=OrderedDict()
        self.size=0

    def fetch(self,src,local=None):
        if self.stop.is_set():raise Pause('已暂停，当前文章将在继续时重新处理。')
        if src.startswith('data:image/') and ';base64,' in src[:80]:
            data=base64.b64decode(re.sub(r'\s+','',src.split(',',1)[1]),validate=True)
        elif local is not None:
            data=local[src]
        else:
            if src in self.cache:
                self.cache.move_to_end(src)
                return self.cache[src]
            if self.stop.wait(.45):raise Pause('已暂停。')
            data=public_image(src)
        if len(data)>MAX_IMAGE:raise ValueError('图片过大。')
        out=word_doc.picture(data)
        if local is None and len(src)<4096:
            self.cache[src]=out
            self.size+=len(out[0])
            while self.size>48*1024**2:
                self.size-=len(self.cache.popitem(last=False)[1][0])
        return out
