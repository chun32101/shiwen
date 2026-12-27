"""Sequential, resumable directory scans with duplicate-page recovery and multi-account quick-sync queue."""
import threading
import time
import json
import archive_store as source
import archive_jobs as store
import directory
import library as lib
import accounts
from reader import client

INTERVAL=75
ACCOUNT_GAP=12
STOP_ERRORS=('-2012','-2014','-2041','登录已失效','重新扫码','暂时限制','未开放本次访问')

guard=threading.RLock()
active={}

queue_lock=threading.RLock()
queue_stop=threading.Event()
queue_state=dict(phase='idle',ids=[],done=[],failed=[],current='',currentName='',message='',started='',total=0)

def _ensure_cols(db):
    cols={r[1] for r in db.execute('PRAGMA table_info(channels)')}
    if 'dups' not in cols:
        db.execute('ALTER TABLE channels ADD COLUMN dups INTEGER DEFAULT 0')
    if 'lastlen' not in cols:
        db.execute('ALTER TABLE channels ADD COLUMN lastlen INTEGER DEFAULT 0')

def job(db,bid):
    cur=db.execute('SELECT * FROM channels WHERE id=?',(bid,))
    row=cur.fetchone()
    if not row:return None
    d=dict(zip([c[0] for c in cur.description],row))
    d.setdefault('dups',0)
    d.setdefault('lastlen',0)
    d['dups']=int(d['dups'] or 0)
    d['lastlen']=int(d['lastlen'] or 0)
    # Recognize legacy v2.3 paused duplicate rows before the first new sync page.
    if d['phase']=='paused' and not d['dups'] and '重复记录' in (d.get('message') or ''):
        d['dups']=1
    meta=db.execute('SELECT quick,caught FROM recent_sync WHERE channel=? AND scan=?',(bid,d['scan'])).fetchone()
    d.update(quick=bool(meta and meta[0]),caught=bool(meta and meta[1]))
    d['added']=db.execute('SELECT count(*) FROM discoveries WHERE channel=? AND scan=?',(bid,d['scan'])).fetchone()[0]
    stat=db.execute("""SELECT count(*), min(NULLIF(json_extract(body,'$.day'),'')),max(NULLIF(json_extract(body,'$.day'),'')),
     sum(CASE WHEN json_extract(body,'$.url')!='' AND instr(json_extract(body,'$.url'),'signature=')=0 THEN 1 ELSE 0 END),
     sum(CASE WHEN scan=? THEN 1 ELSE 0 END) FROM entries JOIN docs ON entries.doc=docs.id WHERE channel=?""",(d['scan'],bid)).fetchone()
    d.update(total=stat[0],first=stat[1] or '',last=stat[2] or '',links=stat[3] or 0,scanned=stat[4] or 0)
    if d['phase']=='running' and bid not in active:
        d.update(phase='paused',message='上次同步中断，已保留进度。')
    d['wait']=max(0,int(INTERVAL+d['lastreq']-time.time())) if d['phase']=='running' else 0
    return d

def status(bid,show=False):
    with lib.session() as db:
        data=job(db,bid)
        if data is None:raise ValueError('还未开始同步这个公众号。')
        if not show:return data
        ids=[r[0] for r in db.execute('SELECT doc FROM entries WHERE channel=? ORDER BY ts DESC,doc',(bid,))]
        recent={r[0] for r in db.execute('SELECT doc FROM discoveries WHERE channel=? AND scan=?',(bid,data['scan']))}
        docs=lib.load(db,ids)
        for d in docs:d['isNew']=d['id'] in recent
        return dict(channel=data,rows=docs,queue=queue_status(),**lib.stats(db))

def list_channels():
    with lib.session() as db:
        lst=[job(db,i) for i, in db.execute('SELECT id FROM channels ORDER BY updated DESC')]
        return dict(items=lst,logged=client.status()['logged'],queue=queue_status(),**lib.stats(db))

def state(bid,phase,msg):
    with lib.session(True) as db:
        db.execute('UPDATE channels SET phase=?,message=?,updated=? WHERE id=?',(phase,msg,lib.now(),bid))

def save_page(info,data,offset,when):
    bid=info['id']
    items=data['data']
    parsed=[store.parse(i,info) for i in items]
    with lib.session(True) as db:
        _ensure_cols(db)
        old=job(db,bid)
        if old['cursor']!=offset:raise ValueError('进度已变动，请刷新页面。')
        scan=old['scan']
        before=old['scanned']
        overlap=set()
        for entry in parsed:
            previous=db.execute('SELECT scan FROM entries WHERE channel=? AND review=?',(bid,entry[0])).fetchone()
            doc=store.save_entry(db,info,entry,scan)
            if previous and previous[0]<scan:overlap.add(doc)
            elif not previous and scan>1:
                db.execute('INSERT OR IGNORE INTO discoveries(channel,scan,doc) VALUES(?,?,?)',(bid,scan,doc))
        unique=db.execute('SELECT count(*) FROM entries WHERE channel=? AND scan=?',(bid,scan)).fetchone()[0]
        empties=0 if items else old['empties']+1
        dups=0
        lastlen=0
        phase='running'
        if items and before==unique:
            dups=(old['dups'] or 0)+1
            lastlen=len(items)
            phase='paused'
            msg=f'本页返回了 {len(items)} 条重复记录，暂无新文章（游标 {offset}，已重复 {dups} 次）。可选择跳过此页继续、标记暂告结束或全量复查。'
        elif data.get('hasMore') in (0,False) and unique:
            phase='end';msg='来源已标记为最后一页。'
        elif old['quick'] and len(overlap)>=3:
            phase='end';msg='本页已有至少 3 篇收录过的文章，已停止查新。要核对更早的记录，请选择全量复查。'
            db.execute('UPDATE recent_sync SET caught=1 WHERE channel=?',(bid,))
        elif empties>=2:
            phase='end' if unique else 'empty'
            msg='目录末尾已连续两次返回空页。' if unique else '来源未返回可见目录。请在微信读书核对是否有文章。'
        elif empties:
            msg='首次返回空页，正在等待复核末页。'
        else:
            msg='已保存第 %d 页，继续读取更早文章。'%(old['pages']+1)
        next_cursor=offset+(len(items) if phase!='paused' else 0)
        next_pages=old['pages']+(1 if items and phase!='paused' else 0)
        db.execute('''UPDATE channels SET updated=?,phase=?,cursor=?,pages=?,empties=?,message=?,lastreq=?,dups=?,lastlen=? WHERE id=?''',
                   (lib.now(),phase,next_cursor,next_pages,empties,msg,when,dups,lastlen,bid))
        return phase=='running'

def worker(info,event):
    bid=info['id']
    try:
        while not event.is_set():
            d=status(bid)
            if event.wait(max(0,INTERVAL+d['lastreq']-time.time())):break
            when=time.time()
            with lib.session(True) as db:
                db.execute('UPDATE channels SET lastreq=? WHERE id=?',(when,bid))
            data=source.request_page(bid,d['cursor'])
            if not save_page(info,data,d['cursor'],when):return
        state(bid,'paused','已暂停，可从当前进度继续。')
    except Exception as err:
        msg=str(err) if isinstance(err,ValueError) and not isinstance(err,json.JSONDecodeError) else '无法继续读取，请检查网络或稍后继续。'
        state(bid,'paused',msg[:160])
    finally:
        with guard:active.pop(bid,None)

def start(bid,restart,quick=False):
    info=source.account_for(bid)
    directory.initialize()
    with guard:
        if bid in active:return status(bid)
        if active:raise ValueError('请先暂停当前公众号，再同步其他公众号。')
        with lib.session(True) as db:
            _ensure_cols(db)
            current=job(db,bid)
            if current and current['phase']=='end' and not restart: return current
            if current is None:
                db.execute('INSERT INTO channels(id,name,intro,updated,phase,message,dups,lastlen) VALUES(?,?,?,?,?,?,0,0)',
                           (bid,info['name'],info.get('intro',''),lib.now(),'running','正在读取第一批文章…'))
            else:
                if restart or current['phase']=='empty':
                    db.execute('UPDATE channels SET cursor=0,pages=0,empties=0,scan=scan+1,dups=0,lastlen=0 WHERE id=?',(bid,))
                    db.execute('INSERT OR REPLACE INTO recent_sync(channel,scan,quick,caught) VALUES(?,?,?,0)',
                        (bid,current['scan']+1,int(quick and current['phase']=='end')))
                db.execute('UPDATE channels SET updated=?,name=?,phase=?,message=?,dups=0,lastlen=0 WHERE id=?',
                           (lib.now(),info['name'],'running','正在读取历史目录…',bid))
        e=threading.Event()
        active[bid]=e
        threading.Thread(target=worker,args=(info,e),daemon=True).start()
    return status(bid)

def skip_duplicate(bid):
    with guard:
        if bid in active:return status(bid)
        if active:raise ValueError('请先暂停当前公众号，再继续其他公众号。')
        with lib.session(True) as db:
            _ensure_cols(db)
            current=job(db,bid)
            if not current:raise ValueError('还未开始同步这个公众号。')
            if current['phase']!='paused' or not current['dups']:
                raise ValueError('当前没有待跳过的重复页。')
            step=current['lastlen'] if current['lastlen']>0 else 50
            new_cursor=current['cursor']+step
            db.execute('UPDATE channels SET cursor=?,dups=0,lastlen=0,empties=0,updated=?,message=? WHERE id=?',
                       (new_cursor,lib.now(),f'已跳过重复页（游标推进至 {new_cursor}），准备继续同步。',bid))
    return start(bid,False,False)

def mark_end(bid):
    with guard:
        if bid in active:raise ValueError('请先暂停当前同步，再标记结束。')
        with lib.session(True) as db:
            _ensure_cols(db)
            current=job(db,bid)
            if not current:raise ValueError('还未开始同步这个公众号。')
            db.execute('UPDATE channels SET phase=?,dups=0,lastlen=0,empties=0,updated=?,message=? WHERE id=?',
                       ('end',lib.now(),'已手动标记暂告结束（末页返回重复记录）。如需重新核对请选择全量复查。',bid))
    return status(bid)

def queue_status():
    with queue_lock:
        return dict(
            phase=queue_state['phase'],
            ids=list(queue_state['ids']),
            done=list(queue_state['done']),
            failed=[dict(x) for x in queue_state['failed']],
            current=queue_state['current'],
            currentName=queue_state['currentName'],
            message=queue_state['message'],
            started=queue_state['started'],
            total=queue_state['total'],
        )

def _queue_worker(targets):
    try:
        for idx,item in enumerate(targets):
            if queue_stop.is_set():
                with queue_lock:
                    queue_state.update(phase='paused',current='',currentName='',message='查新队列已暂停。')
                return
            bid,name=item['id'],item['name']
            if idx>0:
                with queue_lock:
                    queue_state.update(current=bid,currentName=name,message=f'等待 {ACCOUNT_GAP} 秒后查新：{name}')
                if queue_stop.wait(ACCOUNT_GAP):
                    with queue_lock:
                        queue_state.update(phase='paused',current='',currentName='',message='查新队列已暂停。')
                    return
            with queue_lock:
                queue_state.update(current=bid,currentName=name,message=f'正在查新（{idx+1}/{len(targets)}）：{name}')
            try:
                start(bid,restart=True,quick=True)
            except Exception as exc:
                msg=str(exc)[:140]
                with queue_lock:
                    queue_state['failed'].append(dict(id=bid,name=name,message=msg))
                    if any(tok in msg for tok in STOP_ERRORS):
                        queue_state.update(phase='paused',current='',currentName='',message=f'因授权或访问限制停止：{msg}')
                        return
                continue
            while True:
                with guard:
                    running=bid in active
                if not running:break
                if queue_stop.wait(0.5):
                    with guard:
                        if bid in active:active[bid].set()
                    while True:
                        with guard:
                            if bid not in active:break
                        time.sleep(0.1)
                    with queue_lock:
                        queue_state.update(phase='paused',current='',currentName='',message=f'已暂停查新队列（停止于：{name}）。')
                    return
            st=status(bid)
            if st['phase']=='end':
                with queue_lock:
                    queue_state['done'].append(bid)
            else:
                msg=st.get('message') or '未完成'
                with queue_lock:
                    queue_state['failed'].append(dict(id=bid,name=name,message=msg))
                    if any(tok in msg for tok in STOP_ERRORS):
                        queue_state.update(phase='paused',current='',currentName='',message=f'因授权或访问限制停止（{name}）：{msg}')
                        return
        with queue_lock:
            done_n=len(queue_state['done'])
            fail_n=len(queue_state['failed'])
            queue_state.update(phase='done',current='',currentName='',
                message=f'查新队列已完成：成功 {done_n} 个'+ (f'，需留意 {fail_n} 个' if fail_n else '')+'。')
    except Exception as exc:
        with queue_lock:
            queue_state.update(phase='paused',current='',currentName='',message='查新队列异常中止：'+str(exc)[:120])

def queue_start(ids=None):
    directory.initialize()
    with queue_lock:
        if queue_state['phase']=='running':
            return queue_status()
    with guard:
        if active:raise ValueError('请先暂停当前正在同步的公众号，再启动批量查新。')
    with lib.session() as db:
        all_channels=[job(db,i) for i, in db.execute('SELECT id FROM channels ORDER BY updated ASC')]
    if ids is not None:
        if not isinstance(ids,list) or not ids:
            raise ValueError('请选择至少一个公众号。')
        lookup={c['id']:c for c in all_channels}
        targets=[]
        for raw in ids:
            bid=str(raw)
            if not accounts.ID.fullmatch(bid) or bid not in lookup:
                raise ValueError('存在无效或未保存的公众号编号。')
            if bid not in {t['id'] for t in targets}:
                targets.append(lookup[bid])
    else:
        targets=[c for c in all_channels if c['phase']=='end']
    if not targets:
        raise ValueError('暂无已完成目录可一键查新（暂停中的账号请先手动继续或标记结束）。')
    with queue_lock:
        queue_stop.clear()
        queue_state.update(
            phase='running',
            ids=[t['id'] for t in targets],
            done=[],
            failed=[],
            current=targets[0]['id'],
            currentName=targets[0]['name'],
            message=f'准备顺序查新 {len(targets)} 个公众号…',
            started=lib.now(),
            total=len(targets),
        )
    threading.Thread(target=_queue_worker,args=(targets,),daemon=True).start()
    return queue_status()

def queue_pause():
    with queue_lock:
        if queue_state['phase']!='running':
            return queue_status()
        queue_stop.set()
        cur=queue_state['current']
    with guard:
        if cur and cur in active:
            active[cur].set()
    return queue_status()

def dispatch(route,a):
    bid=str(a.get('id') or '')
    if route=='list':return list_channels()
    if route=='status':return status(bid)
    if route=='articles':return status(bid,True)
    if route=='lookup':
        directory.initialize()
        return accounts.find(a.get('query'))
    if route=='start':return start(bid,a.get('restart') is True,a.get('quick') is True)
    if route=='pause':
        with guard:
            if bid in active:active[bid].set()
        return status(bid)
    if route=='skip':return skip_duplicate(bid)
    if route=='mark_end':return mark_end(bid)
    if route=='queue':
        action=a.get('action','status')
        if action=='start':return queue_start(a.get('ids'))
        if action=='pause':return queue_pause()
        if action=='status':return queue_status()
        raise ValueError('不支持的队列操作。')
    import original
    return original.dispatch(route,a)
