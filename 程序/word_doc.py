"""Word layout used by both the visible reader and offline web archives."""
import re
from io import BytesIO
from pathlib import Path
import unicodedata

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH as Align
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Cm, Pt
from PIL import Image, ImageOps

BODY='仿宋_GB2312'
WEST='Times New Roman'
CN='一二三四五六七八九十百〇零'
LEVELS=[(re.compile(p),f) for p,f in (
    ('^['+CN+']+、','黑体'),('^[（(]['+CN+']+[)）]','楷体_GB2312'),
    (r'^\d{1,3}[.．、](?!\d)',BODY),(r'^[（(]\d{1,3}[）)]',BODY))]
BAD_NAME=re.compile(r'[<>:"/\\|?*\x00-\x1f\u202a-\u202e\u2066-\u2069]')
RESERVED=re.compile(r'^(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)',re.I)
BAD_XML=re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]')


def clean_name(value,limit):
    text=unicodedata.normalize('NFC',BAD_NAME.sub('_',value)).strip(' .')[:limit].rstrip(' .') or '未命名'
    return '_'+text if RESERVED.match(text) else text


def path_for(folder,meta):
    parent=folder/clean_name(meta['account'] or '未标明公众号',42)
    parent.mkdir(parents=True,exist_ok=True)
    if parent.resolve().parent!=folder.resolve():
        raise ValueError('保存目录异常。')
    day=meta['day'] if re.fullmatch(r'\d{4}-\d{2}-\d{2}',meta.get('day') or '') else '日期未知'
    title=clean_name(meta['title'],80)
    for n in range(1,10002):
        suffix='' if n==1 else '('+str(n)+')'
        # Preserve the 80-character limit, subject to legacy Windows path limits.
        while title and len(str(parent/(day+'_'+title+suffix+'.docx')).encode('utf-16-le'))>490:
            title=title[:-1]
        if not title:raise ValueError('保存路径过长，请将拾文移到较短的路径。')
        dest=parent/(day+'_'+title+suffix+'.docx')
        if not dest.exists():return dest
    raise ValueError('同名文档过多。')


def element(name,**attrs):
    x=OxmlElement('w:'+name)
    for k,v in attrs.items():x.set(qn('w:'+k),str(v))
    return x


def font(target,face=BODY,size=16):
    target.font.name=WEST
    target.font.size=Pt(size)
    props=target._element.get_or_add_rPr()
    f=props.get_or_add_rFonts()
    for k,v in [('eastAsia',face),('cs',WEST),('ascii',WEST),('hAnsi',WEST)]:
        f.set(qn('w:'+k),v)
    return target


def format_para(p,align=Align.JUSTIFY,indent=0,line=28):
    pf=p.paragraph_format
    pf.alignment=align
    pf.space_before=pf.space_after=Pt(0)
    pf.first_line_indent=Pt(indent)
    pf.line_spacing=Pt(line) if line else 1.0
    pf.widow_control=False
    pr=p._p.get_or_add_pPr()
    pr.insert_element_before(element('snapToGrid',val='0'),'w:spacing','w:ind','w:jc')
    return p


def page_number(footer,odd):
    p=format_para(footer.paragraphs[0],Align.RIGHT if odd else Align.LEFT,line=None)
    if odd:p.paragraph_format.right_indent=Pt(14)
    else:p.paragraph_format.left_indent=Pt(14)
    def run(text=''):return font(p.add_run(text),'宋体',14)
    run('-')
    run()._r.append(element('fldChar',fldCharType='begin',dirty='true'))
    instr=element('instrText')
    instr.set(qn('xml:space'),'preserve')
    instr.text=' PAGE '
    run()._r.append(instr)
    run()._r.append(element('fldChar',fldCharType='separate'))
    run('1' if odd else '2')
    run()._r.append(element('fldChar',fldCharType='end'))
    run('-')


def picture(raw):
    """Decode by actual format, bound the image size and store a Word-compatible still."""
    with Image.open(BytesIO(raw),formats=('JPEG','PNG','GIF','WEBP','BMP','TIFF','AVIF')) as im:
        w,h=im.size
        if w*h>26000000 or min(w,h)<2:raise ValueError('图片尺寸不合适。')
        img=ImageOps.exif_transpose(im)
        w,h=img.size
        img.thumbnail((2600,4200))
        data=BytesIO()
        if 'A' in img.getbands() or 'transparency' in img.info:
            img.convert('RGBA').save(data,'PNG')
        else:
            img.convert('RGB').save(data,'JPEG',quality=92)
        width=min(14.8,max(6,w/96*2.54),19.2*w/h)
        return data.getvalue(),width,width*h/w


def make(meta,blocks,load_image):
    doc=Document()
    sec=doc.sections[0]
    sec.page_width=Cm(21)
    sec.page_height=Cm(29.7)
    sec.top_margin,sec.bottom_margin=Cm(3.7),Cm(3.5)
    sec.left_margin,sec.right_margin=Cm(2.8),Cm(2.6)
    sec.header_distance,sec.footer_distance=Cm(1.5),Cm(2)
    sp=sec._sectPr
    for grid in sp.findall(qn('w:docGrid')):sp.remove(grid)
    sp.append(element('docGrid',type='linesAndChars',linePitch=579,charSpace=0))
    doc.settings.odd_and_even_pages_header_footer=True
    zoom=doc.settings.element.find(qn('w:zoom'))
    if zoom is not None:zoom.set(qn('w:percent'),'100')
    font(doc.styles['Normal'])
    page_number(sec.footer,True)
    page_number(sec.even_page_footer,False)
    doc.core_properties.title=BAD_XML.sub('',meta['title'])[:250]
    doc.core_properties.author=BAD_XML.sub('',meta['account'])[:200]
    doc.core_properties.comments=''
    def paragraph(text,face=BODY,size=16,align=Align.JUSTIFY,indent=0,line=28):
        p=format_para(doc.add_paragraph(),align,indent,line)
        font(p.add_run(BAD_XML.sub('',text)),face,size)
        return p
    title=paragraph(meta['title'],'方正小标宋简体',22,Align.CENTER,line=34)
    title.paragraph_format.keep_with_next=True
    title.paragraph_format.keep_together=True
    subtitle=paragraph('  '.join(v for v in (meta['account'],meta['day']) if v),align=Align.CENTER)
    subtitle.paragraph_format.keep_with_next=True
    missing=embedded=characters=volume=0
    for index,(kind,value) in enumerate(blocks):
        if kind=='text':
            value=BAD_XML.sub('',value).strip()
            if not value: continue
            level,face=next(((i,f) for i,(pat,f) in enumerate(LEVELS) if pat.match(value)),(None,BODY))
            p=paragraph(value,face,indent=32)
            if level is not None:
                p._p.get_or_add_pPr().append(element('outlineLvl',val=level))
                # Avoid forcing a long numbered list onto the next page as a unit.
                nxt=blocks[index+1] if index+1<len(blocks) else None
                if nxt and nxt[0]=='text' and len(value)<70 and not any(pat.match(nxt[1].strip()) for pat,_ in LEVELS):
                    p.paragraph_format.keep_with_next=True
            characters+=len(value)
        elif kind=='image':
            try:
                if volume>60*1024**2 or embedded+missing>=150:raise ValueError('图片过多')
                data,w,h=load_image(value)
                volume+=len(data)
                p=format_para(doc.add_paragraph(),Align.CENTER,line=None)
                p.add_run().add_picture(BytesIO(data),width=Cm(w),height=Cm(h))
                embedded+=1
            except (ValueError,KeyError,OSError,TypeError,OverflowError,Image.DecompressionBombError):
                missing+=1
                paragraph('〔图片未能获取〕',align=Align.CENTER,line=None)
        elif kind=='media':
            paragraph('〔音视频等内容请查看原文〕',align=Align.CENTER)
    if not (characters or embedded):raise ValueError('未取得可保存的正文或图片。')
    for label,key in [('来源：','account'),('发布时间：','day'),('原文链接：','url')]:
        p=paragraph(label,align=Align.RIGHT)
        p.paragraph_format.right_indent=Pt(64)
        p.paragraph_format.keep_together=True
        p.paragraph_format.keep_with_next=key!='url'
        val=BAD_XML.sub('',meta.get(key,'') or '未提供')
        r=font(p.add_run(val))
        if key=='url' and meta.get(key):
            link=element('hyperlink')
            link.set(qn('r:id'),p.part.relate_to(val,RT.HYPERLINK,is_external=True))
            link.append(r._r)
            p._p.append(link)
    buf=BytesIO()
    doc.save(buf)
    return buf.getvalue(),dict(images=embedded,missing=missing,characters=characters)
