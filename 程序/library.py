import json
import hashlib
import os
import sqlite3
import re
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
import requests
import articles as ar

ROOT=Path(__file__).resolve().parent.parent
DB=ROOT/'数据'/'拾文.sqlite3'

def instance_id():
    # Different copies may run at once. Never reuse a different library's session.
    return hashlib.sha256(os.path.normcase(str(DB.resolve())).encode('utf-8')).hexdigest()

def now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')

def compact(o):
    return json.dumps(o,ensure_ascii=False,separators=(',',':'))

@contextmanager
def session(write=False):
    db=sqlite3.connect(DB,timeout=20)
    try:
        if write: db.execute('BEGIN IMMEDIATE')
        yield db
        db.commit()
    finally:
        db.close()

def init():
    DB.parent.mkdir(exist_ok=True,parents=True)
    with session() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS docs(id INTEGER PRIMARY KEY AUTOINCREMENT, urlkey TEXT, titlekey TEXT, body TEXT);
        CREATE INDEX IF NOT EXISTS by_url ON docs(urlkey);
        CREATE INDEX IF NOT EXISTS by_title ON docs(titlekey);
        CREATE TABLE IF NOT EXISTS recent(kind TEXT, term TEXT, stamp TEXT, ids TEXT, label TEXT, PRIMARY KEY(kind,term));
        ''')

def stats(db):
    n,m=db.execute("SELECT count(*),sum(json_extract(body,'$.marked')) FROM docs").fetchone()
    recent=[dict(kind=k,term=t,time=s,size=len(json.loads(ids))) for k,t,s,ids in db.execute(
        "SELECT kind,term,stamp,ids FROM recent WHERE kind='search' ORDER BY stamp DESC,rowid DESC LIMIT 10")]
    return dict(total=n,marked=m or 0,recent=recent)

def load(db,ids=None,marked=False):
    if ids is None:
        return [dict(json.loads(b),id=i) for i,b in db.execute("SELECT id,body FROM docs "+("WHERE json_extract(body,'$.marked')=1 " if marked else "")+"ORDER BY id DESC")]
    ids=list(dict.fromkeys(map(int,ids)))
    docs={}
    for start in range(0,len(ids),500):
        chunk=ids[start:start+500]
        for i,b in db.execute('SELECT id,body FROM docs WHERE id IN ('+','.join('?' for _ in chunk)+')',chunk):
            docs[i]=dict(json.loads(b),id=i)
    return [docs[i] for i in ids if i in docs]

def find(db,a):
    url=ar.link_key(a['url'])
    if url:
        hit=db.execute('SELECT id,body FROM docs WHERE urlkey=? LIMIT 1',(url,)).fetchone()
        if hit: return hit[0],json.loads(hit[1])
    if not a['title']: return None,None
    candidates=[]
    for i,b in db.execute('SELECT id,body FROM docs WHERE titlekey=?',(ar.norm(a['title']),)):
        d=json.loads(b)
        if a['day'] and d['day'] and a['day']!=d['day']: continue
        if a['account'] and d['account'] and ar.norm(a['account'])!=ar.norm(d['account']): continue
        if url and d['url'] and 'signature=' not in d['url'] and 'signature=' not in url: continue
        if (not (a['account'] and d['account']) and (a['url'] or d['url']) and
            not (a['day'] and d['day'])): continue
        candidates.append((i,d))
    if len(candidates)==1: return candidates[0]
    return None,None

def save(db,i,d):
    vals=(ar.link_key(d['url']),ar.norm(d['title']),compact(d))
    if i is None: return db.execute('INSERT INTO docs(urlkey,titlekey,body) VALUES(?,?,?)',vals).lastrowid
    db.execute('UPDATE docs SET urlkey=?,titlekey=?,body=? WHERE id=?',vals+(i,))
    return i

def merge(db,records,origin,ref=''):
    stamp=now()
    ids=[]
    created=changed=0
    local=origin=='文件导入'
    for raw in records:
        a=ar.row(raw)
        if not a['title'] and not a['url']: continue
        i,old=find(db,a)
        if old is None:
            created+=1
            d={**a,'origin':origin,'ref':ref,'marked':False,'readFrom':'','readTime':'','updated':stamp,'manual':[]}
            if a['reads']: d.update(readFrom=origin,readTime=stamp)
            if local: d['manual']=[k for k in ar.METRICS if a[k]]
        else:
            d=old.copy()
            if d.get('channel') and a['url']:
                from accounts import book_from_url
                if book_from_url(a['url']) not in ('',d['channel']):
                    raise ValueError('文件中的文章链接与已保存的公众号不一致，请核实后再导入。')
            for k in ['account','day','title','summary']:
                if d.get('channel') and k!='summary' and d[k]: continue
                if a[k] and (local or not d[k]): d[k]=a[k]
            if d.get('channel') and 'signature=' in a['url']: a['url']=''
            if a['url'] and (not d['url'] or 'signature=' in d['url'] or ('signature=' not in a['url'] and local and not d.get('channel'))):
                d['url']=a['url']
            for k in ar.METRICS:
                if a[k] and (local or k not in d['manual']):
                    if local and k not in d['manual']: d['manual']=d['manual']+[k]
                    if k=='reads' and (d['reads']!=a[k] or d['readFrom']!=origin):
                        d.update(readFrom=origin,readTime=stamp)
                    d[k]=a[k]
            if d!=old: d['updated']=stamp; changed+=1
        ids.append(save(db,i,d))
    return list(dict.fromkeys(ids)),created,changed

def remember(db,kind,term,ids,label=''):
    db.execute('INSERT OR REPLACE INTO recent VALUES(?,?,?,?,?)',(kind,term,now(),compact(ids),label))
    db.execute("DELETE FROM recent WHERE rowid IN (SELECT rowid FROM recent WHERE kind='search' ORDER BY stamp DESC,rowid DESC LIMIT -1 OFFSET 40)")

def cached(db,kind,term):
    result=db.execute('SELECT stamp,ids,label FROM recent WHERE kind=? AND term=?',(kind,term)).fetchone()
    if result is None: return None
    t,ids,label=result
    return dict(time=t,rows=load(db,json.loads(ids)),label=label,cache=True,**stats(db))

def history(term):
    with session() as db:
        hit=cached(db,'search',term)
        if hit is None: raise ValueError('这次检索的记录已过期，可重新联网查询。')
        return hit

def fetch(kind,term='',refresh=False):
    rank=kind=='hot'
    if rank:
        term=''
        with session() as db:
            old=cached(db,kind,term)
            if old and not refresh: return old
    parts=list(dict.fromkeys(t.strip() for t in re.split('[,，、\n]',term) if t.strip())) if not rank else ['']
    if not parts or len(parts)>5 or any(len(p)>120 for p in parts):
        raise ValueError('请输入 1 到 5 组关键词，每组最多 120 个字，用逗号分隔。')
    issues=[]; batches=[]; label=''
    for part in parts:
        ref=ar.HOT if rank else ar.SEARCH+'?'+urlencode({'tab':'weixin_vertical','query':part,'s_from':'input'})
        try:
            if rank: items,label=ar.hot()
            else: items=ar.online(part)
            batches.append((items,ref))
        except requests.RequestException:
            issues.append((part+' ' if part else '')+'暂时无法连接来源，请检查网络或稍后再试。')
            break
        except ValueError as e:
            issues.append((part+' ' if part else '')+str(e))
            break
    with session(True) as db:
        if issues:
            old=cached(db,kind,term)
            if old and not any(b[0] for b in batches):
                return dict(old,warning=' '.join(issues)+' 已显示上次保存的结果。')
            if not batches: raise ValueError(' '.join(issues))
        ids=[]
        for items,ref in batches:
            found,_,_=merge(db,items,'墨鱼公开榜' if rank else '搜狗微信',ref)
            ids.extend(found)
        ids=list(dict.fromkeys(ids))
        if not issues and ids: remember(db,kind,term,ids,label)
        return dict(time=now(),label=label,rows=load(db,ids),warning=' '.join(issues),**stats(db))

def all_rows(marked=False):
    with session() as db:
        return dict(rows=load(db,marked=marked),**stats(db))

def commit(items):
    if not isinstance(items,list) or len(items)>ar.MAX_ROWS or not all(isinstance(a,dict) for a in items):
        raise ValueError('数据格式错误。')
    with session(True) as db:
        ids,added,changed=merge(db,items,'文件导入')
        if not ids: raise ValueError('没有可导入的文章。')
        return dict(rows=load(db,ids),added=added,changed=changed,**stats(db))

def edit(i,changes):
    with session(True) as db:
        record=db.execute('SELECT body FROM docs WHERE id=?',(int(i),)).fetchone()
        if not record: raise ValueError('该文章已不在文库，请刷新页面。')
        d=json.loads(record[0])
        if 'marked' in changes: d['marked']=bool(changes['marked'])
        import notebook as personal
        personal.update(d,changes)
        for k in ar.METRICS:
            if k not in changes: continue
            raw=ar.clean(changes[k])
            value=ar.metric(raw)[0]
            if raw and not value: raise ValueError(ar.LABELS[k]+'格式错误，请用整数、1.2万或 10万+ 等格式。')
            if d[k]==value: continue
            d[k]=value
            d['updated']=now()
            d['manual']=list((set(d['manual'])-{k})|({k} if value else set()))
            if k=='reads':
                d.update(readFrom='手动录入' if value else '',readTime=now() if value else '')
        if 'url' in changes and ar.clean(changes['url'])!=d['url']:
            url=ar.article_url(changes['url'])
            if not url: raise ValueError('只接受 mp.weixin.qq.com 的微信文章链接。')
            if d.get('channel'):
                from accounts import book_from_url
                if book_from_url(url) not in ('',d['channel']):
                    raise ValueError('链接中的公众号与当前目录不一致。')
            duplicate=db.execute('SELECT id FROM docs WHERE urlkey=? AND id!=?',(ar.link_key(url),i)).fetchone()
            if duplicate: raise ValueError('文库里已有这个链接，请在对应文章上修改。')
            d.update(url=url,updated=now())
        save(db,i,d)
        return dict(doc=dict(d,id=i),**stats(db))

def batch(values):
    if not isinstance(values,list) or not 1<=len(values)<=ar.MAX_ROWS:
        raise ValueError('请输入要补充的阅读量。')
    with session(True) as db:
        stamp=now()
        changed=[]
        for entry in values:
            i=int(entry['id'])
            count=ar.metric(entry['value'])[0]
            if not count:
                raise ValueError('第 '+str(entry['num'])+' 行阅读量格式不正确。请使用整数、1.2万或 10万+。')
            result=db.execute('SELECT body FROM docs WHERE id=?',(i,)).fetchone()
            if not result: raise ValueError('记录已变化，请刷新后重试。')
            d=json.loads(result[0])
            if d['reads']!=entry['prior']: raise ValueError('第 '+str(entry['num'])+' 行已在其他窗口更新。请刷新后重试。')
            if d['reads']!=count:
                d.update(reads=count,updated=stamp,readTime=stamp,readFrom='手动录入')
                if 'reads' not in d['manual']: d['manual'].append('reads')
                save(db,i,d)
                changed.append(i)
        return dict(rows=load(db,changed),**stats(db))

def remove_traces():
    with session(True) as db:
        db.execute("DELETE FROM recent WHERE kind='search'")
        return stats(db)

def delete(ids):
    if not isinstance(ids,list) or not 1<=len(ids)<=ar.MAX_ROWS or any(type(i)!=int or i<=0 for i in ids):
        raise ValueError('请选择 1 至 10,000 篇要移除的文章。')
    targets=list(dict.fromkeys(ids))
    gone=set(targets)
    removed=0
    with session(True) as db:
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for start in range(0,len(targets),500):
            chunk=targets[start:start+500]
            marks=','.join('?' for _ in chunk)
            if 'entries' in tables:
                db.execute(f'DELETE FROM entries WHERE doc IN ({marks})',chunk)
            if 'discoveries' in tables:
                db.execute(f'DELETE FROM discoveries WHERE doc IN ({marks})',chunk)
            removed+=db.execute(f'DELETE FROM docs WHERE id IN ({marks})',chunk).rowcount
        for kind,term,raw_ids in db.execute('SELECT kind,term,ids FROM recent').fetchall():
            try:
                old=json.loads(raw_ids)
                new=[x for x in old if x not in gone]
                if len(new)!=len(old):
                    db.execute('UPDATE recent SET ids=? WHERE kind=? AND term=?',(compact(new),kind,term))
            except (ValueError,TypeError):
                pass
        return dict(deleted=removed,**stats(db))
