"""Local-only web interface. Start via 拾文.exe or python server.py."""
import os
import sys
import json
import time
import threading
import socket
import shutil
import traceback
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from http.client import HTTPConnection
from urllib.parse import urlsplit
import subprocess

BASE=Path(__file__).resolve().parent
ROOT=BASE.parent
PORT=18736
APP_VERSION='2.5.0'
VERSION='shiwen.local.7'
STATIC={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),
        '/style.css':('style.css','text/css; charset=utf-8'),'/mark.svg':('mark.svg','image/svg+xml'),
        '/connect':('connect.html','text/html; charset=utf-8'),'/connect.js':('connect.js','text/javascript; charset=utf-8'),
        '/archive.js':('archive.js','text/javascript; charset=utf-8'),
        '/desk.js':('desk.js','text/javascript; charset=utf-8'),
        '/desk.css':('desk.css','text/css; charset=utf-8'),
        '/word.js':('word.js','text/javascript; charset=utf-8')}
TYPES={'xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','csv':'text/csv; charset=utf-8','json':'application/json; charset=utf-8'}

TYPES['html']='application/octet-stream'

class LocalServer(ThreadingHTTPServer):
    # Windows SO_REUSEADDR can silently bind two listeners to the same address.
    # One library must own the port before publishing it to the launcher or MCP.
    allow_reuse_address=False
    def server_bind(self):
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

def recognize(data):
    if not data.startswith((b'\x89PNG\r\n',b'\xff\xd8\xff',b'BM')):
        raise ValueError('请使用 PNG、JPG 或 BMP 截图。')
    try:
        r=subprocess.run([str(ROOT/'拾文.exe'),'--ocr'],input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=20,creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError,subprocess.TimeoutExpired):
        raise ValueError('本机识别组件无法运行，请手动录入。')
    if r.returncode!=0:
        raise ValueError('本机未能识别，请裁剪图片后重试，并确认系统装有中文 OCR。')
    text=r.stdout.decode('utf-8','replace').replace('\r','').strip()[:4000]
    return dict(text=text,values=ar.read_ocr(text))

class Web(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send(self,data,mime='application/json; charset=utf-8',status=200):
        if not isinstance(data,bytes): data=lib.compact(data).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; object-src 'none'; style-src 'self' 'unsafe-inline'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        try: self.wfile.write(data)
        except (BrokenPipeError,ConnectionError): pass

    def valid(self):
        expected='127.0.0.1:'+str(self.server.server_port)
        return self.headers.get('Host')==expected and self.headers.get('Origin','http://'+expected)=='http://'+expected

    def do_GET(self):
        if not self.valid(): return self.send({},status=403)
        path=urlsplit(self.path).path
        if path=='/ping': return self.send(VERSION.encode(),'text/plain')
        if path=='/instance':return self.send(dict(version=VERSION,library=lib.instance_id()))
        if path.startswith('/word/bundle/'):
            import word_jobs
            key=path[len('/word/bundle/'):]
            if not word_jobs.ID.fullmatch(key):return self.send({},status=404)
            try:stream=word_jobs.manager.bundle(key)
            except (ValueError,OSError):return self.send(dict(error='无法生成压缩包，请从下载目录查看文件。'),status=400)
            with stream:
                self.send_response(200)
                self.send_header('Content-Type','application/zip')
                self.send_header('Content-Disposition','attachment; filename="Shiwen-'+key+'.zip"')
                self.send_header('Cache-Control','no-store')
                self.send_header('Content-Length',str(stream.seek(0,2)))
                self.end_headers()
                stream.seek(0)
                try:shutil.copyfileobj(stream,self.wfile)
                except (BrokenPipeError,ConnectionError):pass
            return
        if path not in STATIC: return self.send({},status=404)
        name,mime=STATIC[path]
        self.send((BASE/'web'/name).read_bytes(),mime)

    def do_POST(self):
        if not self.valid() or self.headers.get('X-Shiwen')!='1':
            return self.send({'error':'仅限本机页面访问。'},status=403)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if self.path=='/word/file':
                import word_jobs
                if not 0<=size<=word_jobs.source.MAX_PAGE:raise ValueError('单个网页上限 40 MB。')
                return self.send(word_jobs.manager.upload(self.headers.get('X-Job'),int(self.headers['X-Index']),self.rfile.read(size)))
            if not 0<=size<=(64*1024*1024 if self.path=='/commit' else ar.LIMIT): raise ValueError('文件过大，请拆分后再试。')
            data=self.rfile.read(size)
            if self.path=='/ocr': return self.send(recognize(data))
            if self.path=='/preview':
                try: items,issues=ar.parsed(data,self.headers.get('X-Type',''))
                except (ValueError,UnicodeError,json.JSONDecodeError) as e:
                    if isinstance(e,(json.JSONDecodeError,UnicodeError)): raise ValueError('请检查文本编码和 JSON 格式。')
                    raise
                except Exception: raise ValueError('无法读取表格。请取消文件密码，或另存为标准 XLSX 或 CSV 文件。')
                return self.send(dict(rows=items,issues=issues))
            a=json.loads(data or b'{}')
            route=self.path
            if route=='/state':
                with lib.session() as db: result=dict(lib.stats(db),appVersion=APP_VERSION)
            elif route=='/mcp/config':
                from mcp_config import command
                result=command()
            elif route.startswith('/word/'):
                import word_jobs
                result=word_jobs.manager.dispatch(route[6:],a)
            elif route=='/reader/start': result=reader.client.start(a.get('remember'))
            elif route=='/reader/status': result=reader.client.status()
            elif route=='/reader/retention': result=reader.client.retention(a.get('seconds'),a.get('remember'))
            elif route=='/reader/close': result=reader.client.close()
            elif route=='/reader/forget': result=reader.client.forget()
            elif route=='/reader/picture':
                with reader.client.lock:
                    pic=reader.client.image
                    if not pic: raise ValueError('二维码已失效。')
                    return self.send(pic,'image/png' if pic.startswith(b'\x89PNG') else 'image/jpeg')
            elif route.startswith('/archive/'):
                import sync_engine
                result=sync_engine.dispatch(route[9:],a)
            elif route=='/hot': result=lib.fetch('hot',refresh=a.get('refresh',False))
            elif route=='/search': result=lib.fetch('search',str(a['term']).strip())
            elif route=='/recent': result=lib.history(a['term'])
            elif route=='/clear': result=lib.remove_traces()
            elif route=='/library': result=lib.all_rows(a.get('marked',False))
            elif route=='/edit': result=lib.edit(int(a['id']),a['changes'])
            elif route=='/batch': result=lib.batch(a['values'])
            elif route=='/delete': result=lib.delete(a['ids'])
            elif route=='/organize':
                import notebook as personal
                result=personal.organize(a['items'])
            elif route=='/backup':
                import notebook as personal
                return self.send(personal.backup(),'application/zip')
            elif route=='/commit': result=lib.commit(a['rows'])
            elif route=='/export':
                fmt=a.get('format','xlsx')
                if fmt not in TYPES: raise ValueError('导出格式无效。')
                ids=a.get('ids',[])
                if not ids and not a.get('template'): raise ValueError('请先选择要导出的记录。')
                with lib.session() as db: rows=lib.load(db,ids)
                if fmt=='html':
                    import pocket
                    return self.send(pocket.page(rows),TYPES[fmt])
                return self.send(ar.export_file(rows,fmt,a.get('template',False)),TYPES[fmt])
            elif route=='/quit':
                if 'sync_engine' in sys.modules:
                    sys.modules['sync_engine'].queue_pause()
                if 'word_jobs' in sys.modules:
                    task=sys.modules['word_jobs'].manager
                    last=task.status()
                    if last.get('id'):task.pause(last['id'])
                reader.client.close()
                self.send(dict(ok=True))
                threading.Thread(target=self.server.shutdown,daemon=True).start()
                return
            else: return self.send({},status=404)
            self.send(result)
        except (KeyError,TypeError,IndexError): self.send(dict(error='参数不完整，请刷新后重试。'),status=400)
        except ValueError as e: self.send(dict(error=str(e)[:250]),status=400)
        except Exception:
            if sys.stderr: traceback.print_exc()
            self.send(dict(error='操作未完成，请检查文件、磁盘空间及本地数据库。'),status=500)

def active(port):
    con=HTTPConnection('127.0.0.1',port,timeout=.6)
    try:
        con.request('GET','/instance')
        return json.loads(con.getresponse().read(256))==dict(version=VERSION,library=lib.instance_id())
    except Exception: return False
    finally: con.close()

def main():
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('--no-open',action='store_true')
    p.add_argument('--connect',action='store_true')
    p.add_argument('--port',type=int,default=PORT)
    p.add_argument('--data-dir',type=Path)
    opt=p.parse_args()
    if opt.data_dir: lib.DB=opt.data_dir.resolve()/'拾文.sqlite3'
    lib.init()
    marker=lib.DB.parent/'服务端口.txt'
    # Prefer the previously bound port even when a lower one just became free.
    try: last=int(marker.read_text(encoding='ascii'))
    except (OSError,ValueError): last=-1
    ports=list(range(opt.port,opt.port+20))
    if last in ports and active(last):
        if not opt.no_open: os.startfile('http://127.0.0.1:%d/'%last+('connect' if opt.connect else ''))
        return
    for port in ports:
        url='http://127.0.0.1:%d/'%port+('connect' if opt.connect else '')
        try: httpd=LocalServer(('127.0.0.1',port),Web)
        except OSError:
            if active(port):
                if not opt.no_open: os.startfile(url)
                return
            continue
        with httpd:
            import archive_jobs
            archive_jobs.init()
            marker.write_text(str(port),encoding='ascii')
            threading.Thread(target=reader.client.expiry_watch,daemon=True).start()
            if sys.stdout: print(url,flush=True)
            if not opt.no_open: os.startfile(url)
            httpd.serve_forever()
            return
    raise OSError('No available loopback ports')

if __name__=='__main__':
    try:
        import articles as ar
        import library as lib
        import reader
        main()
    except KeyboardInterrupt: pass
    except Exception:
        (ROOT/'启动日志.txt').write_text(traceback.format_exc(),encoding='utf-8-sig')
        if sys.stderr: traceback.print_exc()
        sys.exit(1)
