"""Standalone offline index, intentionally excludes all personal fields."""
from datetime import date
from html import escape
from pathlib import Path
import json
import articles as ar


def page(rows):
    names={d['account'] for d in rows}
    owner=next(iter(names)) if len(names)==1 else ''
    title=(owner+' · ' if owner else '')+'文章目录'
    payload=[]
    for d in rows:
        url=ar.article_url(d['url'])
        if 'signature=' in url: url=''
        payload.append([d['title'],d['account'],d['day'],url,d['reads'],ar.metric(d['reads'])[1]])
    jsondata=json.dumps(payload,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    html=(Path(__file__).parent/'web'/'pocket.html').read_text(encoding='utf-8')
    intro='当前导出的记录' if not rows or not all(d.get('channel') for d in rows) else '微信读书收录范围内的已导出记录'
    html=html.replace('@@DATE@@',date.today().isoformat()).replace('@@SOURCE@@',intro)
    before,after=html.split('@@ITEMS@@')
    return (before.replace('@@TITLE@@',escape(title))+jsondata+after).encode('utf-8')
