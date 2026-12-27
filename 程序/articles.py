"""Public index, displayed metrics and local spreadsheet I/O for 拾文."""
import csv
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO, StringIO
import json
import re
import unicodedata
from urllib.parse import urlsplit, urljoin, urlencode, parse_qs
from zipfile import ZipFile, BadZipFile

from bs4 import BeautifulSoup
import requests

SEARCH = 'https://www.sogou.com/iweixin'
HOT = 'https://www.moyudata.com/hot/wechat'
COLUMNS = {
    'title':'标题|文章标题|图文标题|内容标题|消息标题|文章名称|文章名|title|name|article_title|msg_title',
    'account':'公众号|公众号名称|账号名称|微信昵称|公众号名|账号|作者|发布账号|作者名称|来源公众号|昵称|公众号昵称|account|author|nickname|nick_name|wx_name|wechat_name|biz_name|gzh_name',
    'day':'发布日期|发布时间|发表时间|时间|发文时间|日期|群发时间|发布日|发表日期|发文日期|推送时间|date|publish_date|post_time|pubtime|publish_time|datetime|timestamp|create_time|ct',
    'reads':'阅读量|阅读数|阅读|总阅读量|阅读次数|图文阅读次数|文章阅读次数|阅读总数|阅读量原值|reads|views|read_count|read_num|readnum|read|readcount',
    'likes':'点赞数|点赞量|点赞|赞|喜欢|喜欢数|点赞次数|赞数|likes|like_count|like_num|old_like_num|zan',
    'wows':'在看数|在看|在看量|在看次数|wows|wow|wow_count|wow_num|look_num',
    'comments':'评论数|评论|留言|留言数|评论量|comments|comment_num|comment_count',
    'shares':'分享数|分享|转发数|分享次数|转发|转发量|分享量|shares|share_num|share_count',
    'url':'文章链接|链接|原文|原文链接|图文链接|微信链接|文章地址|网址|文章url|url|link|article_url|content_url|msg_link',
    'summary':'摘要|简介|文章摘要|内容摘要|描述|内容|summary|description|digest|snippet|desc',
}
METRICS = ('reads','likes','wows','comments','shares')
LABELS = {k:v.split('|')[0] for k,v in COLUMNS.items()}
MAX_ROWS = 10000
LIMIT = 12*1024*1024

def clean(value,limit=4096):
    return re.sub(r'[\x00-\x1f\u200b\ufeff]+',' ',str(value if value is not None else '')).strip()[:limit]

def norm(value):
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',clean(value))).casefold()

def header(s):
    return re.sub(r'[\s_：:()\[\]【】\-]','',norm(s))

ALIASES = {header(a):k for k,v in COLUMNS.items() for a in v.split('|')}

def metric(value):
    """Preserve displayed magnitude, rounding and '+' instead of inventing exact numbers."""
    s=norm(value).replace(',','').replace('＋','+')
    s=re.sub(r'^(?:阅读量?|阅读数|在看|点赞数?|评论数?|分享数?|赞|留言)[:：]?', '',s)
    s=re.sub(r'(人次|次|人|篇)$','',s)
    m=re.fullmatch(r'(\d{1,14}(?:\.\d{1,6})?)(万|亿|千|w|k)?(\+)?',s)
    if not m: return ('',None)
    raw,unit,plus=m.groups()
    unit={'k':'千','w':'万'}.get(unit,unit or '')
    try: n=Decimal(raw)*{'':1,'万':10000,'亿':100000000,'千':1000}[unit]
    except InvalidOperation: return ('',None)
    if n!=int(n) or n>=10**14: return ('',None)
    return ((raw+unit if unit else str(int(n)))+(plus or ''),int(n))

def day(value):
    if isinstance(value,date): return value.strftime('%Y-%m-%d')
    val=unicodedata.normalize('NFKC',clean(value)).strip()
    try:
        if re.fullmatch(r'\d{10}(\d{3})?(?:\.0)?',val):
            return datetime.fromtimestamp(float(val)/(1000 if len(val.split('.')[0])==13 else 1)).date().isoformat()
        if re.fullmatch(r'\d{5}(?:\.\d+)?',val):
            return (date(1899,12,30)+timedelta(days=int(float(val)))).isoformat()
        m=re.match(r'((?:19|20)\d{2})\s*[-./年]?\s*(\d{1,2})\s*[-./月]?\s*(\d{1,2})',val)
        if m: return date(*map(int,m.groups())).isoformat()
        if val.startswith(('今天','刚刚','昨天','前天')) or val.endswith(('小时前','分钟前')):
            return (date.today()-timedelta(days={'昨天':1,'前天':2}.get(val[:2],0))).isoformat()
    except (ValueError,OverflowError,OSError): pass
    return ''

def article_url(url):
    url=clean(url).replace('&amp;', '&').strip(' <>《》')
    if url.startswith('mp.weixin.qq.com/'): url='https://'+url
    try:
        p=urlsplit(url)
        if (p.scheme not in ('http','https') or p.netloc.lower()!='mp.weixin.qq.com' or
            not (p.path.startswith('/s/') or (p.path in ('/s','/mp/appmsg/show') and p.query))):
            return ''
        return p._replace(scheme='https',fragment='').geturl()
    except ValueError:
        return ''

def link_key(url):
    if not url: return ''
    p=urlsplit(url)
    if p.path.startswith('/s/'): return p.path.rstrip('/')
    q=parse_qs(p.query)
    if '__biz' in q and 'mid' in q:
        return 'id:'+urlencode({k:q.get(k,['1'])[0] for k in ('__biz','mid','idx')})
    return url

def row(raw):
    a={k:clean(raw.get(k),n) for k,n in (('title',450),('account',150),('summary',2500))}
    a['day']=day(raw.get('day'))
    a['url']=article_url(raw.get('url'))
    for k in METRICS: a[k]=metric(raw.get(k))[0]
    return a

def read_ocr(text):
    res={}
    for line in text.splitlines():
        for key,pattern in [('reads','阅读(?:量|数)?'),('likes','点赞|赞'),('wows','在看'),('comments','评论|留言'),('shares','转发|分享')]:
            m=re.search(r'(?:'+pattern+r')[:：]?([0-9.,]+(?:万|亿|千|w|k)?\+?)',norm(line))
            if m and metric(m[1])[0]: res[key]=metric(m[1])[0]
    return res

def public_page(url,params=None):
    allowed={'www.sogou.com','weixin.sogou.com'} if url==SEARCH else {'www.moyudata.com','moyudata.com'}
    headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36',
        'Accept':'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8','Accept-Language':'zh-CN,zh;q=0.9'}
    for _ in range(3):
        with requests.get(url,params=params,headers=headers,timeout=(6,14),stream=True,allow_redirects=False) as r:
            if r.is_redirect:
                url=urljoin(r.url,r.headers['Location'])
                params=None
                dest=urlsplit(url)
                if dest.scheme!='https' or dest.netloc not in allowed or any(k in dest.path for k in ['captcha','antispider','verify']):
                    raise ValueError('来源要求验证或跳转。可在浏览器打开来源，保存结果网页后导入。')
                continue
            r.raise_for_status()
            data=bytearray()
            for chunk in r.iter_content(65536):
                data.extend(chunk)
                if len(data)>LIMIT: raise ValueError('来源页面超过大小限制。')
            if data: return data.decode('utf-8','replace')
            break
    raise ValueError('来源未返回可读页面，请稍后重试或导入保存的网页。')

def soup(html):
    s=BeautifulSoup(html,'html.parser')
    for tag in s.select('script,style,noscript,template'): tag.decompose()
    return s

def search_cards(s):
    out=[]
    for card in s.select('article.result-card, .news-list li'):
        links=card.select('a[href]')
        title=card.select_one('a[data-log*="title"],h3 a,h2 a') or (links[0] if links else None)
        if not title: continue
        url=article_url(title.get('href'))
        if not url: continue
        info=card.select('a[data-log*="metainfo"] span') or card.select('span.text-yb-caption, .s-p, .s2')
        summary=card.select_one('a[data-log*="summary"],p.txt-info,p')
        meta=[x.get_text(strip=True) for x in info]
        raw=dict(title=title.get_text('',strip=True),account=meta[0] if meta else '',
                 day=next((x for x in meta[1:] if day(x)),''),url=url,
                 summary=summary.get_text('',strip=True) if summary else '')
        if len(meta)>2: raw.update(read_ocr('\n'.join(meta[2:])))
        if raw['title']: out.append(row(raw))
    return out

def rank_cards(s):
    items=[]
    for card in s.select('li article'):
        h=card.find('h3')
        parts=[p.get_text(strip=True) for p in card.find_all('span')]
        if not h or '微信公众号' not in parts: continue
        author=next((p[3:] for p in parts if p.startswith(('作者：','作者:'))),'')
        d=next((p for p in parts if re.fullmatch(r'\d{4}-\d{2}-\d{2}',p)), '')
        metrics=read_ocr('\n'.join(parts))
        if not author or 'reads' not in metrics: continue
        items.append(row(dict(title=h.get_text(strip=True),account=author,day=d,**metrics)))
    return items[:10]

def saved_article(s):
    title=s.select_one('#activity-name, #js_video_page_title, meta[property="og:title"]')
    if not title or not s.select_one('#js_name, #js_content, #js_article'): return []
    def field(selector):
        el=s.select_one(selector)
        return (el.get('content') or el.get_text('',strip=True)) if el else ''
    doc=row(dict(title=field('#activity-name, #js_video_page_title, meta[property="og:title"]'),
                 account=field('#js_name, #profileBt a, #js_profile_qrcode strong'),
                 day=field('#publish_time, meta[property="article:published_time"]'),
                 reads=field('#readNum, #readNum3, #js_read_area .read_num, #js_read_area .weui-wa-hotarea'),
                 likes=field('#likeNum, #js_like_num, #js_like_count'),
                 wows=field('#wowNum, #js_wow_num'),
                 summary=field('meta[property="og:description"], meta[name="description"]'),
                 url=field('meta[property="og:url"]')))
    return [doc] if doc['title'] else []

def online(term):
    s=soup(public_page(SEARCH,{'tab':'weixin_vertical','query':term,'s_from':'input'}))
    records=search_cards(s)
    if not records and not re.search('未找到|没有找到|暂无相关|没有相关|无相关结果',s.get_text(strip=True)):
        raise ValueError('搜狗微信未返回可识别的文章，可能需要验证。可打开来源页，保存网页后导入。')
    return records[:120]

def hot():
    s=soup(public_page(HOT))
    result=rank_cards(s)
    if not result: raise ValueError('暂时无法读取公开榜单，可使用文章搜索或导入文件。')
    mark=re.search(r'更新于\s*(\d{4}/\d+/\d+\s+\d+:\d+)', s.get_text(' ',strip=True))
    return result,mark[1] if mark else ''

def decode(data):
    if data.startswith((b'\xff\xfe',b'\xfe\xff')): return data.decode('utf-16')
    for codec in ('utf-8-sig','gb18030'):
        try: return data.decode(codec)
        except UnicodeError: pass
    raise ValueError('请将文本另存为 UTF-8 编码再导入。')

def sheet(data,ext):
    if ext=='xlsx':
        from openpyxl import load_workbook
        with ZipFile(BytesIO(data)) as f:
            if len(f.infolist())>1500 or sum(i.file_size for i in f.infolist())>70*1024*1024:
                raise ValueError('工作簿解压后过大，请拆分。')
        wb=load_workbook(BytesIO(data),read_only=True,data_only=True,keep_links=False)
        try:
            ws=wb.worksheets[0]
            yield from ws.iter_rows(max_col=min(ws.max_column or 120,120),values_only=True)
        finally: wb.close()
    elif ext=='xls':
        import xlrd
        wb=xlrd.open_workbook(file_contents=data,on_demand=True)
        try:
            ws=wb.sheet_by_index(0)
            for i in range(ws.nrows): yield ws.row_values(i,0,120)
        finally: wb.release_resources()
    else:
        text=decode(data)
        sample=text[:8192]
        sep='\t' if '\t' in sample else (';' if sample.count(';')>sample.count(',') else ',')
        yield from csv.reader(StringIO(text,newline=''),delimiter=sep)

def parsed(data,ext):
    if not data: raise ValueError('文件为空。')
    if ext in ('html','htm'):
        doc=soup(decode(data))
        values=search_cards(doc) or rank_cards(doc) or saved_article(doc)
        if not values: raise ValueError('请导入微信文章、搜狗微信结果页或墨鱼公众号公开榜单的 HTML 文件。')
        return values,[]
    if ext=='json':
        obj=json.loads(decode(data))
        for key in ['data','list','articles','items','results','rows']:
            if isinstance(obj,dict) and key in obj: obj=obj[key]
        if isinstance(obj,dict): obj=[obj]
        if not isinstance(obj,list): raise ValueError('JSON 应是文章对象列表。')
        rows=({ALIASES[header(k)]:v for k,v in a.items() if header(k) in ALIASES} for a in obj if isinstance(a,dict))
    elif ext in ('csv','tsv','txt','xlsx','xls'):
        source=sheet(data,ext)
        for i,values in enumerate(source):
            names=[ALIASES.get(header(k)) for k in values]
            if 'title' in names or 'url' in names: break
            if i>=14: raise ValueError('前 15 行没有识别到表头。至少需要“标题”或“文章链接”列。')
        else: raise ValueError('未找到表头，请使用模板或粘贴带表头的数据。')
        rows=({k:v for k,v in zip(names,vals) if k} for vals in source)
    else: raise ValueError('不支持这种文件类型。')
    records=[]
    skipped=bad_num=bad_date=bad_url=0
    for i,raw in enumerate(rows):
        if i>=MAX_ROWS: raise ValueError('单次最多 10,000 行，请分批导入。')
        if not any(clean(v) for v in raw.values()): continue
        a=row(raw)
        if not a['title'] and not a['url']:
            skipped+=1; continue
        for k in METRICS:
            if norm(raw.get(k)) not in ('','-','--','—','未知','暂无','n/a','null','无') and not a[k]: bad_num+=1
        if clean(raw.get('day')) and not a['day']: bad_date+=1
        if clean(raw.get('url')) and not a['url']: bad_url+=1
        records.append(a)
    if not records: raise ValueError('没有可导入的行，至少需有标题或有效的微信公众号文章链接。')
    warnings=[f'{n} {t}' for n,t in [(skipped,'行缺少标题和微信链接，已跳过'),(bad_num,'个计数无法识别，已留空'),(bad_date,'个日期无法识别，已留空'),(bad_url,'个非微信文章链接或无效链接，已留空')] if n]
    return records,warnings

def export_file(items,fmt,template=False,public=False):
    cols=['title','account','day','reads','url'] if public else list(COLUMNS)
    labels=[LABELS[k] for k in cols]
    if public: labels+=['阅读量数值','微信读书公众号编号']
    elif not template: labels+=['阅读量数值','阅读量来源','阅读量记录时间','收录来源','来源页','最后更新','已收藏','微信读书公众号编号','微信读书目录条目编号']
    def cell(v):
        if isinstance(v,str) and v.isdecimal() and len(v)<15: return int(v)
        return v
    def make(a):
        line=[(cell(a[k]) if k in METRICS else a[k]) for k in cols]
        if public:return line+[metric(a['reads'])[1],a.get('channel','')]
        return line+[metric(a['reads'])[1],a['readFrom'],a['readTime'],a['origin'],a.get('ref',''),a['updated'],'是' if a['marked'] else '否',a.get('channel',''),a.get('review','')]
    if fmt=='json':
        return json.dumps([dict(zip(labels,make(a))) for a in items],ensure_ascii=False,indent=2).encode()
    if fmt=='csv':
        def safe(v): return "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@','＝','＋','－','＠')) else v
        t=StringIO(newline='')
        writer=csv.writer(t)
        writer.writerow(labels)
        for a in items: writer.writerow([safe(v) for v in make(a)])
        return t.getvalue().encode('utf-8-sig')
    from openpyxl import Workbook
    from openpyxl.styles import Font,PatternFill,Alignment
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.hyperlink import Hyperlink
    from openpyxl.formatting.rule import DataBarRule
    wb=Workbook()
    ws=wb.active
    ws.title='导入模板' if template else '公众号文章'
    ws.sheet_view.showGridLines=False
    ws.freeze_panes='B2'
    ws.sheet_properties.pageSetUpPr.fitToPage=True
    ws.sheet_properties.tabColor='087E65'
    ws.append(labels)
    ws.row_dimensions[1].height=29
    widths=[68,21,16,14,48,16,28] if public else [68,21,16,14,12,12,12,12,38,60,16,20,24,20,35,24,12,26,56]
    for c,w in zip(ws[1],widths):
        ws.column_dimensions[c.column_letter].width=w
        c.fill=PatternFill('solid',fgColor='106958')
        c.font=Font(name='Microsoft YaHei',size=11,bold=True,color='FFFFFF')
        c.alignment=Alignment(horizontal='center',vertical='center')
    if not public and items and all(a.get('channel') for a in items):
        # Keep dates, editable reading counts and the original URL visible together.
        for k,letter in [('likes','E'),('wows','F'),('comments','G'),('shares','H'),('summary','J'),('ref','O')]:
            if not any(a.get(k) for a in items):
                ws.column_dimensions[letter].hidden=True
        if not any(a['reads'] for a in items):
            for letter in 'KLM': ws.column_dimensions[letter].hidden=True
        from openpyxl.comments import Comment
        ws['A1'].comment=Comment('点击带下划线的标题可打开微信原文。微信读书目录可能遗漏删除、隐藏或未收录的推送。','拾文')
        ws['D1'].comment=Comment('空白表示阅读量未知。微信读书目录不提供微信阅读量，可在本列补充，再将表格导回拾文。','拾文')
    for i,a in enumerate(items,2):
        ws.row_dimensions[i].height=max(42,18*(1+len(a['title'])//30))
        for j,v in enumerate(make(a),1):
            c=ws.cell(i,j,v)
            if isinstance(v,str): c.data_type='s'
            link=a.get('url') if j==1 else v if j in ((5,) if public else (9,15)) else ''
            if link and len(link)<=2000: c.hyperlink=Hyperlink(ref=c.coordinate,target=link)
            c.font=Font(name='Microsoft YaHei',size=10,color='067B63' if link else '223D39',underline='single' if link else None)
            c.alignment=Alignment(wrap_text=j in (1,2,10),vertical='center',horizontal='right' if 4<=j<=8 or j==11 else 'left')
            if i%2==0: c.fill=PatternFill('solid',fgColor='F0F7F5')
            if isinstance(v,int): c.number_format='#,##0'
    if items:
        ws.auto_filter.ref=f'A1:{get_column_letter(len(labels))}{len(items)+1}'
        col='F' if public else 'K'
        ws.conditional_formatting.add(col+'2:'+col+str(len(items)+1),DataBarRule(start_type='num',start_value=0,end_type='max',color='93D6BE'))
    out=BytesIO(); wb.save(out)
    return out.getvalue()
