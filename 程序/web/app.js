'use strict'
const $=id=>document.getElementById(id)
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const icons={
 search:'M20.5 20.5 16 16 M18 10.5a7.5 7.5 0 1 1-15 0a7.5 7.5 0 1 1 15 0',
 library:'M3 4h4v16H3z M10 4h4v16h-4z M16 5l3-1 3 15-3 1z',
 book:'M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1Z',
 upload:'M12 16V3m-5 5 5-5 5 5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
 download:'M12 3v13m-5-5 5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
 help:'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0M9 9a3 3 0 0 1 6 0c0 2-3 2.3-3 4.5M12 17h.01',
 x:'M5 5l14 14M19 5 5 19',arrow:'M3 12h17m-7-7 7 7-7 7',down:'M5 9l7 7 7-7',up:'M5 15l7-7 7 7',left:'M15 5l-7 7 7 7',right:'M9 5l7 7-7 7',
 sync:'M20 9a8.5 8.5 0 0 0-14.8-3L3 9m0-5v5h5m-4 6a8.5 8.5 0 0 0 14.8 3l2.2-3m0 5v-5h-5',
 date:'M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2M8 3v4m8-4v4M3 10h18M8 14h2m4 0h2',
 chart:'M4 4v16h17M9 15v-4m5 4V6m5 9V9',
 user:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M5 21v-1a7 5 0 0 1 14 0v1',
 sort:'M3 6h12M3 11h9M3 16h6M17 9v12m-4-4 4 4 4-4',dual:'M8 9l4-5 4 5M8 15l4 5 4-5',
 open:'M14 4h6v6M20 4l-9 9M10 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5',
 time:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',
 fire:'M12 2c1 6-8 8-8 13a8 7 0 0 0 16 0c0-2-1-5-4-8l-1 4c-.2-4-.5-6-3-9zm0 20c-4-1-4-4 0-8 4 4 4 7 0 8',
 info:'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0M12 11v5m0-9v.2',
 trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15m-8 4v7m4 0v-7',
 copy:'M9 9h12v12H9zM15 6V3H3v12h3',edit:'M4 16 17 3l4 4-13 13-5 1zM14 6l4 4',
 file:'M6 2h8l5 5v15H5V2zm8 0v6h5M9 12h6m-6 5h6',
 check:'M4 12l5 5L20 6',bulb:'M8 17c0-4-3-4-3-8a7 7 0 1 1 14 0c0 4-3 4-3 8zM10 21h4'
}
const icon=(name,cl='')=>`<svg class="icon ${name} ${cl}" aria-hidden="true" viewBox="0 0 24 24"><path d="${icons[name]}"/></svg>`
document.querySelectorAll('[data-icon]').forEach(e=>e.innerHTML=icon(e.dataset.icon))
$('waves').innerHTML=Array.from({length:21},(_,i)=>`<path d="M 0 ${165+i*3} C 221 ${33+i*12}, 246 ${323-i*2}, 443 ${180+i*2} S 620 ${130+i*9}, 690 ${96+i*6}"/>`).join('')
let mode='net',kind='hot',term='',rows=[],view=[],historyList=[],selected=new Set(),page=1,stamp='',label='',warning='',pending=0,loading=false,failed='',timer,editId=null,preview=null,lastPickIdx=null,authorTimer=null
const rankUrl='https://www.moyudata.com/hot/wechat'
const queryUrl=q=>'https://www.sogou.com/iweixin?tab=weixin_vertical&query='+encodeURIComponent(q)+'&s_from=input'
const ext=(href,text,cls='')=>`<a class="${cls}" href="${esc(href)}" rel="noopener noreferrer" target="_blank">${text}</a>`
const fmt=n=>Number(n).toLocaleString('zh-CN')
function countNum(value){
 if(!value)return null
 const s=value.replace(/\+$/,'')
 return Math.round(parseFloat(s)*({'万':10000,'千':1000,'亿':100000000}[s.slice(-1)]||1))
}
const pretty=s=>/^\d+$/.test(s)?fmt(s):esc(s)
const normalize=s=>s.normalize('NFKC').toLowerCase().replace(/\s/g,'')
const tokens=q=>q.split(/[,，、\n]/).map(x=>x.trim()).filter(Boolean)
const matches=(d,q)=>!tokens(q).length||tokens(q).some(k=>normalize(d.title+' '+d.account+' '+d.summary+' '+d.url+' '+(d.note||'')+' '+(d.tags||[]).join(' ')).includes(normalize(k)))
function highlight(s){
 const keys=tokens(mode==='channel'?$('author').value:term).flatMap(s=>mode==='channel'?s.split(/\s+/):[s]).filter(Boolean).map(x=>x.replace(/[.*+?^$`{}()|[\]\\]/g,'\\$&'))
 if(!keys.length||kind==='hot')return esc(s)
 return s.split(new RegExp('('+keys.join('|')+')','gi')).map((piece,i)=>i%2?'<mark>'+esc(piece)+'</mark>':esc(piece)).join('')
}
function toast(t){
 const el=$('toast')
 if($('modal').open){$('modal').append(el);el.style.position='absolute'}
 else{document.body.append(el);el.style.position='fixed'}
 el.textContent=t;el.hidden=false;clearTimeout(timer);timer=setTimeout(()=>el.hidden=true,3400)
}
async function api(path,data={},fileType){
 const res=await fetch('/'+path,{method:'POST',headers:{'X-Shiwen':'1','X-Type':fileType||'','Content-Type':fileType?'application/octet-stream':'application/json'},body:fileType?data:JSON.stringify(data)})
 if(res.ok&&['export','backup'].includes(path))return res.blob()
 const a=await res.json()
 if(!res.ok)throw new Error(a.error||'请求失败')
 return a
}
function errorMsg(e){return e instanceof TypeError?'无法连接本地服务，请重新打开拾文。':e.message}
function updateStats(data){
 $('libSize').textContent=data.total?fmt(data.total):''
 historyList=data.recent||[]
 if(mode==='channel'){archive.quick();return}
 if(mode==='net'){
  let prior=historyList.length
  $('quick').innerHTML=`<span class="caption">${icon(prior?'time':'bulb')}${prior?'最近搜索':'试试搜索'}</span>`+
  (prior?historyList.slice(0,4).map(a=>a.term):['人工智能','教育创新','职场成长','城市漫步']).map(q=>`<button data-quick="${esc(q)}" title="${prior?'打开上次结果':'联网搜索'} · ${esc(q)}">${esc(q)}</button>`).join('')+(prior?`<button class="ic" id="clear" title="清空搜索历史" aria-label="清空搜索历史">${icon('trash')}</button>`:'')
 }else $('quick').textContent=`已收录 ${fmt(data.total)} 篇文章  ·  已收藏 ${fmt(data.marked)} 篇  ·  仅检索本地数据`
}
function nav(which){
 mode=which
 archive.resetView()
 const act=which==='channel'
 $('author').placeholder=act?'搜标题、标签、笔记  /':'筛选公众号'
 $('author').setAttribute('aria-label',$('author').placeholder)
 $('term').setAttribute('aria-label',act?'公众号名称':'关键词')
 $('term').maxLength=act?2800:300
 $('refresh').hidden=false
 document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.go===mode))
 $('heading').textContent=({net:'公众号文章搜索',lib:'本地文库',fav:'我的收藏'})[mode]
 $('goName').textContent=mode==='net'?'联网搜索':'本地搜索'
 $('term').placeholder=mode==='net'?'输入关键词或公众号名，多个关键词用逗号分隔':'搜索已保存的标题、摘要或公众号'
 $('term').value='';$('erase').hidden=true
 if(act){$('heading').textContent='公众号历史文章';$('goName').textContent='查找公众号';$('term').placeholder='输入公众号名称，例如 政驱动，或粘贴含 __biz 的微信长链接'}
 $('quick').textContent=''
}
function reset(redraw=true){
 desk.reset()
 for(const id of ['period','minimum','from','to','author'])$(id).value=''
 $('range').hidden=true;page=1;selected.clear()
 if(redraw)render()
}
function apply(data,what,q){
 term=q;kind=what;rows=data.rows;warning=data.warning||'';label=data.label||''
 stamp=data.time?.slice(5,16)||'';failed='';loading=false
 $('term').value=term;$('erase').hidden=!term
 if(what==='recent')warning=warning||'这是已保存的搜索结果，点击“重新搜索”可联网更新。'
 $('sort').value=what==='hot'?'reads':'rank'
 reset(false);updateStats(data);render()
}
async function load(what,q='',refresh=false){
 const seq=++pending
 term=q;kind=what;loading=true;failed='';rows=[];warning='';stamp='';label=''
 reset(false);$('term').value=q;$('erase').hidden=!q
 $('submit').disabled=true
 render()
 try{
  const data=await api(({lib:'library',fav:'library',hot:'hot',recent:'recent',search:'search'})[what],{term:q,refresh,marked:what==='fav'})
  if(pending===seq)apply(data,what,q)
 }catch(e){
  if(pending!==seq)return
  loading=false;failed=errorMsg(e);render()
 }finally{if(pending===seq)$('submit').disabled=false}
}
function show(which){nav(which);if(which==='channel')archive.home();else load(which==='net'?'hot':which)}
function search(q){
 q=q.trim()
 if(mode==='channel'){archive.search(q);return}
 if(mode==='net'){
  if(!q){show('net');return}
  if(tokens(q).length>5||tokens(q).some(q=>q.length>120)){toast('最多输入 5 组关键词，每组 120 字以内。');return}
  load('search',q)
 }else if(kind==='imported'||loading||failed){load(mode,q)}
 else{term=q;reset()}
}
function ymd(d){return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')}
function sortFilter(){
 const period=$('period').value,minimum=$('minimum').value,author=normalize($('author').value),sort=$('sort').value
 let lo='',hi=''
 if(mode==='channel'&&period.startsWith('year-')){lo=period.slice(5)+'-01-01';hi=period.slice(5)+'-12-31'}
 else if(period==='custom'){lo=$('from').value;hi=$('to').value}
 else if(period){const d=new Date();hi=ymd(d);d.setDate(d.getDate()+1-Number(period));lo=ymd(d)}
 $('range').hidden=period!=='custom';$('reset').hidden=!(period||minimum||author)
 view=rows.filter(d=>{
  if(mode!=='net'&&mode!=='channel'&&term&&!matches(d,term))return false
  if(!desk.accepts(d))return false
  if(author&&(mode==='channel'?!desk.contains(d,$('author').value):!normalize(d.account).includes(author)))return false
  if((lo||hi)&&(!d.day||d.day<lo||(hi&&d.day>hi)))return false
  if(minimum==='-1')return !d.reads
  return minimum===''||!!d.reads&&countNum(d.reads)>=Number(minimum)
 })
 if(sort!=='rank'){
  const asc=sort.endsWith('Asc'),k=sort.replace('Asc','')
  view.sort((a,b)=>{
   if(!a[k]||!b[k])return (!a[k])-(!b[k])
   return (asc?1:-1)*(k==='day'?a.day.localeCompare(b.day):countNum(a[k])-countNum(b[k]))
  })
 }
 document.querySelectorAll('[data-sort]').forEach(b=>{
  const on=sort.startsWith(b.dataset.sort)
  b.classList.toggle('active',on)
  b.querySelector('i').innerHTML=icon(on?(sort.endsWith('Asc')?'up':'down'):'dual')
 })
}
function tableRow(d,index,max){
 const title=d.title||'未命名文章',n=countNum(d.reads)
 const showSummary=d.summary&&kind!=='hot'
 const open=d.url?ext(d.url,icon('open'),'ic'):d.channel?`<button class="ic" data-resolve="${d.id}" title="获取原文链接" aria-label="获取原文链接">${icon('sync')}</button>`:`<button class="ic" data-find="${d.id}" title="按标题联网搜索" aria-label="按标题联网搜索">${icon('search')}</button>`
 return `<tr class="${selected.has(d.id)?'selected':''}">
  <td><input type="checkbox" data-pick="${d.id}" aria-label="选择第 ${index} 篇" ${selected.has(d.id)?'checked':''}></td>
  <td><span class="order ${kind==='hot'&&index<4?'place'+index:''}">${index}</span></td>
  <td><button class="doc" data-doc="${d.id}" title="${esc(title)}">${highlight(title)}</button>${desk.meta(d)}${showSummary?`<div class="snip">${highlight(d.summary)}</div>`:''}</td>
  <td>${mode==='channel'?desk.stateSelect(d):d.account?`<button class="by" data-by="${esc(d.account)}" title="筛选 · ${esc(d.account)}">${highlight(d.account)}</button>`:'—'}</td>
  <td class="when">${d.day||'—'}</td>
  <td>${n===null?`<button class="unknown" data-fill="${d.id}" title="点击补录阅读量">未知</button>`:`<button class="read" data-fill="${d.id}" title="${esc(d.readFrom)} · 点击编辑">${pretty(d.reads)}</button><div class="meter"><div style="width:${Math.round(n*100/max)}%"></div></div>`}</td>
  <td>${d.likes?pretty(d.likes):'—'}</td>
  <td><div class="controls"><button class="ic ${d.marked?'on':''}" data-star="${d.id}" title="${d.marked?'取消收藏':'收藏'}" aria-label="${d.marked?'取消收藏':'收藏'}">${icon('book')}</button>${d.url?open.replace('<a ','<a title="打开微信原文" aria-label="打开微信原文" '):open}</div></td>
 </tr>`
}
function pageRows(){const size=+$('size').value;return view.slice((page-1)*size,page*size)}
function selectionState(){
 desk.selectBar()
 let current=pageRows(),n=current.filter(d=>selected.has(d.id)).length
 $('pickPage').checked=n>0&&n===current.length;$('pickPage').indeterminate=n>0&&n<current.length
 $('count').innerHTML=`共 ${fmt(view.length)} 篇${selected.size?` · 已选 ${selected.size} 篇<button class="link" id="uncheck">取消选择</button>`:''}`+(view.length>current.length&&selected.size!==view.length?'<button class="link" id="all">全选筛选结果</button>':'')
 $('scope').textContent=selected.size?`导出所选 ${selected.size} 篇`:`导出筛选结果 ${fmt(view.length)} 篇`
 $('export').querySelector('span').textContent=selected.size?'导出 ('+selected.size+')':'导出'
}
function render(){
 const hot=kind==='hot',net=mode==='net',online=net&&!hot
 desk.tagOptions();sortFilter();desk.repaint()
 const known=view.filter(d=>d.reads).length
 let title=hot?'公开热榜':online?'搜索结果':kind==='imported'?'本次导入':mode==='fav'?'收藏文章':'全部文章'
 $('title').innerHTML=icon(hot?'fire':net?'search':mode==='fav'?'book':'library')+title
 $('sub').innerHTML=loading?'':hot?ext(rankUrl,'墨鱼数据'+icon('open'))+' · 近 30 天精选'+(label?' · 更新于 '+esc(label):stamp?' · 保存于 '+esc(stamp):''):`${fmt(view.length)} 篇文章 · ${fmt(known)} 篇有阅读量${online&&stamp?' · 搜索于 '+esc(stamp):''}`
 $('moreImport').hidden=hot||!view.length
 $('refresh').querySelector('span').textContent=hot?'刷新榜单':net?'重新搜索':kind==='imported'?'查看文库':'刷新文库'
 $('refresh').disabled=loading;$('export').disabled=!view.length;$('menu').hidden=true
 const aboutReads=online&&view.length&&!known&&!warning
 $('notice').hidden=!warning&&!aboutReads
 $('notice').classList.toggle('plain',!!aboutReads)
 $('notice').innerHTML=aboutReads?icon('info')+' 公开检索未提供阅读量。可以批量补录、导入表格，或点击“未知”识别单篇截图。':esc(warning)+(warning&&net?ext(hot?rankUrl:queryUrl(tokens(term)[0]),'打开来源页 ↗'):'')
 $('filters').hidden=loading||!!failed||!rows.length
 $('table').hidden=!view.length
 $('empty').hidden=!!view.length
 document.querySelector('.pager').hidden=!view.length
 $('foot').innerHTML=hot?icon('info')+'榜单仅显示公开前 10 条，阅读量按来源展示精度记录。点击放大镜可按标题查找原文。':online?icon('info')+'搜狗微信通常不显示阅读量。点击“未知”可录入数字或粘贴截图，也可导入表格补全。'+ext(queryUrl(tokens(term)[0]),' 查看来源 ↗'):icon('info')+'所有数据都保存在本机。点击标题查看详情，点击阅读量可补录或修改数据。'
 if(mode==='channel')archive.paint()
 if(!view.length){
  if(mode==='channel'&&!rows.length){archive.empty();$('list').innerHTML='';return}
  let emptyTitle=failed?'暂时没有取到数据':loading?(hot?'正在读取公开热榜…':net?'正在检索公众号文章…':'正在打开文库…'):rows.length?'没有符合条件的文章':online?'未找到相关文章':mode==='fav'?'还没有收藏文章':'文库里还没有文章'
  let text=failed|| (loading?'':rows.length?'可以清除筛选条件，或换个关键词。':online?'试试更简短的关键词，或在来源页查找。':mode==='fav'?'点击文章旁边的书签图标，即可收藏。':'联网搜索或导入数据后，文章会自动保存在这里。')
  let cta=loading?'':rows.length?'<button id="resetAll" class="line">清除筛选</button>':net?ext(hot?rankUrl:queryUrl(tokens(term)[0]),'打开来源页 ↗','line'):'<button class="line" data-go="net">去搜索</button>'
  $('empty').innerHTML=icon(loading?'sync':'file',loading?'spin':'')+`<h3>${esc(emptyTitle)}</h3><p>${esc(text)}</p>${cta}`
  $('list').innerHTML='';return
 }
 const size=+$('size').value,pages=Math.ceil(view.length/size)
 page=Math.min(page,pages);$('pageNo').textContent=page+' / '+pages
 $('prev').disabled=page<=1;$('next').disabled=page>=pages
 const max=view.reduce((m,d)=>Math.max(m,countNum(d.reads)||0),1)
 $('list').innerHTML=pageRows().map((d,i)=>tableRow(d,(page-1)*size+i+1,max)).join('')
 selectionState()
}

const fields={reads:'阅读量',likes:'点赞',wows:'在看',comments:'评论',shares:'分享'}
function modal(title,content,bottom='',wide=false){
 $('dialogTitle').textContent=title;$('content').innerHTML=content;$('content').scrollTop=0;$('bottom').innerHTML=bottom
 $('modal').classList.toggle('wide',wide)
 if(!$('modal').open)$('modal').showModal()
}
function dismiss(){
 $('modal').close();editId=null;preview=null
}
$('modal').addEventListener('close',()=>{editId=null;preview=null;$('toast').hidden=true;document.body.append($('toast'))})
function docById(i){return rows.find(d=>d.id===Number(i))}
async function edit(id,changes){
 const data=await api('edit',{id:Number(id),changes})
 const current=docById(id)
 if(current)Object.assign(current,data.doc)
 if(mode==='fav'&&!data.doc.marked){rows=rows.filter(d=>d.id!==Number(id));selected.delete(Number(id))}
 updateStats(data);render()
}
function details(id,focus=false){
 const d=docById(id)
 if(!d)return
 editId=Number(id)
 const pos=view.findIndex(x=>x.id===editId)
 const hasPrev=pos>0,hasNext=pos>=0&&pos<view.length-1
 const navBar=pos>=0?`<div class="detailNav"><span>第 ${pos+1} / ${view.length} 篇</span><div class="inline"><button type="button" id="detailPrev" ${hasPrev?'':'disabled'} title="上一篇（Alt+←）">← 上一篇</button><button type="button" id="detailNext" ${hasNext?'':'disabled'} title="下一篇（Alt+→）">下一篇 →</button></div></div>`:''
 const extra=d.url.includes('signature=')?'<p class="hint">搜狗提供的是临时链接，可能失效或需要微信验证。可按标题重搜，或在下方保存微信里复制的长期链接。</p>':''
 modal('文章详情',`
  ${navBar}
  <h3>${esc(d.title)||'未命名文章'}</h3>
  <p class="hint">${[d.account,d.day,d.origin].filter(Boolean).map(esc).join('　·　')}${d.ref?'　'+ext(d.ref,'来源页 ↗'):''}</p>
  ${d.summary?`<p class="summary">${esc(d.summary)}</p>`:''}
  <div class="toolbar">
   ${d.url?ext(d.url,icon('open')+'打开原文','line'):''}
   ${d.channel?(!d.url?`<button class="line" data-resolve="${d.id}">${icon('sync')}获取原文链接</button>`:''):d.title?`<button class="line" data-find="${d.id}">${icon('search')}按标题重搜</button>`:''}
   <button class="link" id="copy">${icon('copy')}复制${d.url?'链接':'标题'}</button>
  </div>${extra}
  <div class="rule"></div>
  ${desk.editor(d)}
  <details class="metricsFold" ${focus||d.reads?'open':''}><summary>阅读量与互动数据</summary>
  <p class="hint">${d.reads?'阅读量来源　'+esc(d.readFrom)+'　'+esc(d.readTime):'来源未提供阅读量。留空表示未知，支持 0、1.2万、10万+ 等格式。'}</p>
  <div class="editor">${Object.entries(fields).map(([k,name])=>`<label>${name}<input type="text" id="m-${k}" value="${esc(d[k])}" maxlength="22" autocomplete="off" placeholder="未知"></label>`).join('')}</div>
  <div class="ocr"><input type="file" id="snap" accept=".png,.jpg,.jpeg,.bmp" hidden>
   <button id="pickSnap" class="link">${icon('upload')}选择截图</button>也可按 Ctrl+V 粘贴单篇阅读量截图，仅在本机识别
   <div id="detected"></div>
  </div>
  </details><label class="linkInput">微信原文链接<input id="articleLink" type="url" placeholder="可粘贴 https://mp.weixin.qq.com/s/…" value="${esc(d.url)}"></label>
  <div class="bad" id="editIssue"></div>
 `,`<button class="line push" id="favDoc">${icon('book')}${d.marked?'取消收藏':'收藏文章'}</button><button class="line dangerBtn" id="delDoc" title="从本机文库删除">删除</button><button class="line" data-close>取消</button>${hasNext?'<button class="line" id="saveNext" title="保存并打开下一篇">保存并下一篇</button>':''}<button id="saveDoc" class="primary" title="Ctrl+Enter">保存修改</button>`)
 if($('detailPrev'))$('detailPrev').onclick=()=>details(view[pos-1].id)
 if($('detailNext'))$('detailNext').onclick=()=>details(view[pos+1].id)
 $('favDoc').onclick=async()=>{
  try{await edit(id,{marked:!d.marked});if(mode==='fav'&&!d.marked)dismiss();else $('favDoc').innerHTML=icon('book')+(d.marked?'取消收藏':'取消收藏'&&'收藏文章')}
  catch(e){toast(errorMsg(e))}
 }
 $('delDoc').onclick=()=>desk.confirmDelete([Number(id)])
 $('copy').onclick=async()=>{try{await navigator.clipboard.writeText(d.url||d.title);toast('已复制')}catch{toast('无法访问剪贴板，请手动复制。')}}
 async function persist(andNext=false){
  const changes=Object.fromEntries(Object.keys(fields).map(k=>[k,$('m-'+k).value.trim()]))
  if($('articleLink').value.trim()!==d.url)changes.url=$('articleLink').value.trim()
  Object.assign(changes,desk.fieldsFor(d))
  try{
   await edit(id,changes)
   if(andNext&&hasNext){details(view[pos+1].id);toast('已保存，已切换下一篇')}
   else{dismiss();setTimeout(()=>toast('数据已保存'),60)}
  }catch(e){if($('editIssue'))$('editIssue').textContent=errorMsg(e)}
 }
 $('saveDoc').onclick=()=>persist(false)
 if($('saveNext'))$('saveNext').onclick=()=>persist(true)
 $('pickSnap').onclick=()=>$('snap').click()
 $('snap').onchange=e=>ocr(e.target.files[0])
 if(focus){$('m-reads').focus();$('m-reads').select()}
}
async function ocr(file){
 const target=$('detected')
 if(!file||!target)return
 target.textContent='正在本机识别…'
 try{
  if(file.size>12582912)throw new Error('图片请控制在 12 MB 以内。')
  const data=await api('ocr',file,'image')
  if(target!==$('detected'))return
  const keys=Object.keys(data.values)
  for(const key of keys)$('m-'+key).value=data.values[key]
  target.textContent=(keys.length?'已填入 '+keys.map(k=>fields[k]).join('、')+'，请核对后再保存。':'未识别出带标签的数字，请根据下方文字手动填写。')+'\n'+data.text
 }catch(e){target.textContent=errorMsg(e)}
}
document.addEventListener('paste',event=>{
 if(editId===null||!$('modal').open)return
 const f=Array.from(event.clipboardData.files).find(f=>f.type.startsWith('image/'))
 if(f){event.preventDefault();ocr(f)}
})
function importBox(paste=false){
 preview=null
 modal('导入文章数据',`
  <div class="tabRow"><button id="fileTab" class="${paste?'':'active'}">本地文件</button><button id="textTab" class="${paste?'active':''}">粘贴表格</button></div>
  ${paste?`<textarea id="pasteBox" aria-label="表格内容" placeholder="从 Excel 或 WPS 复制带表头的行，也可以粘贴 CSV。&#10;标题,公众号,发布日期,阅读量,点赞数"></textarea>`:
  `<input id="file" type="file" accept=".xlsx,.xls,.csv,.tsv,.txt,.json,.htm,.html" hidden>
   <button class="drop" style="width:100%" id="drop">${icon('upload')}<b>选择文件，或将文件拖到这里</b><small>XLSX、XLS、CSV、TSV、TXT、JSON、搜索结果 HTML</small></button>`}
  <div class="importFoot"><span class="hint">第一张表，最多 10,000 行、12 MB。数据留在本机。</span><button class="link" id="template">${icon('download')}下载 Excel 模板</button></div>
  <div id="preview"></div>
  <div class="rule"></div>
  <p class="hint">至少需要标题或微信文章链接。补录时建议保留标题、公众号、日期和链接。系统先按链接匹配，再看标题、账号和日期。匹配到的非空字段将更新已有记录，空白值不覆盖。</p>
  <p class="hint">支持 1,200、1.2万、10万+ 等读数。也可以先导出检索结果，填好阅读量后再导入。HTML 支持已保存的微信文章、搜狗微信结果页和墨鱼公众号公开榜，仅读取文件中已有的字段。</p>
 `,`<button class="line" data-close>取消</button>${paste?'<button id="parse" class="line">预览数据</button>':''}<button id="commit" disabled class="primary">确认导入</button>`,true)
 $('fileTab').onclick=()=>importBox()
 $('textTab').onclick=()=>importBox(true)
 $('template').onclick=()=>download('xlsx',true)
 if(paste){
  $('pasteBox').focus()
  $('pasteBox').oninput=()=>{preview=null;$('commit').disabled=true;$('preview').innerHTML=''}
  $('parse').onclick=()=>readFile(new Blob([$('pasteBox').value]),'粘贴内容.csv')
 }else{
  $('drop').onclick=()=>$('file').click()
  $('file').onchange=e=>readFile(e.target.files[0])
  $('drop').ondragover=e=>{e.preventDefault();$('drop').classList.add('over')}
  $('drop').ondragleave=()=>$('drop').classList.remove('over')
  $('drop').ondrop=e=>{e.preventDefault();$('drop').classList.remove('over');readFile(e.dataTransfer.files[0])}
 }
 $('commit').onclick=async()=>{
  if(!preview)return
  $('commit').disabled=true
  try{
   const data=await api('commit',{rows:preview})
   ++pending;$('submit').disabled=false
   dismiss();nav('lib');apply(data,'imported','')
   setTimeout(()=>toast(`新增 ${data.added} 篇，更新 ${data.changed} 条，去重后共 ${data.rows.length} 篇`),60)
  }catch(e){toast(errorMsg(e));if($('commit'))$('commit').disabled=false}
 }
}
let readVersion=0
async function readFile(file,name=file?.name){
 if(!file)return
 const target=$('preview'),v=++readVersion
 preview=null;$('commit').disabled=true;target.innerHTML='<p class="hint">正在本机解析…</p>'
 try{
  if(file.size>12582912)throw new Error('文件超过 12 MB，请分批导入。')
  const {rows:items,issues}=await api('preview',file,name.split('.').pop().toLowerCase())
  if(v!==readVersion||target!==$('preview'))return
  preview=items
  const n=items.filter(r=>r.reads).length
  target.innerHTML=`<h4>${esc(name)}　·　${fmt(items.length)} 条，其中 ${fmt(n)} 条有阅读量</h4>
   ${issues.length?`<div class="notice">${issues.map(esc).join('。')}</div>`:''}
   <div class="preview"><table><thead><tr><th>预览前 5 条</th><th>公众号</th><th>发布日期</th><th>阅读量</th><th>点赞</th></tr></thead><tbody>${items.slice(0,5).map(d=>`<tr><td>${esc(d.title)||'仅链接'}</td><td>${esc(d.account)}</td><td>${d.day}</td><td>${pretty(d.reads)||'未知'}</td><td>${pretty(d.likes)||'—'}</td></tr>`).join('')}</tbody></table></div>`
  $('commit').disabled=false
 }catch(e){target.innerHTML=`<div class="notice">${esc(errorMsg(e))}</div>`}
}
async function download(format,template=false){
 $('menu').hidden=true
 const ids=template?[]:view.filter(d=>!selected.size||selected.has(d.id)).map(d=>d.id)
 try{
  const blob=await api('export',{format,ids,template})
  const suffix=selected.size?'所选'+ids.length:ids.length+'篇'
  const link=document.createElement('a')
  link.href=URL.createObjectURL(blob)
  link.download=(template?'拾文-导入模板':'拾文-'+(term||$('title').textContent).replace(/[\\/:*?"<>|]/g,'_').slice(0,38)+'-'+suffix+'-'+ymd(new Date()))+'.'+format
  document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),30000)
  toast(template?'已生成模板':`已生成 ${ids.length} 篇文章的导出文件`)
 }catch(e){toast(errorMsg(e))}
}
function batchBox(){
 const subset=selected.size?view.filter(d=>selected.has(d.id)):pageRows()
 if(subset.length>500){toast('一次最多批量录入 500 篇，更多文章请用表格导入。');return}
 const html=subset.map((d,i)=>`<tr>
  <td>${i+1}</td><td><strong>${esc(d.title)||'仅链接'}</strong><br><small>${esc(d.account)}　${d.day}</small> ${d.url?ext(d.url,'原文 ↗'):''}</td>
  <td><input type="text" data-order="${i}" value="${esc(d.reads)}" placeholder="未知" maxlength="22" aria-label="第 ${i+1} 行阅读量"></td>
 </tr>`).join('')
 modal('批量补充阅读量',`
  <p class="hint">按${selected.size?'勾选结果':'当前页'}顺序录入 ${subset.length} 篇。可从表格复制一列数字，在对应起始行粘贴。空行保留原值，按回车跳到下一篇。</p>
  <div class="preview bulk"><table><thead><tr><th>序号</th><th>文章与公众号</th><th>阅读量</th></tr></thead><tbody>${html}</tbody></table></div>
 `,`<button id="loadSheet" class="link push">${icon('upload')}改用表格导入</button><span class="bad" id="batchIssue"></span><button class="line" data-close>取消</button><button class="primary" id="saveBatch">保存阅读量</button>`,true)
 const inputs=Array.from(document.querySelectorAll('.bulk input'))
 inputs.forEach((input,i)=>{
  input.onfocus=()=>input.select()
  input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();inputs[i+1]?.focus()}}
  input.onpaste=e=>{
   const txt=e.clipboardData.getData('text/plain').replace(/\r/g,'').replace(/\n$/,'')
   if(!/[\n\t]/.test(txt))return
   e.preventDefault()
   const vals=txt.split('\n')
   if(txt.includes('\t')||vals.length+i>inputs.length){$('batchIssue').textContent='请粘贴单列，且行数不超过剩余篇数。';return}
   $('batchIssue').textContent=''
   vals.forEach((v,j)=>{if(v.trim())inputs[i+j].value=v.trim()})
  }
 })
 $('loadSheet').onclick=()=>importBox()
 $('saveBatch').onclick=async()=>{
  const values=inputs.map((input,i)=>({id:subset[i].id,num:i+1,prior:subset[i].reads,value:input.value.trim()})).filter(item=>item.value&&item.value!==item.prior)
  if(!values.length){dismiss();return}
  $('saveBatch').disabled=true
  try{
   const data=await api('batch',{values})
   for(const d of data.rows){const item=docById(d.id);if(item)Object.assign(item,d)}
   dismiss();updateStats(data);render();setTimeout(()=>toast(`已更新 ${data.rows.length} 篇阅读量`),60)
  }catch(e){if($('batchIssue')){$('batchIssue').textContent=errorMsg(e);$('saveBatch').disabled=false}}
 }
}
async function mcpSettings(){
 modal('连接其他工具 · MCP',`
  <div class="mcpSetup">
   <p>默认可查询本地公众号、检索文章和查看摘要。无需打开拾文窗口。不提供笔记、标签、收藏状态或登录凭据。</p>
   <h4>按需开放更多功能</h4>
   <label><input type="checkbox" id="mcpExport"><span>允许导出文件<small>写入本机「数据 / MCP导出」，每次创建新文件。</small></span></label>
   <label><input type="checkbox" id="mcpOnline"><span>允许联网查号和管理同步<small>需保持本地服务运行并在拾文扫码。同步会更新文库。</small></span></label>
   <div class="mcpFormat"><b id="mcpCount">3 个工具</b><select id="mcpFormat" aria-label="配置格式"><option value="json">通用 JSON</option><option value="toml">TOML</option></select></div>
   <textarea spellcheck="false" id="mcpCode" aria-label="MCP 配置" readonly rows="8" placeholder="正在读取本机路径…"></textarea>
   <p class="hint">将配置合并到可信客户端的 MCP 设置，选择 stdio 后重启连接。选项只改变下方配置，修改已有连接需重新粘贴。外部工具可能把查询结果发给其模型服务。</p>
  </div>`,'<button class="line push" id="mcpBack">返回帮助</button><button class="primary" id="copyMcp" disabled>复制配置</button>')
 $('mcpBack').onclick=help
 const code=$('mcpCode')
 try{
  const base=await api('mcp/config')
  if(!code.isConnected)return
  function showConfig(){
   const entry={command:base.command,args:[...base.args]}
   const online=$('mcpOnline').checked,exporting=$('mcpExport').checked
   if(exporting)entry.args.push('--export')
   if(online)entry.args.push('--online')
   $('mcpCount').textContent=(3+Number(exporting)+4*Number(online))+' 个工具 · stdio'
   code.value=$('mcpFormat').value==='json'?JSON.stringify({mcpServers:{shiwen:entry}},null,2):
    '[mcp_servers.shiwen]\ncommand = '+JSON.stringify(entry.command)+'\nargs = '+JSON.stringify(entry.args)
  }
  for(const id of ['mcpFormat','mcpOnline','mcpExport'])$(id).onchange=showConfig
  showConfig()
  $('copyMcp').disabled=false
  $('copyMcp').onclick=async()=>{
   try{await navigator.clipboard.writeText(code.value);toast('已复制配置，请在客户端中合并并重启连接')}
   catch{code.focus();code.select();toast('已选中配置，请按 Ctrl+C 复制')}
  }
 }catch(e){if(code.isConnected)code.placeholder=errorMsg(e)}
}
function help(){
 modal('使用说明与本地服务 · v2.5.0',`
  <div class="mcpEntry"><span><b>连接其他工具</b><small>复制本机 MCP 配置，按公众号查询历史文章。</small></span><button class="line" id="mcpOpen">MCP 配置</button></div>
  <h4>v2.5.0 更新要点 <span class="verTag">当前版本</span></h4><p>① 界面与操作体验升级：顶部导航与表头吸顶、阅读状态语义胶囊、选中行强调条、4 卡 KPI 摘要条与可移除的筛选条件标签（Active Chips）；② 研究效率增强：号内搜索防抖、Shift+Click 连续勾选、文章详情支持上一篇/下一篇与保存并下一篇、点赞支持升序排列、安全删除本地文章（需二次确认）；③ 修复扫码记住登录时默认空闲时长被覆盖的细节问题；④ 全部账号面板支持搜索/排序/单号查新与链接覆盖进度条，Word 批量下载支持“重下缺图项”与直达缺链筛选；⑤ 离线 HTML 导出升级关键词高亮、复制清单与吸顶筛选栏。</p>
  <h4>常用快捷键</h4>
  <div class="kbdGrid">
   <div><span>号内搜索</span><kbd>/</kbd></div>
   <div><span>取消勾选 / 关闭弹窗</span><kbd>Esc</kbd></div>
   <div><span>连续多选文章</span><kbd>Shift + Click</kbd></div>
   <div><span>详情页保存修改</span><kbd>Ctrl + Enter</kbd></div>
   <div><span>详情页切换上下篇</span><kbd>Alt + ← / →</kbd></div>
   <div><span>详情页识别阅读量截图</span><kbd>Ctrl + V</kbd></div>
  </div>
  <h4>批量下载 Word</h4><p>选择公众号后点“批量下载”，有勾选时只下载所选文章。阅读窗口会逐篇显示原文，需要验证时由你处理。已有网页可多选 HTML 或 MHTML 在本机转换。结果保存在数据文件夹的“文章下载”中，文库备份不包含这些文件。</p>
  <h4>我的阅读与笔记</h4><p>可在列表标为待读或已读。点击标题写笔记、加标签。按 / 搜索当前号，空格表示同时包含，逗号表示任一组匹配。勾选文章可批量整理，操作后有 9 秒撤销时间。</p>
  <p>导出“离线网页”即可用浏览器直接打开可搜索的目录。常规导出不带个人笔记和标签。需要笔记时，单独选择“个人阅读笔记”。</p>
  <h4>按公众号查看历史</h4><p>首页输入名称，扫码连接微信读书，选择对应账号即可逐页同步。文章按账号编号归档，可离线筛选和导出。遇到访问限制会暂停，点击继续同步可从上次的位置恢复。遇重复页暂停时，可选择跳过重复页、标记暂告结束或全量复查。目录与原文链接分开读取，点击“补齐原文链接”可逐条核对。点击“全部账号”可总览各号状态并顺序一键查新。</p>
  <p>仅覆盖微信读书当前能列出的记录，不能证明涵盖已删除、隐藏或未收录的推送。微信读书不提供微信后台阅读量。启用“记住登录”时凭据加密保存在 ~/.config/shiwen/weread_auth.json，可随时点击“断开并忘记登录”清除。</p>
  <h4>搜索与保存</h4><p>每次可输入 1–5 组关键词，逗号分隔，分别搜索并合并去重。联网搜索会将关键词发往 ${ext('https://weixin.sogou.com/','搜狗微信')}，结果自动保存。点击最近搜索可离线回看，点击重新搜索会更新临时链接。公开搜索仅覆盖来源收录的文章。</p>
  <h4>阅读量从哪里来</h4><p>关键词检索通常只有标题、摘要、公众号、日期和原文链接。未知阅读量不计作 0，按阅读量排序时放在最后。点击标题可录入数据，或粘贴一篇文章的截图并核对。首次进入“关键词搜索”会加载 ${ext(rankUrl,'墨鱼数据公开榜')}，以后可以手动刷新。榜单数字可能经过取整，10万+ 按 10 万的下限参与排序。</p>
  <h4>筛选与导出</h4><p>点击公众号名可筛选。未勾选时按当前顺序导出全部筛选结果，勾选后只导出选中项。阅读量数值列可在电子表格中排序，原展示值另存一列。来源链接过期时，可在详情中按标题重新搜索。</p>
  <h4>隐私与退出</h4><p>服务只监听本机。文件和截图在本机处理，截图不保存。文库、收藏和搜索记录保存在程序旁的“数据”文件夹。关闭网页后仍可通过启动器再次打开。点“备份文库”可下载含个人记录的 ZIP，不含登录凭据。恢复前请先退出本地服务并阅读压缩包内的说明。</p>
 `,'<button class="line push" id="quit">退出本地服务</button><button class="line" id="backup">备份文库</button><button data-close class="primary">知道了</button>')
  $('mcpOpen').onclick=mcpSettings
  $('quit').onclick=async()=>{
  try{await api('quit');dismiss();document.body.innerHTML='<div class="empty"><h3>拾文已退出</h3>可以关闭此页。双击“拾文.exe”可再次打开。</div>'}
  catch(e){toast(errorMsg(e))}
 }
}
$('search').onsubmit=e=>{e.preventDefault();search($('term').value)}
$('term').oninput=()=>{$('erase').hidden=!$('term').value}
$('erase').onclick=()=>{$('term').value='';$('erase').hidden=true;$('term').focus();if(mode!=='net'&&mode!=='channel')search('')}
$('help').onclick=$('status').onclick=help
$('close').onclick=dismiss
$('imp').onclick=()=>importBox()
$('moreImport').onclick=batchBox
$('refresh').onclick=()=>mode==='channel'?archive.refresh():kind==='hot'?load('hot','',true):mode==='net'?load('search',term):load(mode,term)
$('export').onclick=()=>{$('menu').hidden=!$('menu').hidden}
$('pickPage').onchange=e=>{for(const d of pageRows())e.target.checked?selected.add(d.id):selected.delete(d.id);render()}
for(const id of ['minimum','period','from','to','author','sort','size']){
 if(id==='author'){
  $(id).addEventListener('input',()=>{
   clearTimeout(authorTimer)
   authorTimer=setTimeout(()=>{page=1;selected.clear();render()},120)
  })
 }else{
  $(id).addEventListener('change',()=>{page=1;if(!['sort','size'].includes(id))selected.clear();render()})
 }
}
$('reset').onclick=()=>reset()
function flip(offset){page+=offset;render();$('results').scrollIntoView({block:'start'})}
$('prev').onclick=()=>flip(-1);$('next').onclick=()=>flip(1)
document.addEventListener('keydown',e=>{if(e.key==='Escape')$('menu').hidden=true})
document.addEventListener('click',async e=>{
 if(!e.target.closest('.pop'))$('menu').hidden=true
 const el=e.target.closest('button,input[data-pick]')
 if(!el||el.disabled)return
 const a=el.dataset
 if(a.go)show(a.go)
 if(a.resolve)archive.resolve(a.resolve,el)
 if(a.close!==undefined)dismiss()
 if(a.quick)load(historyList.length?'recent':'search',a.quick)
 if(a.fmt)download(a.fmt)
 if(a.sort){$('sort').value=$('sort').value===a.sort?a.sort+'Asc':a.sort;page=1;render()}
 if(a.doc||a.fill)details(a.doc||a.fill,!!a.fill)
 if(a.by){$('author').value=a.by;selected.clear();page=1;render()}
 if(a.pick){
  const pid=+a.pick,list=pageRows(),idx=list.findIndex(x=>x.id===pid)
  if(e.shiftKey&&lastPickIdx!==null&&idx>=0){
   const [lo,hi]=idx>=lastPickIdx?[lastPickIdx,idx]:[idx,lastPickIdx]
   for(let k=lo;k<=hi;k++){
    if(el.checked)selected.add(list[k].id);else selected.delete(list[k].id)
   }
   lastPickIdx=idx;render()
  }else{
   lastPickIdx=idx>=0?idx:null
   if(el.checked)selected.add(pid);else selected.delete(pid)
   el.closest('tr').classList.toggle('selected',el.checked);selectionState()
  }
 }
 if(a.find){
  const found=docById(a.find)
  if(!found)return
  let q=found.title.replace(/[,，、]/g,' ').slice(0,120)
  if($('modal').open)dismiss()
  nav('net');load('search',q);window.scrollTo({top:0,behavior:'smooth'})
 }
 if(a.star){
  const d=docById(a.star);el.disabled=true
  try{await edit(a.star,{marked:!d.marked});toast(d.marked?'已加入收藏':'已取消收藏')}catch(e){toast(errorMsg(e));el.disabled=false}
 }
 if(el.id==='all'){selected=new Set(view.map(d=>d.id));render()}
 if(el.id==='uncheck'){selected.clear();render()}
 if(el.id==='resetAll'){if(mode!=='net'&&mode!=='channel'){term='';$('term').value='';$('erase').hidden=true}reset()}
 if(el.id==='clear'){
  modal('清空搜索历史','<p>清除本机最近搜索的快捷记录。文库中的文章、来源页和收藏会保留。</p>','<button data-close class="line">取消</button><button class="primary" id="confirmClear">清空记录</button>')
  $('confirmClear').onclick=async()=>{try{updateStats(await api('clear'));dismiss()}catch(e){toast(errorMsg(e))}}
 }
})
document.addEventListener('DOMContentLoaded',()=>show('channel'))
