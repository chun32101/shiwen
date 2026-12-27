"""Public-account storage, independent of article keywords and article search results."""
import accounts
import articles as ar
import library as lib

def init():
    with lib.session(True) as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS channels (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, intro TEXT, updated TEXT, phase TEXT,
            cursor INTEGER DEFAULT 0, pages INTEGER DEFAULT 0, empties INTEGER DEFAULT 0,
            message TEXT, scan INTEGER DEFAULT 1, lastreq REAL DEFAULT 0, linksnote TEXT DEFAULT '',
            dups INTEGER DEFAULT 0, lastlen INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS entries (
            channel TEXT, review TEXT, doc INTEGER, ts INTEGER, scan INTEGER,
            PRIMARY KEY(channel,review)
        );
        CREATE INDEX IF NOT EXISTS channel_doc ON entries(channel,doc);
        CREATE INDEX IF NOT EXISTS channel_time ON entries(channel,ts DESC);
        CREATE TABLE IF NOT EXISTS recent_sync (
            channel TEXT PRIMARY KEY, scan INTEGER, quick INTEGER, caught INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS discoveries (
            channel TEXT, scan INTEGER, doc INTEGER, PRIMARY KEY(channel,doc)
        );
        ''')
        cols={r[1] for r in db.execute('PRAGMA table_info(channels)')}
        if 'dups' not in cols:
            db.execute('ALTER TABLE channels ADD COLUMN dups INTEGER DEFAULT 0')
        if 'lastlen' not in cols:
            db.execute('ALTER TABLE channels ADD COLUMN lastlen INTEGER DEFAULT 0')

def known(bid):
    with lib.session() as db:
        r=db.execute('SELECT id,name,intro FROM channels WHERE id=?',(bid,)).fetchone()
    return dict(zip(['id','name','intro'],r)) if r else None

def parse(item,info):
    data=item.get('mpInfo') or {}
    if not isinstance(data,dict):raise ValueError('目录结构变化，已暂停。')
    title=ar.clean(data.get('title') or item.get('title'),450)
    rid=ar.clean(item.get('reviewId'),260)
    if not rid or not title: raise ValueError('部分记录缺少标题或文章编号，请稍后继续。')
    if not rid.startswith(info['id']+'_'):raise ValueError('目录条目与所选公众号不一致，已暂停。')
    ts=int(data.get('time') or item.get('createTime') or 0)
    if ts>10**11:ts//=1000
    link=ar.article_url(data.get('doc_url') or item.get('url'))
    if link and accounts.book_from_url(link) not in ('',info['id']):raise ValueError('原文链接对应其他公众号，已停止。')
    if item.get('bookId') and str(item['bookId'])!=info['id']:raise ValueError('公众号身份不一致。')
    return rid,ts,ar.row(dict(title=title,day=ts,account=info['name'],url=link,summary=ar.clean(data.get('digest') or data.get('desc') or data.get('summary'),600)))

def save_entry(db,info,entry,scan):
    bid=info['id']
    rid,ts,raw=entry
    old=db.execute('SELECT doc FROM entries WHERE channel=? AND review=?',(bid,rid)).fetchone()
    if old:
        doc=old[0]
        db.execute('UPDATE entries SET scan=? WHERE channel=? AND review=?',(scan,bid,rid))
        return doc
    # Two distinct review IDs may legitimately have the same title on the same day.
    idx,d=lib.find(db,raw)
    if idx and db.execute('SELECT 1 FROM entries WHERE doc=?',(idx,)).fetchone():
        idx=None
    if idx is None:
        d={**raw,'origin':'微信读书目录','ref':'','marked':False,'readFrom':'','readTime':'','updated':lib.now(),'manual':[]}
    else:
        for key in ['day','title','account','url','summary']:
            if raw[key] and (not d[key] or key in ('day','account','title')):d[key]=raw[key]
        if 'signature=' in d['url'] or accounts.book_from_url(d['url']) not in ('',bid): d['url']=''
    d.update(channel=bid,review=rid)
    idx=lib.save(db,idx,d)
    db.execute('INSERT INTO entries(channel,review,doc,ts,scan) VALUES(?,?,?,?,?)',(bid,rid,idx,ts,scan))
    return idx
