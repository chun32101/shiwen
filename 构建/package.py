"""Build a per-user NSIS installer from the allowlist, verified CPython embed ZIP and locked wheels.
Run in the project root with python -B work/packaging/package.py.
"""
from hashlib import sha256
from pathlib import Path
import os
import subprocess
import uuid
from zipfile import ZipFile, ZIP_DEFLATED

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
OUT=WORK.parent/'outputs'
NSIS=WORK/'nsis'/'nsis-3.13'/'makensis.exe'
VER='2.5.0'
EXE=OUT/f'拾文-{VER}-Windows-x64-安装.exe'
PORTABLE=OUT/f'拾文-{VER}-Windows-x64-免安装.zip'
PACKAGE=OUT/'拾文-公众号文章搜索.zip'
PY=WORK/'python-3.13.17-embed-amd64.zip'
APP=['拾文.exe','拾文-仅本次登录.cmd','使用说明.txt','MCP接入说明.txt']+['程序/'+file for file in (
    'accounts.py archive_jobs.py archive_store.py articles.py directory.py library.py mcp_config.py '
    'notebook.py original.py pocket.py reader.py server.py shiwen_mcp.py sync_engine.py '
    'word_doc.py word_source.py word_jobs.py web/word.js '
    'wordview/ReaderWindow.cs wordview/ReaderWindow.exe wordview/visible.js '
    'wordview/Microsoft.Web.WebView2.Core.dll wordview/Microsoft.Web.WebView2.WinForms.dll '
    'wordview/WebView2Loader.dll wordview/LICENSE.txt wordview/NOTICE.txt '
    'build.ps1 Launcher.cs mark.ico 诊断启动.cmd requirements.txt LICENSE-weread-omni.txt '
    'web/app.js web/archive.js web/connect.html web/connect.js web/desk.css web/desk.js '
    'web/index.html web/mark.svg web/pocket.html web/style.css').split()]
ROOT='拾文-公众号历史文章/'


def digest(f):
    return sha256(f.read_bytes()).hexdigest()


def emit(f, data):
    f.parent.mkdir(parents=True,exist_ok=True)
    with f.open('xb') as stream:
        stream.write(data)


def prepare(stage):
    for name in APP:
        emit(stage/name,(OUT/name).read_bytes())
    runtime=stage/'runtime'
    if digest(PY)!='9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38':
        raise ValueError('Unexpected Python distribution')
    with ZipFile(PY) as z:
        for name in z.namelist():
            if name.endswith('._pth'):
                emit(runtime/name,'python313.zip\n.\n..\\程序\nvendor\n'.encode('utf-8'))
            else:
                emit(runtime/name,z.read(name))
    wheels={digest(w):w for w in (WORK/'wheels').glob('*.whl')}
    for line in (HERE/'wheels.lock').read_text().splitlines():
        spec,hashvalue=line.split(' --hash=sha256:')
        wheel=wheels[hashvalue]
        if not wheel.name.startswith(spec.replace('==','-')+'-'):
            raise ValueError('Unexpected wheel '+spec)
        with ZipFile(wheel) as z:
            for name in z.namelist():
                parts=Path(name).parts
                if '..' in parts or Path(name).is_absolute():
                    raise ValueError('Invalid wheel member')
                if name.endswith('/') or '.data/' in name or any(p in ('tests','__pycache__') for p in parts):
                    continue
                if spec.startswith('pywin32==') and '.dist-info/' not in name:
                    # No COM registration, PythonWin IDE, test servers or postinstall scripts.
                    if parts[-1] in ('pywintypes313.dll','win32api.pyd','win32job.pyd','win32con.py','pywintypes.py','_win32sysloader.pyd'):
                        emit(runtime/parts[-1],z.read(name))
                    continue
                emit(runtime/'vendor'/name,z.read(name))
    # Test from a neutral working directory without a system Python on PATH.
    env=dict(os.environ,PATH=os.environ['SystemRoot']+'\\System32')
    subprocess.run([runtime/'python.exe','-B','-X','utf8','-c',
        "import sys,sqlite3,openpyxl,requests,xlrd,defusedxml,shiwen_mcp,notebook,word_jobs;"
        "print(sys.version,sys.path); assert sys.flags.isolated; shiwen_mcp.build(True,True)"],
        check=True,env=env,cwd=WORK)


def publish(stage):
    if digest(WORK/'nsis-3.13.zip')!='ba63dffc4410ee89193e1cb5a41989991bd77c61068da17e3156d136b7b0b3d8':
        raise ValueError('Unexpected NSIS distribution')
    dest=stage.parent
    files=sorted(f for f in stage.rglob('*') if f.is_file())
    create=[]
    remove=[]
    folder=None
    for f in files:
        rel=f.relative_to(stage)
        if any(c in str(rel) for c in '$"*?') or f.suffix in ('.sqlite3','.pyc','.xlsx','.log'):
            raise ValueError(str(f))
        if folder!=f.parent:
            folder=f.parent
            sub='' if folder==stage else '\\'+str(rel.parent)
            create.append('SetOutPath "$INSTDIR'+sub+'"')
        create.append('File "app\\'+str(rel)+'"')
        remove.append('Delete "$INSTDIR\\'+str(rel)+'"')
    for d in sorted((f for f in stage.rglob('*') if f.is_dir()),key=lambda f:-len(f.parts)):
        remove.append('RMDir "$INSTDIR\\'+str(d.relative_to(stage))+'"')
    script=(HERE/'setup.nsi').read_text('utf-8-sig').replace('@VERSION@',VER)
    script=script.replace('@SIZE@',str(sum(f.stat().st_size for f in files)//1024))
    for name,text in [('files.nsh','\n'.join(create)),('remove.nsh','\n'.join(remove)),('setup.nsi',script)]:
        (dest/name).write_text(text+'\n',encoding='utf-8-sig')
    subprocess.run([NSIS,'/V2','/INPUTCHARSET','UTF8','setup.nsi'],cwd=dest,check=True)
    with ZipFile(dest/'portable.zip','w',ZIP_DEFLATED,compresslevel=9) as z:
        for f in files:
            z.write(f,'拾文/'+f.relative_to(stage).as_posix())
    with ZipFile(dest/'portable.zip') as z:
        assert len(z.namelist())==len(files)
        assert all(z.read('拾文/'+f.relative_to(stage).as_posix())==f.read_bytes() for f in files)
    with ZipFile(dest/'source.zip','w',ZIP_DEFLATED,compresslevel=9) as z:
        for f in APP:
            z.write(OUT/f,ROOT+f)
        for f in ['package.py','setup.nsi','wheels.lock','构建说明.txt']:
            z.write(HERE/f,ROOT+'构建/'+f)
    with ZipFile(dest/'source.zip') as z:
        assert z.testzip() is None
        assert all(z.read(ROOT+f)==(OUT/f).read_bytes() for f in APP)
    EXE.write_bytes((dest/'Shiwen-x64.exe').read_bytes())
    PORTABLE.write_bytes((dest/'portable.zip').read_bytes())
    PACKAGE.write_bytes((dest/'source.zip').read_bytes())
    (OUT/'SHA256.txt').write_text(''.join(digest(f)+'  '+f.name+'\n' for f in [EXE,PORTABLE,PACKAGE]),encoding='utf-8')
    print('Published',len(files),'files, installer',EXE.stat().st_size,'portable',PORTABLE.stat().st_size)


if __name__=='__main__':
    stage=WORK/('build-'+uuid.uuid4().hex[:6])/'app'
    print(stage,flush=True)
    prepare(stage)
    publish(stage)
