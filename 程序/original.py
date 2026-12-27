"""Resolve a catalog item to the publisher's own URL. Never synthesize a WeChat short link."""
import json
import re
import time
import threading
from urllib.parse import urlsplit,parse_qs,urlencode
import accounts
import articles as ar
import directory
import library as lib
import sync_engine
from reader import client

lock=threading.RLock()
tasks={}
link_lock=threading.Lock()
last_call=0

def link_status(bid):
    with lib.session() as db:
        d=sync_engine.job(db,bid)
        if not d: raise ValueError('未找到公众号。')
        return dict(running=bid in tasks,total=d['total'],links=d['links'],note=d['linksnote'])

def set_note(bid,note):
    with lib.session(True) as db:
        db.execute('UPDATE channels SET linksnote=? WHERE id=?',(note,bid))

def validated_link(bid,rid,name,title,data):
    review=data.get('review') or {}
    if review.get('reviewId') and review['reviewId']!=rid: raise ValueError('文章标识不匹配，已暂停。')
    if review.get('bookId') and str(review['bookId'])!=bid: raise ValueError('公众号标识不匹配，已暂停。')
    meta=review.get('mpInfo') or {}
    link=ar.article_url(meta.get('doc_url'))
    if not link: return ''
    account=accounts.book_from_url(link)
    if account and account!=bid:raise ValueError('原文链接与公众号不匹配。')
    if not account and ar.norm(meta.get('mp_name'))!=ar.norm(name):raise ValueError('无法核实原文的公众号身份。')
    if not review.get('reviewId') and ar.norm(meta.get('title'))!=ar.norm(title):raise ValueError('标题已变化，无法核实原文。')
    p=urlsplit(link)
    q=parse_qs(p.query)
    if p.path.startswith('/s/'):return p._replace(query='').geturl()
    if '__biz' in q and 'mid' in q:
        return p._replace(query=urlencode({k:q[k][0] for k in ('__biz','mid','idx','sn','chksm') if k in q})).geturl()
    return ''

def lookup(bid,doc):
    global last_call
    with link_lock:
        with lib.session() as db:
            entry=db.execute('SELECT review FROM entries WHERE channel=? AND doc=?',(bid,doc)).fetchone()
            if not entry:raise ValueError('未找到此号下的文章记录。')
            d=lib.load(db,[doc])[0]
        if d['url'] and 'signature=' not in d['url']:return d
        rid=entry[0]
        if not rid.startswith(bid+'_'): raise ValueError('文章编号不匹配。')
        directory.initialize()
        time.sleep(max(0,2.2-(time.monotonic()-last_call)))
        last_call=time.monotonic()
        data=client.get('/review/single',dict(reviewId=rid,commentsCount=0,commentsDirection=0,likesCount=0,likesDirection=0,synckey=0))
        url=validated_link(bid,rid,d['account'],d['title'],data)
        if not url: return None
        with lib.session(True) as db:
            d=lib.load(db,[doc])[0]
            if not d['url'] or 'signature=' in d['url']:
                d.update(url=url,updated=lib.now())
                lib.save(db,doc,{k:v for k,v in d.items() if k!='id'})
        return d

def worker(bid,event):
    misses=set()
    try:
        while not event.is_set():
            with lib.session() as db:
                remaining=db.execute("""SELECT doc FROM entries JOIN docs ON id=doc
                    WHERE channel=? AND (json_extract(body,'$.url')='' OR instr(json_extract(body,'$.url'),'signature=')>0)
                    ORDER BY ts DESC""",(bid,)).fetchall()
            todo=[i for i, in remaining if i not in misses]
            if not todo:
                if bid in sync_engine.active:
                    event.wait(5); continue
                set_note(bid,('已核对现有目录。' if not misses else '有 %d 篇未返回原文链接。'%len(misses)))
                return
            d=lookup(bid,todo[0])
            if d is None:
                misses.add(todo[0])
                if len(misses)>=3:raise ValueError('有多篇未返回可核对的链接，已暂停。')
            if event.wait(1.6): break
        set_note(bid,'已暂停补全原文链接。')
    except Exception as e:
        set_note(bid,str(e)[:150] if isinstance(e,ValueError) else '暂时无法读取原文，请稍后继续。')
    finally:
        with lock:tasks.pop(bid,None)

def dispatch(route,a):
    bid=a.get('id','')
    if route=='resolve':
        d=lookup(bid,int(a['doc']))
        if not d:raise ValueError('来源没有返回可核对的微信原文链接。')
        return dict(doc=d)
    if route=='links':
        with lock:
            if a.get('action')=='start' and bid not in tasks:
                directory.initialize()
                if tasks:raise ValueError('已有其他账号正在补全链接。')
                link_status(bid)
                signal=threading.Event()
                tasks[bid]=signal
                set_note(bid,'正在逐篇核对原文链接。')
                threading.Thread(target=worker,args=(bid,signal),daemon=True).start()
            elif a.get('action')=='pause' and bid in tasks:tasks[bid].set()
            return link_status(bid)
    raise ValueError('不支持该操作。')
