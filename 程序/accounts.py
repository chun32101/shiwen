"""Find a public account in WeRead and keep exact book IDs separate from generic search."""
from urllib.parse import urlsplit,parse_qs
import re
import base64
import threading
import articles as ar
from reader import client

ID=re.compile(r'MP_WXS_\d{4,22}$')
picks={}
pick_lock=threading.Lock()

def book_from_url(url):
    try:
        p=urlsplit(url)
        if p.hostname!='mp.weixin.qq.com': return ''
        raw=parse_qs(p.query).get('__biz',[''])[0].replace(' ','+')
        n=base64.b64decode(raw+'='*(-len(raw)%4),validate=True).decode('ascii')
        if ID.fullmatch('MP_WXS_'+n): return 'MP_WXS_'+n
    except (ValueError,TypeError): pass
    return ''

def account(raw):
    b=raw.get('bookInfo') or raw.get('book') or raw
    bid=str(b.get('bookId',''))
    title=ar.clean(b.get('title') or b.get('mpName') or b.get('name'),120)
    if ID.fullmatch(bid) and title:
        return dict(id=bid,name=title,intro=ar.clean(b.get('intro') or b.get('description'),260),author=ar.clean(b.get('author'),80))
    return None

def find(query):
    name=ar.clean(query,3000).strip('【】「」『』[] ').strip()
    if not name: raise ValueError('请填写公众号名称。')
    bid=book_from_url(name) if '://' in name else name
    if ID.fullmatch(bid):
        data=client.get('/book/info',{'bookId':bid})
        books=[data]
    else:
        if '://' in name or len(name)>90:
            raise ValueError('请填写公众号名称，或粘贴含 __biz 的微信原文长链接。')
        data=client.get('/store/search',{'keyword':name,'scope':2,'count':20,'maxIdx':0})
        books=data.get('books',[])
    out={}
    for item in books:
        if not isinstance(item,dict): continue
        candidate=account(item)
        if candidate:
            candidate['exact']=ar.norm(name)==ar.norm(candidate['name']) or candidate['id']==bid
            out[candidate['id']]=candidate
    results=sorted(out.values(),key=lambda b:not b['exact'])
    with pick_lock:
        picks.update(out)
    return dict(items=results,found=len(results),more=bool(data.get('hasMore')),returned=len(books))
