'use strict'
const desk=(()=>{
 const states={unread:'未读',later:'待读',read:'已读'}
 const getState=d=>d.state||'unread',tagList=d=>d.tags||[]
 const safeStore=(k,v)=>{try{if(v===undefined)return localStorage.getItem(k);localStorage.setItem(k,v)}catch{}}
 let lastRows,calendar,phrases=[],unroll=safeStore('trendVisible')!=='no',undo=null,previousTags=''
 const scope=()=>view.filter(d=>!selected.size||selected.has(d.id))
 const splitTags=v=>v.split(/[,，、；;]/).map(s=>s.trim()).filter(Boolean)
 function reset(){
  $('readFilter').value='';$('tagFilter').value=''
  $('chartPanel').hidden=true
  if($('activeChips'))$('activeChips').hidden=true
 }
 function chips(){
  const box=$('activeChips')
  if(!box)return
  const items=[]
  const period=$('period').value
  if(period){
   const label=period==='custom'?(`日期 ${$('from').value||'最早'} 至 ${$('to').value||'最新'}`):period.startsWith('year-')?(period.slice(5)+' 年'):($('period').selectedOptions[0]?.text||period)
   items.push({k:'period',t:label})
  }
  if($('minimum').value)items.push({k:'minimum',t:'阅读量：'+($('minimum').selectedOptions[0]?.text||$('minimum').value)})
  if($('author').value.trim())items.push({k:'author',t:(mode==='channel'?'搜索：':'公众号：')+$('author').value.trim()})
  if($('readFilter').value)items.push({k:'readFilter',t:'状态：'+($('readFilter').selectedOptions[0]?.text||$('readFilter').value)})
  if($('tagFilter').value)items.push({k:'tagFilter',t:$('tagFilter').selectedOptions[0]?.text||$('tagFilter').value})
  box.hidden=!items.length
  if(!items.length)return
  box.innerHTML=items.map(c=>`<button type="button" class="chip" data-clear-chip="${c.k}" title="移除该筛选">${esc(c.t)}<i>×</i></button>`).join('')+
   (items.length>1?'<button type="button" class="chipClear" id="clearAllChips">清空全部</button>':'')
 }
 function kpis(){
  const box=$('kpiStrip')
  if(!box||mode!=='channel'||!rows.length)return
  const total=rows.length
  const linked=rows.filter(d=>d.url&&!d.url.includes('signature=')).length
  const linkPct=Math.round(linked*100/total)
  const missing=total-linked
  const known=rows.filter(d=>d.reads)
  const readPct=Math.round(known.length*100/total)
  const topRead=known.reduce((m,d)=>Math.max(m,countNum(d.reads)||0),0)
  const later=rows.filter(d=>d.state==='later').length
  const done=rows.filter(d=>d.state==='read').length
  const dates=rows.map(d=>d.day).filter(Boolean).sort()
  const span=dates.length?`${dates[0]} 至 ${dates[dates.length-1]}`:'暂无日期'
  box.innerHTML=`
   <div class="kpiCard"><span>收录文章</span><strong>${fmt(total)}<small>篇</small></strong><small>${esc(span)}</small></div>
   <button type="button" class="kpiCard" data-kpi-action="${missing?'missing':''}" title="${missing?'点击筛选待补链接的文章':'原文链接已齐备'}"><span>原文链接覆盖</span><strong>${linkPct}%<small>${linked}/${total}</small></strong><div class="kpiMeter ${missing?'warn':''}"><i style="width:${linkPct}%"></i></div><small>${missing?'缺 '+missing+' 篇 · 点击筛选':'全部可直达原文'}</small></button>
   <button type="button" class="kpiCard" data-kpi-action="known" title="点击筛选已有阅读量的文章"><span>已知阅读量</span><strong>${fmt(known.length)}<small>${readPct}%</small></strong><div class="kpiMeter"><i style="width:${readPct}%"></i></div><small>${topRead?'最高 '+fmt(topRead):'可导入或点击未知补录'}</small></button>
   <button type="button" class="kpiCard" data-kpi-action="later" title="点击筛选待读文章"><span>阅读进度</span><strong>${fmt(done)}<small>已读 · ${fmt(later)} 待读</small></strong><div class="kpiMeter"><i style="width:${Math.round(done*100/total)}%"></i></div><small>点击查看待读清单</small></button>`
 }
 function accepts(d){
  const choice=$('readFilter').value,tag=$('tagFilter').value
  if(tag&&!tagList(d).some(t=>normalize(t)===tag))return false
  switch(choice){
   case '':return true
   case 'star':return d.marked
   case 'note':return !!d.note
   case 'new':return d.isNew
   case 'missing':return !d.url||d.url.includes('signature=')
   default:return choice===getState(d)
  }
 }
 function contains(d,q){
  const string=normalize([d.title,d.note||'',...tagList(d)].join('␟'))
  return tokens(q).some(group=>group.split(/\s+/).filter(Boolean).every(t=>string.includes(normalize(t))))
 }
 function tagOptions(){
  const map=new Map()
  for(const d of rows)for(const t of tagList(d))map.set(normalize(t),t)
  const pick=$('tagFilter'),active=pick.value
  const tags=[...map].sort((a,b)=>a[1].localeCompare(b[1],'zh-CN'))
  const stamp=JSON.stringify(tags)
  if(stamp!==previousTags){
   pick.replaceChildren(new Option('全部标签',''),...tags.map(([k,t])=>new Option('#'+t,k)))
   if(map.has(active))pick.value=active
   previousTags=stamp
  }
  $('tagWrap').hidden=!tags.length
  $('newOpt').hidden=mode!=='channel'||!rows.some(d=>d.isNew)
  $('stateWrap').hidden=kind==='hot'
 }
 function stateSelect(d){
  return `<select class="stateSelect ${getState(d)}" aria-label="阅读状态 · ${esc(d.title)}" data-state-id="${d.id}">${stateOptions(getState(d))}</select>`
 }
 function stateOptions(s){
  return Object.entries(states).map(([k,v])=>`<option value="${k}" ${s===k?'selected':''}>${v}</option>`).join('')
 }
 function meta(d){
  const tags=tagList(d).slice(0,3).map(t=>`<button type="button" data-filter-tag="${esc(normalize(t))}" title="筛选该标签">#${esc(t)}</button>`).join('')
  const note=d.note?`<button data-doc="${d.id}" class="shortNote" title="查看笔记">${icon('edit')}${esc(d.note.slice(0,72))}</button>`:''
  return (d.isNew||tags||note)?`<div class="docMeta">${d.isNew?'<b>新增</b>':''}${tags}${note}</div>`:''
 }
 function editor(d){
  return `<div class="readingForm"><label>阅读状态<select id="myState">${stateOptions(getState(d))}</select></label>
  <label>标签<input id="myTags" list="tagTips" placeholder="用逗号分隔，如 政策, 案例" value="${esc(tagList(d).join('，'))}"></label></div>
  <datalist id="tagTips">${tagTips()}</datalist>
  <label class="linkInput">个人笔记<textarea id="myNote" maxlength="5000" placeholder="留下要点、想法或待查的问题。仅保存在本机，可单独导出笔记。">${esc(d.note||'')}</textarea></label>`
 }
 function tagTips(){
  return [...$('tagFilter').options].slice(1).map(o=>`<option value="${esc(o.text.slice(1))}">${esc(o.text)}</option>`).join('')
 }
 function fieldsFor(d){
  return {version:d.memoVersion||0,state:$('myState').value,tags:splitTags($('myTags').value),note:$('myNote').value}
 }
 function topicList(data){
  // Count titles, not term occurrences. Suppress substrings with near-identical contexts.
  const counts=new Map()
  for(const d of data){
   const seen=new Set()
   for(const m of d.title.matchAll(/[\u3400-\u9fff]{2,}|[a-zA-Z][a-zA-Z0-9-]{1,16}/g)){
    const word=m[0]
    if(/[a-zA-Z]/.test(word)){seen.add(word.toUpperCase());continue}
    for(let i=0;i<word.length-1;i++)for(let j=i+2;j<=Math.min(i+9,word.length);j++)seen.add(word.slice(i,j))
   }
   for(const w of seen)counts.set(w,1+(counts.get(w)||0))
  }
  const nested=new Map(),top=[]
  for(const [k,n] of counts)if(n>=2&&k.length>=3){
   for(const part of [k.slice(1),k.slice(0,-1)])nested.set(part,Math.max(n,nested.get(part)||0))
  }
  for(const [k,n] of counts){
   if(n<Math.max(2,Math.ceil(data.length*.012))||k.length>8||(nested.get(k)||0)>=n*.77)continue
   if(/^[的及与了说和到将是从以就把在有对为或用中]|[的及与了和到将是从以就把在有对为或用之]$|^(如何|为什么|今天|什么|我们|这个|这些|这样|可以|关于|一个|那些|还是|中国|解读|研究|分享|分析|问题|解答|系列|最新|学习)$/.test(k))continue
   const length=k.length
   let score=n*(length<=2?.32:length===3?.9:length===4?1.26:1.4)
   if(k.includes('的'))score*=.55
   top.push({k,n,score})
  }
  top.sort((a,b)=>b.score-a.score)
  const chosen=[]
  for(const t of top){
   if(chosen.some(other=>other.k.includes(t.k)||t.k.includes(other.k)))continue
   chosen.push(t)
   if(chosen.length===7)break
  }
  return chosen
 }
 function monthFilter(m){
  const from=m+'-01',to=ymd(new Date(+m.slice(0,4),+m.slice(5),0))
  const off=$('period').value==='custom'&&$('from').value===from&&$('to').value===to
  $('period').value=off?'':'custom'
  $('from').value=off?'':from;$('to').value=off?'':to
  changed()
 }
 function chart(){
  const active=mode==='channel'&&rows.length>0
  document.body.classList.toggle('hasChannel',active)
  $('chartButton').hidden=!active
  $('chartPanel').hidden=!active||!unroll
  $('chartButton').setAttribute('aria-expanded',unroll)
  $('chartButton').innerHTML=icon('chart')+'发文概览'+icon(unroll?'up':'down')
  if(!active||!unroll)return
  if(lastRows!==rows){
   const old=lastRows
   lastRows=rows
   const months=new Map(),years=new Set()
   for(const d of rows)if(d.day){
    const m=d.day.slice(0,7)
    months.set(m,(months.get(m)||0)+1);years.add(m.slice(0,4))
   }
   const peak=Math.max(1,...months.values()),ordered=[...years].sort().reverse()
   const head=Array.from({length:12},(_,i)=>`<small>${i+1}月</small>`).join('')
   let html=`<div class="monthGrid"><span></span>${head}`
   for(const y of ordered){
    html+=`<button class="yearLabel" data-chart-year="${y}">${y}</button>`
    for(let i=1;i<=12;i++){
     const key=y+'-'+String(i).padStart(2,'0'),n=months.get(key)||0,level=n?Math.ceil(5*Math.sqrt(n/peak)):0
     html+=`<button class="level${level}" data-month="${key}" ${n?'':'disabled'} aria-label="${key} · ${n} 篇" title="${key} · ${n} 篇">${n||'·'}</button>`
    }
   }
   calendar=html+'</div>'
   $('monthScroll').innerHTML=calendar
   if(!old||old.length!==rows.length||old[0]?.channel!==rows[0].channel||old[0]?.id!==rows[0].id)
    phrases=rows.length<=3000?topicList(rows):[]
   $('phraseBox').innerHTML=phrases.length?phrases.map(o=>`<button data-phrase="${esc(o.k)}">${esc(o.k)}<small>${o.n}</small></button>`).join(''):'<small>暂无重复度较高的词组</small>'
  }
  const period=$('period').value
  const from=period==='custom'?$('from').value.slice(0,7):'',to=period==='custom'?$('to').value.slice(0,7):''
  for(const b of $('monthScroll').querySelectorAll('[data-month]')){
   const key=b.dataset.month
   const on=(period==='year-'+key.slice(0,4))||(period==='custom'&&(from||to)&&(!from||from<=key)&&(!to||to>=key))
   b.classList.toggle('chosen',!!on&&!b.disabled)
  }
  for(const b of $('phraseBox').querySelectorAll('button'))b.classList.toggle('chosen',b.dataset.phrase===$('author').value)
  kpis()
  const later=rows.filter(d=>d.state==='later').length,done=rows.filter(d=>d.state==='read').length
  $('reviewLater').textContent='待读 '+fmt(later)
  $('doneCount').textContent='已读 '+fmt(done)
  $('reviewLater').setAttribute('aria-pressed',$('readFilter').value==='later')
  $('doneCount').setAttribute('aria-pressed',$('readFilter').value==='read')
 }
 function repaint(){
  chart();chips()
  const chosenIds=new Set(view.map(d=>d.id))
  for(const id of selected)if(!chosenIds.has(id))selected.delete(id)
  $('organizeBar').hidden=!selected.size
  $('table').querySelector('thead tr th:nth-child(4)').textContent=mode==='channel'?'阅读状态':'公众号'
  $('readHelp').hidden=!($('sort').value.startsWith('reads')&&view.length&&!view.some(d=>d.reads))
  $('reset').hidden=$('reset').hidden&&!$('readFilter').value&&!$('tagFilter').value
  $('pageJump').max=Math.max(1,Math.ceil(view.length/Number($('size').value)))
  $('pageJump').value=Math.max(1,Math.min(page,+$('pageJump').max))
  $('pageTotal').textContent='/ '+$('pageJump').max
 }
 function selectBar(){
  $('organizeBar').hidden=!selected.size
  $('pickedCount').textContent='已选 '+fmt(selected.size)+' 篇'
  $('pickAllBtn').hidden=selected.size===view.length
  $('pickAllBtn').textContent='全选 '+fmt(view.length)+' 篇'
 }
 function changed(){page=1;selected.clear();render()}
 function filterState(s){$('readFilter').value=$('readFilter').value===s?'':s;changed()}
 function announce(message,action){
  const el=$('undoBox');el.hidden=false
  $('undoMsg').textContent=message;$('rollback').hidden=!action
  clearTimeout(announce.timer);announce.timer=setTimeout(()=>{el.hidden=true;undo=null},9000)
 }
 async function organize(items,canUndo=true){
  try{
   const originals=items.map(x=>docById(x.id))
   if(originals.some(x=>!x))throw Error('列表已变动，请重新选择。')
   const data=await api('organize',{items})
   undo=canUndo?originals.map((d,i)=>({id:d.id,version:data.rows[i].memoVersion||0,state:getState(d),tags:tagList(d)})):null
   for(const d of data.rows){const local=docById(d.id);if(local)Object.assign(local,d)}
   if($('tagDlg')&&$('modal').open)dismiss()
   selected.clear();updateStats(data);render()
   announce(canUndo?`已整理 ${items.length} 篇文章`:'已撤销本次整理',canUndo)
  }catch(e){render();toast(errorMsg(e))}
 }
 const batchWith=props=>organize(scope().map(d=>({id:d.id,version:d.memoVersion||0,...props})))
 function addTag(){
  modal('批量添加标签',`<p>为选中的 ${selected.size} 篇文章添加标签，已有标签会保留。</p>
   <label class="linkInput">标签<input id="tagDlg" list="tagTips" placeholder="例：数据治理，待引用" autocomplete="off"></label><datalist id="tagTips">${tagTips()}</datalist>
   <p class="hint">多个标签用逗号分开。文库中可按标签跨公众号筛选。</p>`,'<button class="line" data-close>取消</button><button class="primary" id="saveTags">添加标签</button>')
  $('tagDlg').focus()
  $('saveTags').onclick=async()=>{
   const addTags=splitTags($('tagDlg').value)
   if(!addTags.length){toast('请填写标签');return}
   $('saveTags').disabled=true;await batchWith({addTags});if($('saveTags'))$('saveTags').disabled=false
  }
  $('tagDlg').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)$('saveTags').click()}
 }
 async function copyList(){
  const result=scope(),text=result.map((d,i)=>`${i+1}. ${d.title}（${d.account} ${d.day}）${d.url?'\n'+d.url:''}`).join('\n\n')
  try{await navigator.clipboard.writeText(text);toast('已复制 '+result.length+' 篇标题和链接')}
  catch{modal('复制文章清单','<textarea id="listCopy" readonly></textarea>','<button class="primary" data-close>完成</button>');$('listCopy').value=text;$('listCopy').select()}
 }
 function save(blob,name){
  const a=document.createElement('a');a.href=URL.createObjectURL(blob);const url=a.href
  a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000)
 }
 function notes(){
  const result=scope().filter(d=>d.note||tagList(d).length||getState(d)!=='unread')
  if(!result.length){toast('当前范围还没有笔记、标签或阅读标记。点击标题即可添加。');return}
  const md=s=>String(s||'').replace(/([\\<#>*_\x60[\]()~!|])/g,'\\$1')
  const out=result.map(d=>`## ${md(d.title)}\n\n${md(d.account)} · ${d.day} · ${states[getState(d)]}\n\n${d.url?'[微信原文](<'+d.url.replace(/[<>]/g,encodeURIComponent)+'>)\n\n':''}${tagList(d).map(t=>'#'+md(t)).join('  ')}\n\n${md(d.note)}`)
  save(new Blob(['# 拾文 · 个人阅读笔记\n\n'+out.join('\n\n---\n\n')],{type:'text/markdown;charset=utf-8'}),'拾文-个人笔记-'+ymd(new Date())+'.md')
  toast('已导出 '+result.length+' 条个人记录，请妥善保存')
 }
 async function backup(){
  const button=$('backup')
  try{
   button.disabled=true
   const blob=await api('backup')
   save(blob,'拾文-个人文库-'+ymd(new Date())+'.zip');toast('已生成含个人笔记与搜索记录的文库备份，请勿公开分享。')
  }catch(e){toast(errorMsg(e))}finally{button.disabled=false}
 }
 function confirmDelete(ids){
  const list=[...new Set(ids.map(Number).filter(Boolean))]
  if(!list.length)return
  const sample=list.slice(0,3).map(i=>docById(i)?.title||'无标题').map(t=>'· '+esc(t.slice(0,48))).join('<br>')
  modal('确认删除本地文章',`<p>即将从本机文库永久删除 <b>${list.length}</b> 篇文章，同时移除其个人笔记、标签和收藏记录（不会影响公众号原文或已导出的文件）。</p><p class="summary">${sample}${list.length>3?'<br>……等 '+list.length+' 篇':''}</p><p class="hint">此操作不可撤销。建议大批量删除前先在“帮助”中备份文库。</p>`,`<button class="line" data-close>取消</button><button class="primary dangerSolid" id="doDelete">确认删除 ${list.length} 篇</button>`)
  $('doDelete').onclick=async()=>{
   $('doDelete').disabled=true
   try{
    const data=await api('delete',{ids:list})
    const gone=new Set(list)
    rows=rows.filter(d=>!gone.has(d.id))
    for(const id of list)selected.delete(id)
    dismiss();updateStats(data);render()
    toast(`已删除 ${data.deleted} 篇本地文章`)
   }catch(e){toast(errorMsg(e));if($('doDelete'))$('doDelete').disabled=false}
  }
 }
 $('chartButton').onclick=()=>{unroll=!unroll;safeStore('trendVisible',unroll?'yes':'no');chart()}
 $('readFilter').onchange=$('tagFilter').onchange=changed
 $('doneCount').onclick=()=>filterState('read')
 $('reviewLater').onclick=()=>filterState('later')
 $('copyList').onclick=$('pickCopy').onclick=()=>{$('menu').hidden=true;copyList()}
 $('exportNotes').onclick=()=>{$('menu').hidden=true;notes()}
 $('pickExport').onclick=()=>download('xlsx')
 $('pickTags').onclick=addTag
 if($('pickDelete'))$('pickDelete').onclick=()=>confirmDelete([...selected])
 $('pickAllBtn').onclick=()=>{selected=new Set(view.map(d=>d.id));render()}
 $('releaseSelection').onclick=()=>{selected.clear();render()}
 $('rollback').onclick=()=>{if(undo){const a=undo;undo=null;organize(a,false)}}
 $('dismissUndo').onclick=()=>{$('undoBox').hidden=true;undo=null}
 $('pageJump').onchange=()=>flip(Math.min(+$('pageJump').max,Math.max(1,Math.floor(+$('pageJump').value||1)))-page)
 $('pageJump').onkeydown=e=>{if(e.key==='Enter')e.target.blur()}
 $('list').addEventListener('change',e=>{
  const d=docById(e.target.dataset.stateId)
  if(d)organize([{id:d.id,state:e.target.value,version:d.memoVersion||0}])
 })
 document.addEventListener('click',e=>{
  const b=e.target.closest('button')
  if(!b||b.disabled)return
  const a=b.dataset
  if(a.clearChip){
   const k=a.clearChip
   if(k==='period'){$('period').value='';$('from').value='';$('to').value=''}
   else $(k).value=''
   changed()
  }
  if(b.id==='clearAllChips'){$('reset').click()}
  if(a.kpiAction){
   if(a.kpiAction==='missing'){$('readFilter').value='missing';changed()}
   if(a.kpiAction==='known'){$('minimum').value=$('minimum').value==='0'?'':'0';changed()}
   if(a.kpiAction==='later')filterState('later')
  }
  if(a.month)monthFilter(a.month)
  if(a.chartYear){$('period').value='year-'+a.chartYear;changed()}
  if(a.filterTag){$('tagFilter').value=a.filterTag;changed()}
  if(a.phrase){$('author').value=$('author').value===a.phrase?'':a.phrase;changed()}
  if(a.batchState&&selected.size)batchWith({state:a.batchState})
  if(b.id==='backup')backup()
  if(b.id==='onlyNew')filterState('new')
 })
 document.addEventListener('keydown',e=>{
  if($('modal').open){
   if((e.ctrlKey||e.metaKey)&&e.key==='Enter'&&$('saveDoc')){e.preventDefault();$('saveDoc').click();return}
   if(e.altKey&&e.key==='ArrowLeft'&&$('detailPrev')&&!$('detailPrev').disabled){e.preventDefault();$('detailPrev').click();return}
   if(e.altKey&&e.key==='ArrowRight'&&$('detailNext')&&!$('detailNext').disabled){e.preventDefault();$('detailNext').click();return}
   return
  }
  if(e.isComposing||e.altKey||e.metaKey||e.ctrlKey||/INPUT|TEXTAREA|SELECT/.test(e.target.tagName))return
  if(e.key==='/'&&mode==='channel'&&rows.length){e.preventDefault();$('author').focus();$('author').select()}
  if(e.key==='Escape'&&selected.size){selected.clear();render()}
 })
 return {reset,tagOptions,accepts,contains,editor,fieldsFor,stateSelect,meta,repaint,selectBar,confirmDelete}
})()
