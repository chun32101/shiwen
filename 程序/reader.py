"""Read-only directory transport. User-initiated WeRead QR sign-in with optional
encrypted "remember login" (DPAPI on Windows, chmod 0600 elsewhere).
Credentials (vid / accessToken / refreshToken / deviceId / idleLimit) are stored
atomically at ~/.config/shiwen/weread_auth.json only when remember-login is enabled.
Set SHIWEN_NO_SAVE=1 for strict memory-only mode. No cookie import or shelf access.
Interoperability based on weread-omni 0.1.2 (MIT), see LICENSE-weread-omni.txt.
"""
import base64
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import secrets
import threading
import time
import uuid
import requests

API='https://i.weread.qq.com'
WX='https://open.weixin.qq.com/connect/sdk/qrconnect'
WAIT='https://long.open.weixin.qq.com/connect/l/qrconnect'
VERSION='2.1.2.10245900'
CRED_FILE=Path(os.environ.get('SHIWEN_CONFIG_DIR') or (Path.home()/'.config'/'shiwen'))/'weread_auth.json'
DPAPI_MAGIC=b'SHIWEN-DPAPI-1\n'
VALID_RETENTIONS=(0,3600,14400,28800)
HEAD={'User-Agent':'WeRead/2.1.2 WRBrand/Onyx wr_eink Dalvik/2.1.0 (Linux; U; Android 11; BOOX Build/onyx)',
      'appver':VERSION,'basever':VERSION,'baseapi':'30','osver':'11','channelId':'900'}

class ReaderError(ValueError): pass

if os.name=='nt':
    class _DataBlob(ctypes.Structure):
        _fields_=[('cbData',wintypes.DWORD),('pbData',ctypes.POINTER(ctypes.c_char))]

    _crypt32=ctypes.windll.crypt32
    _kernel32=ctypes.windll.kernel32
    _crypt32.CryptProtectData.argtypes=[
        ctypes.POINTER(_DataBlob),wintypes.LPCWSTR,ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(_DataBlob)]
    _crypt32.CryptProtectData.restype=wintypes.BOOL
    _crypt32.CryptUnprotectData.argtypes=[
        ctypes.POINTER(_DataBlob),ctypes.POINTER(wintypes.LPWSTR),ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(_DataBlob)]
    _crypt32.CryptUnprotectData.restype=wintypes.BOOL
    _kernel32.LocalFree.argtypes=[ctypes.c_void_p]
    _kernel32.LocalFree.restype=ctypes.c_void_p

    def _blob(data):
        buf=ctypes.create_string_buffer(data,len(data))
        return _DataBlob(len(data),buf),buf

    def _dpapi_protect(raw):
        inp,keep=_blob(raw)
        out=_DataBlob()
        # CRYPTPROTECT_UI_FORBIDDEN = 0x1; scope is current Windows user.
        if not _crypt32.CryptProtectData(ctypes.byref(inp),'Shiwen WeRead Session',None,None,None,0x1,ctypes.byref(out)):
            raise OSError('DPAPI encrypt failed')
        try:
            return DPAPI_MAGIC+ctypes.string_at(out.pbData,out.cbData)
        finally:
            _kernel32.LocalFree(out.pbData)

    def _dpapi_unprotect(raw):
        payload=raw[len(DPAPI_MAGIC):]
        inp,keep=_blob(payload)
        out=_DataBlob()
        if not _crypt32.CryptUnprotectData(ctypes.byref(inp),None,None,None,None,0x1,ctypes.byref(out)):
            raise OSError('DPAPI decrypt failed')
        try:
            return ctypes.string_at(out.pbData,out.cbData)
        finally:
            _kernel32.LocalFree(out.pbData)
else:
    def _dpapi_protect(raw):
        return raw
    def _dpapi_unprotect(raw):
        return raw

def _cred_path():
    override=os.environ.get('SHIWEN_CONFIG_DIR')
    if override:
        return Path(override)/'weread_auth.json'
    return CRED_FILE

def _atomic_write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name('.'+uuid.uuid4().hex+'.tmp')
    try:
        tmp.write_bytes(data)
        try: os.chmod(tmp,0o600)
        except OSError: pass
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)

def is_expired_error(exc):
    text=str(exc)
    return '-2012' in text or '登录已失效' in text

def check(resp):
    code=resp.get('errCode',resp.get('errcode',0))
    if str(code) in ('0','None',''): return resp
    reason={'-2014':'微信读书暂时限制查询，请稍后手动继续。',
            '-2041':'微信读书未开放本次访问。请先在手机微信读书尝试打开该公众号，再稍后继续。',
            '-2012':'登录已失效，请重新扫码。',
            '-2003':'微信读书不接受本次查询参数。'}.get(str(code),'微信读书暂时无法完成请求。')
    raise ReaderError(reason+'（'+str(code)[:12]+'）')

def request(url,params=None,body=None,headers=None,timeout=22):
    try:
        with requests.request('POST' if body is not None else 'GET',url,params=params,json=body,
             headers=headers or HEAD,timeout=(7,timeout),allow_redirects=False,stream=True) as r:
            if r.status_code in (401,403):
                raise ReaderError('登录已失效，请重新扫码。')
            if r.status_code!=200:
                try:
                    data=json.loads(next(r.iter_content(8192),b''))
                    if isinstance(data,dict):check(data)
                except (json.JSONDecodeError,UnicodeError):pass
                raise ReaderError('微信读书暂时未提供访问，请稍后再试（HTTP %s）。'%r.status_code)
            buf=bytearray()
            for part in r.iter_content(65536):
                buf.extend(part)
                if len(buf)>12*1024*1024: raise ReaderError('微信读书返回数据过大，本次请求停止。')
            data=json.loads(buf)
            if not isinstance(data,dict): raise ReaderError('未识别的微信读书响应。')
            return check(data)
    except ReaderError: raise
    except requests.Timeout: raise ReaderError('连接微信读书超时，请稍后再试。')
    except (requests.RequestException,ValueError): raise ReaderError('无法连接微信读书，请检查网络后再试。')

class Reader:
    def __init__(self):
        self.lock=threading.RLock()
        self.seq=0
        self.device='eink334691225'+str(secrets.randbits(63)).zfill(19)
        self.auth=None
        self.refresh_token=None
        self.remember=False
        self.pending_remember=not self._no_save()
        self.close()
        self._restore()

    def _no_save(self):
        return bool(os.environ.get('SHIWEN_NO_SAVE'))

    def _has_saved(self):
        if self._no_save(): return False
        try: return _cred_path().is_file()
        except OSError: return False

    def _restore(self):
        if self._no_save(): return
        path=_cred_path()
        try:
            raw=path.read_bytes()
            legacy=False
            if raw.startswith(DPAPI_MAGIC):
                text=_dpapi_unprotect(raw).decode('utf-8')
            else:
                text=raw.decode('utf-8')
                legacy=True
            data=json.loads(text)
            if not isinstance(data,dict) or not (data.get('vid') and data.get('accessToken')): return
            idle=data.get('idleLimit',0)
            if type(idle) is not int or idle not in VALID_RETENTIONS: idle=0
            with self.lock:
                self.device=str(data.get('deviceId') or self.device)
                self.auth={'vid':str(data['vid']),'accessToken':str(data['accessToken'])}
                self.refresh_token=data.get('refreshToken') or None
                self.remember=True
                self.pending_remember=True
                self.state='ok'
                self.message='微信读书已连接（记住登录）'
                self.image=''
                self.end=0
                self.accessed=time.monotonic()
                self.idle_limit=idle
                if legacy and os.name=='nt':
                    self._save()
        except (OSError,ValueError,TypeError): pass

    def _save(self):
        if self._no_save() or not self.auth: return
        payload=json.dumps(dict(
            vid=self.auth['vid'],
            accessToken=self.auth['accessToken'],
            refreshToken=self.refresh_token or '',
            deviceId=self.device,
            idleLimit=self.idle_limit,
        ),ensure_ascii=False,separators=(',',':')).encode('utf-8')
        try:
            _atomic_write(_cred_path(),_dpapi_protect(payload))
        except (OSError,KeyError): pass

    def _drop(self):
        self.refresh_token=None
        self.remember=False
        if self._no_save(): return
        try: _cred_path().unlink(missing_ok=True)
        except OSError: pass

    def forget(self):
        with self.lock:
            self._drop()
            return self.close()

    def refresh(self):
        with self.lock:
            if not (self.refresh_token and self.auth): raise ReaderError('登录已失效，请重新扫码。')
            stamp=int(time.time()*1000); rnd=secrets.randbelow(1000)
            result=request(API+'/login',body={
                'deviceId':self.device,'deviceName':'BOOX','inBackground':0,'kickType':1,'random':rnd,'refCgi':'',
                'refreshToken':self.refresh_token,'deviceType':3,
                'signature':hashlib.sha256(f'{stamp}{self.device}{rnd}'.encode()).hexdigest(),
                'timestamp':stamp,'trackId':''})
            if not result.get('accessToken') or not result.get('vid'):
                raise ReaderError('登录已失效，请重新扫码。')
            self.auth={'vid':str(result['vid']),'accessToken':result['accessToken']}
            if result.get('refreshToken'): self.refresh_token=result['refreshToken']
            self.state='ok'
            self.message='微信读书已连接（记住登录）' if self.remember else '微信读书已连接'
            self.accessed=time.monotonic()
            if self.remember: self._save()
            return self.status()

    def call_with_refresh(self,func):
        """Run func(headers) with one automatic refresh-token retry on expiry."""
        with self.lock:
            if not self.status()['logged']: raise ReaderError('请先扫码连接微信读书。')
            self.accessed=time.monotonic()
            headers={**HEAD,**self.auth}
            seq=self.seq
        try:
            return func(headers)
        except ReaderError as exc:
            if not is_expired_error(exc) or self.seq!=seq: raise
            try:
                self.refresh()
            except ReaderError as rerr:
                if is_expired_error(rerr):
                    with self.lock:
                        if self.seq==seq:
                            self._drop()
                            self.close()
                    raise ReaderError('登录已失效，请重新扫码。')
                raise
            with self.lock:
                if self.seq!=seq: raise ReaderError('本次连接已断开。')
                headers={**HEAD,**self.auth}
                self.accessed=time.monotonic()
            try:
                return func(headers)
            except ReaderError as exc2:
                if is_expired_error(exc2):
                    with self.lock:
                        if self.seq==seq:
                            self._drop()
                            self.close()
                    raise ReaderError('登录已失效，请重新扫码。')
                raise

    def close(self):
        with self.lock:
            self.seq+=1
            self.auth=None
            self.refresh_token=None
            self.remember=False
            self.state='off'
            self.message=''
            self.image=''
            self.end=0
            self.accessed=0
            self.idle_limit=3600
        return self.status()

    def status(self):
        with self.lock:
            if self.auth and self.idle_limit and time.monotonic()-self.accessed>=self.idle_limit:
                return self.close()
            left=max(0,int(self.end-time.monotonic()))
            if self.state in ('scanning','confirm') and not left:
                self.image='';self.state='expired';self.message='二维码已过期，请重新获取。';self.seq+=1
            idle=max(0,int(self.accessed+self.idle_limit-time.monotonic())) if self.auth and self.idle_limit else None
            return dict(
                state=self.state,
                message=self.message,
                seconds=left,
                logged=bool(self.auth),
                idleLimit=self.idle_limit,
                idleLeft=idle,
                remember=bool(self.remember and self.auth and not self._no_save()),
                saved=self._has_saved(),
                noSave=self._no_save(),
                encrypted=(os.name=='nt'),
            )

    def retention(self,seconds,remember=None):
        with self.lock:
            if type(seconds) is not int or seconds not in VALID_RETENTIONS:
                raise ReaderError('请选择有效的保留时长。')
            if not self.status()['logged']: raise ReaderError('请先扫码连接。')
            if remember is not None:
                if type(remember) is not bool:
                    raise ReaderError('请选择有效的记住登录选项。')
                if remember and self._no_save():
                    raise ReaderError('当前为仅本次登录模式，无法保存登录状态。')
            self.idle_limit=seconds
            self.accessed=time.monotonic()
            if remember is True:
                self.remember=True
                self.pending_remember=True
                self.message='微信读书已连接（记住登录）'
                self._save()
            elif remember is False:
                self._drop()
                self.pending_remember=False
                self.message='微信读书已连接'
            elif self.remember:
                self._save()
            return self.status()

    def start(self,remember=None):
        with self.lock:
            if remember is not None and type(remember) is bool and not self._no_save():
                self.pending_remember=remember
            info=self.status()
            if info['logged'] or self.state in ('scanning','confirm','creating'): return info
            self.seq+=1
            self.state='creating';self.message='正在向微信申请登录二维码…';self.image=''
            threading.Thread(target=self._login,args=(self.seq,),daemon=True).start()
            return self.status()

    def expiry_watch(self):
        while True:
            time.sleep(30)
            self.status()

    def _login(self,num):
        try:
            t=request(API+'/wxticket',{'nonceStr':'weread'})
            qr=request(WX,{'appid':'wxab9b71ad2b90ff34','noncestr':'weread','timestamp':t['timeStamp'],
                      'scope':'snsapi_userinfo','signature':t['signature']},headers={'User-Agent':HEAD['User-Agent']})
            uuid_str=qr['uuid']
            pic=qr.get('qrcode',{}).get('qrcodebase64','')
            binary=base64.b64decode(pic)
            if not binary.startswith((b'\x89PNG\r\n',b'\xff\xd8',b'GIF8')): raise ReaderError('微信未返回可显示的二维码，请重试。')
            with self.lock:
                if self.seq!=num:return
                self.image=binary
                self.end=time.monotonic()+210
                self.state='scanning';self.message='请用手机微信扫一扫'
            params={'f':'json','uuid':uuid_str}
            while self.seq==num and time.monotonic()<self.end:
                poll=request(WAIT,params,headers={'User-Agent':'Mozilla/5.0'},timeout=67)
                code=int(poll.get('wx_errcode',0))
                if self.seq!=num:return
                if code==405:
                    with self.lock:
                        if self.seq!=num:return
                        self.state='connecting';self.message='正在连接微信读书…';self.image=''
                    stamp=int(time.time()*1000);rnd=secrets.randbelow(1000)
                    result=request(API+'/login',body={
                        'appFirstInstall':1,'code':poll['wx_code'],'deviceId':self.device,'deviceName':'BOOX',
                        'installId':'eink31'+''.join(str(secrets.randbelow(10)) for _ in range(26)),
                        'isAutoLogout':0,'isFromQrcode':1,'random':rnd,'timestamp':stamp,'trackId':'','deviceType':3,
                        'signature':hashlib.sha256(f'{stamp}{self.device}{rnd}'.encode()).hexdigest()})
                    if not result.get('accessToken') or not result.get('vid'):
                        raise ReaderError('未完成登录，请确认微信读书账号已开通。')
                    with self.lock:
                        if self.seq!=num:return
                        self.auth={'vid':str(result['vid']),'accessToken':result['accessToken']}
                        self.refresh_token=result.get('refreshToken') or None
                        self.remember=bool(self.pending_remember and not self._no_save())
                        self.state='ok'
                        self.accessed=time.monotonic()
                        self.message='微信读书已连接（记住登录）' if self.remember else '微信读书已连接'
                        self.image=''
                        self.end=0
                        self.idle_limit=0 if self.remember else 3600
                        if self.remember: self._save()
                    return
                if code==404:
                    with self.lock:
                        if self.seq!=num:return
                        self.state='confirm';self.message='扫码成功，请在手机微信中确认。'
                elif code==403: raise ReaderError('已取消本次登录。')
                elif code!=408: raise ReaderError('二维码已失效，请重新获取。')
                params['last']=code
                time.sleep(1)
            raise ReaderError('请重新获取二维码。')
        except Exception as e:
            with self.lock:
                if self.seq==num:
                    self.image='';self.state='expired';self.message=str(e) if isinstance(e,ReaderError) else '微信未返回预期数据，请检查登录状态。'

    def get(self,path,params):
        if path not in ('/store/search','/mp/chapters','/book/info','/review/single'):
            raise ReaderError('仅支持读取公众号信息、目录与文章链接。')
        return self.call_with_refresh(lambda headers: request(API+path,params,headers=headers))

client=Reader()
