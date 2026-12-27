"""Generate the client entry for this installation without copying credentials."""
from pathlib import Path
import json
import sys
import library as lib


def command():
    script=Path(__file__).resolve().with_name('shiwen_mcp.py')
    python=script.parent.parent/'runtime'/'python.exe'
    if not python.is_file():
        python=Path(sys.executable).with_name('python.exe') if sys.platform=='win32' else Path(sys.executable)
    args=['-B','-X','utf8',str(script)]
    if lib.DB.parent!=script.parent.parent/'数据':
        args+=['--data-dir',str(lib.DB.parent)]
    return dict(command=str(python),args=args)


if __name__=='__main__':
    print(json.dumps({'mcpServers':{'shiwen':command()}},ensure_ascii=False,indent=2))
