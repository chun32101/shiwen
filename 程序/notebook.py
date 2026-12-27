"""Personal reading data. Never sent to remote sources or included in public exports."""
import json
import io
import sqlite3
import zipfile
import articles as ar
import library as lib
import unicodedata


def labels(items):
    if not isinstance(items,list):
        raise ValueError('标签格式不正确。')
    out={}
    for item in items:
        value=unicodedata.normalize('NFKC',ar.clean(item)).strip('# ')
        if not value:continue
        if len(value)>24 or any(t in value for t in (',','，','、',';','；')):
            raise ValueError('单个标签最多 24 个字。多个标签用逗号隔开。')
        out.setdefault(ar.norm(value),value)
    if len(out)>20:raise ValueError('每篇最多 20 个标签。')
    return list(out.values())


def update(d,changes):
    required={'state','tags','addTags','note'}
    if not required.intersection(changes):return
    if changes.get('version',-1)!=d.get('memoVersion',0):
        raise ValueError('有文章已在其他页面修改，请刷新后再操作。本次修改未保存。')
    new={}
    if 'state' in changes:
        state=changes['state']
        if state not in ('unread','later','read'):raise ValueError('阅读状态无效。')
        new['state']=state
    if 'tags' in changes:new['tags']=labels(changes['tags'])
    if 'addTags' in changes:new['tags']=labels(d.get('tags',[])+labels(changes['addTags']))
    if 'note' in changes:
        note=changes['note']
        if not isinstance(note,str) or len(note)>5000: raise ValueError('笔记最多 5000 个字。')
        new['note']=note.replace('\x00','').strip()
    if any(d.get(k)!=v for k,v in new.items()):
        d.update(new,updated=lib.now(),memoVersion=d.get('memoVersion',0)+1)


def organize(items):
    if not isinstance(items,list) or not 1<=len(items)<=ar.MAX_ROWS:
        raise ValueError('每次可整理 1 至 10,000 篇文章。')
    ids=[int(x['id']) for x in items]
    if len(set(ids))!=len(ids):raise ValueError('有重复文章，请刷新后重试。')
    with lib.session(True) as db:
        docs=lib.load(db,ids)
        if len(docs)!=len(items):raise ValueError('文章已变化，请刷新重试。')
        for d,changes in zip(docs,items):
            i=d.pop('id')
            update(d,changes)
            lib.save(db,i,d)
            d['id']=i
        return dict(rows=docs,**lib.stats(db))


def backup():
    # Includes only the transactional library snapshot. Session objects never enter this database.
    out=io.BytesIO()
    with lib.session() as live, sqlite3.connect(':memory:') as snapshot:
        live.backup(snapshot)
        if snapshot.execute("PRAGMA quick_check").fetchone()!=('ok',):
            raise ValueError('文库校验失败，未生成备份。请保留数据目录。')
        with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr('数据/拾文.sqlite3',snapshot.serialize())
            z.writestr('恢复说明.txt',('拾文个人文库 · '+lib.now()+'\r\n包含本地文章、笔记、收藏和搜索记录。请勿公开分享。\r\n'
                '恢复前，先在拾文的帮助中退出本地服务。将现有“数据”文件夹改名留作备份，'
                '再把压缩包里的“数据”文件夹解压到“拾文.exe”旁，重新启动。\r\n'
                '恢复会回到备份时的文库状态，不会合并两份文库。请使用同版或更新的拾文。').encode('utf-8-sig'))
    return out.getvalue()
