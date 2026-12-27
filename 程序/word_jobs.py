"""One sequential Word job per library. Store outputs separately from the article DB."""
import csv
from datetime import datetime
from io import StringIO
import json
import os
from pathlib import Path
import re
from tempfile import SpooledTemporaryFile
import threading
import uuid
from zipfile import ZipFile,ZIP_STORED

import library as lib
import word_doc
import word_source as source

BUSY={'running','waiting','pausing'}
ID=re.compile(r'\d{8}-\d{6}-[0-9a-f]{8}')
DELAY=6


def root():
    return lib.DB.parent/'文章下载'


def write(path,data):
    temp=path.with_name('.'+uuid.uuid4().hex+'.tmp')
    try:
        temp.write_bytes(data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def manifest(items):
    buff=StringIO(newline='')
    writer=csv.writer(buff)
    writer.writerow(['序号','公众号','日期','标题','状态','文件','正文字数','已嵌入图片','缺图','说明'])
    labels={'ok':'完成','partial':'有缺图','failed':'未生成','todo':'待处理'}
    for i,a in enumerate(items,1):
        row=[i,a.get('account',''),a.get('day',''),a['title'],labels[a['state']],a.get('file',''),
             a.get('characters',''),a.get('images',''),a.get('missing',''),a.get('note','')]
        writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for v in row])
    return buff.getvalue().encode('utf-8-sig')


def safe_file(folder,name):
    path=(folder/name).resolve()
    if path.parent.parent!=folder.resolve() or path.suffix.lower()!='.docx':
        raise ValueError('无效文档路径。')
    return path


class Manager:
    def __init__(self):
        self.lock=threading.RLock()
        self.stop=threading.Event()
        self.viewer=None
        self.job=None
        self.loading=False
        self.dir=None

    def restore(self):
        if self.job is not None:return
        try:
            last=(root()/'最近任务.txt').read_text(encoding='ascii')
            if not ID.fullmatch(last):return
            folder=root()/last
            if folder.resolve().parent!=root().resolve():return
            j=json.loads((folder/'进度.json').read_text(encoding='utf-8'))
            if j['id']!=last:return
            if j['phase'] in BUSY:
                j.update(phase='paused' if j['kind']=='web' else 'done',message='上次任务中断，已保留生成的文件。')
            self.dir=folder
            self.job=j
        except (OSError,ValueError,KeyError,TypeError):pass

    def save(self,report=False):
        write(self.dir/'进度.json',lib.compact(self.job).encode('utf-8'))
        if report:
            try:write(self.dir/'下载清单.csv',manifest(self.job['items']))
            except OSError:self.job['message']+=' 清单被占用，可下载 ZIP 查看。'

    def status(self):
        with self.lock:
            self.restore()
            if not self.job:return {'phase':'none'}
            j=self.job
            counts={'ok':0,'failed':0,'partial':0,'todo':0}
            issues=[]
            images=missing=0
            for item in j['items']:
                counts[item['state']]+=1
                images+=item.get('images',0)
                missing+=item.get('missing',0)
                if item.get('note') and len(issues)<10:issues.append(dict(title=item['title'],note=item['note']))
            return dict(id=j['id'],kind=j['kind'],phase=j['phase'],message=j['message'],name=j.get('name',''),
                        total=len(j['items']),path=str(self.dir),images=images,missing=missing,issues=issues,**counts)

    def check(self,key):
        self.restore()
        if not self.job or self.job['id']!=key:raise ValueError('任务已变更，请重新打开下载窗口。')

    def begin(self,args):
        offline=args.get('kind')=='offline'
        values=args.get('names') if offline else args.get('ids')
        if not isinstance(values,list) or not 1<=len(values)<=10000:
            raise ValueError('请选择 1 到 10000 篇文章。')
        if offline:
            items=[dict(title=Path(str(name)).name[:160],state='todo') for name in values]
        else:
            if any(type(i)!=int or i<=0 for i in values):raise ValueError('无效文章编号。')
            with lib.session() as db:rows=lib.load(db,values)
            items=[dict(doc=d['id'],title=d['title'] or '无标题',account=d['account'],day=d['day'],state='todo') for d in rows]
            if not items:raise ValueError('文章已变化，请刷新。')
        with self.lock:
            self.restore()
            if self.job and (self.job['phase'] in BUSY or self.loading):raise ValueError('已有任务正在处理。')
            if self.job and self.job['phase']=='paused' and args.get('replace')!=self.job['id']:
                raise ValueError('请先继续上次任务，或确认新建任务。')
            key=datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]
            folder=root()/key
            folder.mkdir(parents=True)
            self.dir=folder
            self.job=dict(id=key,kind='offline' if offline else 'web',items=items,phase='running',message='准备处理…')
            self.stop.clear()
            self.save(True)
            write(root()/'最近任务.txt',key.encode('ascii'))
            if not offline:self.launch()
            return self.status()

    def launch(self):
        self.stop.clear()
        self.job.update(phase='running',message='正在准备阅读窗口…')
        self.viewer=source.Browser()
        threading.Thread(target=self.worker,daemon=True).start()

    def resume(self,key,retry,retry_partial=False):
        with self.lock:
            self.check(key)
            j=self.job
            if j['kind']!='web' or j['phase'] in BUSY:raise ValueError('无法继续此任务。')
            if retry:
                for item in j['items']:
                    if item['state']=='failed':item.update(state='todo',note='')
            if retry_partial:
                for item in j['items']:
                    if item['state']=='partial':item.update(state='todo',note='')
            if not any(i['state']=='todo' for i in j['items']):raise ValueError('没有待处理文章。')
            self.launch()
            return self.status()

    def pause(self,key):
        with self.lock:
            self.check(key)
            if self.job['phase'] in BUSY:
                self.stop.set()
                self.job.update(phase='pausing',message='正在停止…')
                if self.viewer:self.viewer.close()
                elif not self.loading:self.finish('已停止，已生成的文档保留。')
            return self.status()

    def finish(self,message,paused=False):
        with self.lock:
            self.job.update(phase='paused' if paused else 'done',message=message,name='')
            try:self.save(True)
            except OSError:self.job.update(message='进度保存失败。请检查磁盘空间和文件权限。')

    def waiting(self):
        with self.lock:
            if not self.stop.is_set():
                self.job.update(phase='waiting',message='请在阅读窗口查看页面。需要验证时请自行完成，确认显示全文后点击“继续读取”。')

    def render(self,meta,blocks,images,local=None):
        if len(blocks)>10000 or not blocks:raise ValueError('正文为空或段落过多。')
        with self.lock:
            self.job.update(phase='running',message='正在排版并嵌入图片…')
        data,stats=word_doc.make(meta,blocks,lambda url:images.fetch(url,local))
        path=word_doc.path_for(self.dir,meta)
        with path.open('xb') as f:
            try:f.write(data)
            except OSError:
                f.close()
                path.unlink(missing_ok=True)
                raise
        missing=stats['missing']
        return dict(title=meta['title'],day=meta['day'],account=meta['account'],
            state='partial' if missing else 'ok',file=path.relative_to(self.dir).as_posix(),
            note=f'缺 {missing} 张图片，已在原位标记。' if missing else '',**stats)

    def worker(self):
        paused=False
        message='任务已结束，请核对清单。'
        images=source.Images(self.stop)
        last=False
        try:
            for item in self.job['items']:
                if item['state']!='todo':continue
                if self.stop.is_set():raise source.Pause('已暂停，可稍后继续。')
                with lib.session() as db:rows=lib.load(db,[item['doc']])
                try:
                    if not rows or not source.permalink(rows[0]['url']):
                        raise ValueError('没有稳定原文链接，请补齐后重试。')
                    if last:
                        with self.lock:self.job.update(message='正在等待下一篇…',name=item['title'])
                        if self.stop.wait(DELAY):raise source.Pause('已暂停，可从下一篇继续。')
                    with self.lock:self.job.update(name=item['title'],phase='running',message='正在打开微信原文…')
                    last=True
                    meta,blocks=self.viewer.read(rows[0],self.waiting,self.stop)
                    result=self.render(meta,blocks,images)
                except ValueError as e:
                    result=dict(state='failed',note=str(e)[:120])
                with self.lock:
                    item.update(result)
                    self.save()
        except source.Pause as e:
            message=str(e);paused=True
        except Exception:
            message='读取或写入失败。请检查 WebView2、文件权限和磁盘空间，已保留进度。';paused=True
        finally:
            with self.lock:
                self.viewer.close()
                self.viewer=None
                self.finish(message,paused)

    def upload(self,key,index,raw):
        with self.lock:
            self.check(key)
            j=self.job
            if j['kind']!='offline' or j['phase']!='running' or self.loading:raise ValueError('文件任务已停止或正在处理。')
            if not 0<=index<len(j['items']) or j['items'][index]['state']!='todo':raise ValueError('文件编号无效。')
            item=j['items'][index]
            self.loading=True
            j.update(name=item['title'],message='正在转换本地网页…')
        try:
            meta,blocks,local=source.saved_page(raw)
            result=self.render(meta,blocks,source.Images(self.stop),local)
        except source.Pause:
            result=dict(state='failed',note='已停止。')
        except ValueError as e:
            result=dict(state='failed',note=str(e)[:120])
        except Exception:
            result=dict(state='failed',note='网页解析或写入失败，请检查文件。')
        with self.lock:
            item.update(result)
            self.loading=False
            if self.stop.is_set() or not any(i['state']=='todo' for i in j['items']):
                self.finish('已停止。' if self.stop.is_set() else '转换完成，请核对清单。')
            else:self.save()
            return self.status()

    def bundle(self,key):
        with self.lock:
            self.check(key)
            folder=self.dir
            items=[i.copy() for i in self.job['items']]
        output=SpooledTemporaryFile(max_size=8*1024*1024,dir=folder)
        try:
            with ZipFile(output,'w',ZIP_STORED,allowZip64=True) as z:
                for item in items:
                    name=item.get('file')
                    if name:
                        file=safe_file(folder,name)
                        if file.is_file():z.write(file,file.relative_to(folder.resolve()).as_posix())
                        else:item.update(state='failed',note='文件已被移走或删除。')
                z.writestr('下载清单.csv',manifest(items))
            output.seek(0)
            return output
        except Exception:
            output.close()
            raise

    def dispatch(self,action,args):
        key=args.get('id')
        if action=='status':return self.status()
        if action=='begin':return self.begin(args)
        if action=='pause':return self.pause(key)
        if action=='resume':return self.resume(key,args.get('retry') is True,args.get('retry_partial') is True)
        if action=='open':
            with self.lock:
                self.check(key)
                os.startfile(str(self.dir))
                return dict(ok=True)
        raise ValueError('不支持的操作。')


manager=Manager()
