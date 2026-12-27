'use strict'
const archive=(()=>{
 let current=null,channels=[],online=false,linking=false,watchTimer,loginTimer,actionBusy=false,loginImage='',queueInfo={phase:'idle',ids:[],done:[],failed:[],total:0,message:''}
 const read=(operation,data={})=>api('archive/'+operation,data)
 let sessionInfo={}
 const rememberSupported=()=>!sessionInfo.noSave
 const keepSelect=()=>`<label class="linkInput">本次连接空闲保留多久<select id="keepSession">
   <option value="3600">空闲 1 小时（默认）</option><option value="14400">空闲 4 小时</option><option value="28800">空闲 8 小时</option><option value="0">不自动断开，直到退出或被腾讯收回</option></select></label>
   ${rememberSupported()?`<label class="rememberBox"><input type="checkbox" id="rememberSession"><span><b>记住登录（下次启动免扫码）</b><small>${sessionInfo.encrypted?'使用当前 Windows 用户密钥（DPAPI）加密保存在本机 ~/.config/shiwen/weread_auth.json':'以 0600 权限保存在本机 ~/.config/shiwen/weread_auth.json'}。随时可在“管理连接”中点击“断开并忘记登录”彻底清除。</small></span></label>`:
   `<p class="hint">当前处于仅本次登录模式（SHIWEN_NO_SAVE=1），会话仅保留在本机内存，不写入磁盘。</p>`}
   <p class="hint">可连续查询不同公众号。关闭网页不会退出本地服务，腾讯仍可能随时收回授权或要求重新确认。</p>`
 function remaining(){
  const modeLabel=sessionInfo.remember?'记住登录':sessionInfo.noSave?'仅本次':''
  const idleText=sessionInfo.idleLimit===0?'至退出':(sessionInfo.idleLeft==null?'':('空闲 '+Math.max(1,Math.ceil(sessionInfo.idleLeft/60))+' 分'))
  return [modeLabel,idleText].filter(Boolean).join(' · ')
 }
 async function duration(val,remember){
  const payload={seconds:val}
  if(typeof remember==='boolean'&&rememberSupported())payload.remember=remember
  sessionInfo=await api('reader/retention',payload)
  online=sessionInfo.logged;quick()
 }
 const active=()=>mode==='channel'
 const byId=id=>channels.find(c=>c.id===id)
 const updates=()=>current?.phase==='running'||linking||queueInfo?.phase==='running'
 function paintQueue(){
  const bar=$('queueBar')
  if(!bar)return
  const show=active()&&queueInfo&&['running','paused','done'].includes(queueInfo.phase)&&queueInfo.total>0
  bar.hidden=!show
  if(!show)return
  const doneCount=(queueInfo.done?.length||0)+(queueInfo.failed?.length||0)
  const label=queueInfo.phase==='running'?'顺序查新中':queueInfo.phase==='paused'?'查新队列已暂停':'查新队列完成'
  bar.innerHTML=`<div class="syncinfo"><span class="phase ${queueInfo.phase==='paused'?'warn':'good'}">${icon(queueInfo.phase==='running'?'sync':'check',queueInfo.phase==='running'?'spin':'')}${label}</span>
   <span>${doneCount} / ${queueInfo.total}</span><span>${esc(queueInfo.message||'')}</span></div>
   <div class="syncactions">${queueInfo.phase==='running'?'<button class="link" id="queuePauseBtn">停止队列</button>':'<button class="link" id="queueDismissBtn">收起</button>'}</div>`
 }
 function resetView(){
  clearTimeout(watchTimer);current=null;linking=false
  $('years').hidden=true
  $('period').querySelectorAll('[data-annual]').forEach(o=>o.remove())
  $('syncbar').hidden=true;$('submit').disabled=false
  if($('queueBar'))$('queueBar').hidden=true
  $('refresh').querySelector('i').innerHTML=icon('sync')
 }
 function quick(){
  if(!active())return
  const tip=online?'管理连接、记住登录或彻底清除':'扫码后查询更多账号'
  const label=online?'已连接'+(remaining()?' · '+remaining():''):(sessionInfo.saved?'已保存凭据 · 未连接':'连接微信读书')
  $('quick').innerHTML=`<button id="connection" class="session ${online?'live':''}" title="${tip}"><b></b>${label}</button>`+
  (channels.length?'<span class="qtitle">最近查看</span>'+channels.slice(0,4).map(c=>`<button data-channel="${c.id}" title="${esc(c.name)} · ${c.total} 篇">${esc(c.name)}</button>`).join('')+`<button id="channelList">全部账号 (${channels.length})</button>`:'<span>扫码后可按账号查询，已有目录支持离线查看</span>')
 }
 async function home(){
  const seq=++pending
  term='';kind='channel';loading=true;rows=[];warning='';failed='';reset(false);render()
  try{
   const [state,session]=await Promise.all([read('list'),api('reader/status')])
   if(!active()||seq!==pending)return
   sessionInfo=session;online=state.logged;channels=state.items;queueInfo=state.queue||queueInfo;updateStats(state);paintQueue()
   const last=byId(localStorage.getItem('recentChannel'))||channels.find(c=>c.phase==='running')||channels[0]
   if(last){await select(last.id);return}
  }catch(e){failed=errorMsg(e)}
  if(seq===pending){loading=false;render()}
 }
 function remember(c){
  channels=[c,...channels.filter(b=>b.id!==c.id)]
  current=c
  localStorage.setItem('recentChannel',c.id)
 }
 async function select(id){
  if(!active())return
  const seq=++pending
  clearTimeout(watchTimer);loading=true;rows=[];failed='';warning='';current=byId(id);linking=false
  reset(false);render()
  try{
   const data=await read('articles',{id})
   if(seq!==pending||!active())return
   if(data.queue)queueInfo=data.queue
   remember(data.channel);apply(data,'channel',current.name)
   $('sort').value='day';render();paintQueue()
   await tick(seq)
  }catch(e){if(seq===pending){failed=errorMsg(e);loading=false;render()}}
 }
 function schedule(seq,delay=4500){
  clearTimeout(watchTimer)
  if(seq===pending&&current&&active())watchTimer=setTimeout(()=>tick(seq),delay)
 }
 async function tick(seq){
  if(seq!==pending||!current||!active())return
  const id=current.id
  try{
   const [info,links,session,list]=await Promise.all([read('status',{id}),read('links',{id}),api('reader/status'),read('list')])
   if(seq!==pending||!active())return
   sessionInfo=session;online=session.logged;linking=links.running
   if(list?.items)channels=list.items
   if(list?.queue)queueInfo=list.queue
   const changed=current.scan!==info.scan||current.phase!==info.phase||current.scanned!==info.scanned||current.total!==info.total||current.links!==info.links||current.updated!==info.updated||current.dups!==info.dups
   if(changed&&($('modal').open||!$('menu').hidden)){schedule(seq);return}
   if(changed){
    const data=await read('articles',{id})
    if(seq!==pending||!active())return
    remember(data.channel);rows=data.rows;updateStats(data);render();paintQueue()
   }else{remember(info);quick();paint();paintQueue()}
   if(updates())schedule(seq)
   else schedule(seq,30000)
  }catch(e){if(seq===pending&&active()){$('syncbar').textContent=errorMsg(e);schedule(seq,12000)}}
 }
 function yearBar(){
  const bar=$('years'),period=$('period')
  bar.hidden=!current||!rows.length
  if(bar.hidden)return
  const data=new Map()
  for(const d of rows){
   const y=d.day.slice(0,4)
   if(/^\d{4}$/.test(y))data.set(y,1+(data.get(y)||0))
  }
  const years=Array.from(data.keys()).sort().reverse()
  if([...period.querySelectorAll('[data-annual]')].map(o=>o.value).join()!==years.map(y=>'year-'+y).join()){
   const value=period.value
   period.querySelectorAll('[data-annual]').forEach(o=>o.remove())
   for(const y of years){
    const option=new Option(y+' 年','year-'+y)
    option.dataset.annual='yes';period.add(option)
   }
   period.value=value
  }
  const chip=(v,t,n)=>`<button data-year="${v}" aria-pressed="${period.value===v}">${t}<small>${n}</small></button>`
  const html=chip('','全部年份',rows.length)+years.map(y=>chip('year-'+y,y,data.get(y))).join('')+
    `<span title="微信读书目录不提供微信阅读量，可导入或手动补充">已有阅读量 ${rows.filter(d=>d.reads).length} / ${rows.length}</span>`
  if(bar.innerHTML!==html)bar.innerHTML=html
 }
 $('years').onclick=e=>{
  const b=e.target.closest('[data-year]')
  if(!b)return
  $('period').value=b.dataset.year
  page=1;selected.clear();render()
 }
 function paint(){
  const c=current
  yearBar()
  $('title').innerHTML=icon('library')+(c?esc(c.name):'账号目录')
  $('sub').textContent=c?`${fmt(view.length)} 篇${view.length!==rows.length?' / 共 '+fmt(rows.length)+' 篇':''}${c.first?'　·　'+c.first+' 至 '+c.last:''}`:''
  $('refresh').hidden=!c
  $('syncbar').hidden=!c
  $('foot').innerHTML=icon('info')+' 仅显示微信读书收录的该号文章。已删除、隐藏或未收录的推送可能缺失。目录不含微信阅读量，可另行补录。'
  if(!c)return
  const running=c.phase==='running',done=c.phase==='end',isDupPaused=c.phase==='paused'&&c.dups>0
  const state=done&&c.caught?'查新完成':({running:'正在同步',paused:'已暂停',end:'已到目录末页',empty:'未返回记录'})[c.phase]||'已保存'
  $('refresh').querySelector('span').textContent=running?'暂停同步':done?'查新文章':'继续同步'
  $('refresh').querySelector('i').innerHTML=icon(running?'x':'sync')
  const note=running?(c.empties?'正在复核最后一页':'已读取 '+c.pages+' 页'+(c.wait?' · 约 '+c.wait+' 秒后继续':'')):(done?(c.scan>1?'本轮新增 '+c.added+' 篇 · ':'')+'更新于 '+c.updated.slice(5,16):c.message)
  const remain=c.total-c.links
  const linkText=linking?'暂停补链':remain>0?'补齐原文链接':''
  const hint=[c.name,c.id,c.intro,'最后更新 '+c.updated,c.message,c.linksnote].join(' · ')
  const dupActions=isDupPaused?`<button class="link warnAction" id="skipDup" title="跳过当前重复页继续往后翻">跳过重复页</button><button class="link" id="markEnd" title="将其标记为暂告结束，之后仍可全量复查">标记暂告结束</button>`:''
  $('syncbar').innerHTML=`<div class="syncinfo"><span title="${esc(hint)}" class="phase ${running||done?'good':'warn'}">${icon(running?'sync':done?'check':'info',running?'spin':'')}${state}</span>
   <span>${esc(note)}</span>
   <span class="separate">${linking?icon('sync','spin'):''} 原文链接 ${c.links} / ${c.total}</span></div>
   <div class="syncactions">${dupActions}${c.added?'<button class="link" id="onlyNew">只看新增</button>':''}${linkText?`<button class="link" id="resolveAll">${linkText}</button>`:''}<button class="link" id="channelInfo">账号详情</button></div>
   ${!linking&&remain&&c.linksnote?`<div class="linkNote">${esc(c.linksnote)}</div>`:''}`
 }
 function empty(){
  let h=loading?'正在读取本机目录…':failed?'暂时无法加载目录':current?.phase==='running'?'正在同步该公众号的历史文章…':current?'当前目录没有记录':'从一个公众号开始'
  let desc=failed||(current?current.message:'输入公众号名称，选择对应的账号。拾文会按时间逐页保存文章目录。')
  $('empty').innerHTML=icon(loading||current?.phase==='running'?'sync':'library',loading||current?.phase==='running'?'spin':'')+`<h3>${esc(h)}</h3><p>${esc(desc)}</p>`+
   (loading||current?'':`<button class="primary" id="example">查询「政驱动」</button>`)
 }
 async function login(next){
  clearTimeout(loginTimer)
  try{sessionInfo=await api('reader/status')}catch{}
  modal('连接微信读书',`<div class="scan"><div id="scanImg">正在获取二维码…</div><h4 id="scanText">用手机微信扫码</h4><button class="link" id="scanAgain" hidden>重新获取二维码</button></div><p class="hint">请核对应用为「微信读书」。拾文使用非官方墨水屏客户端登录，手机可能显示 BOOX。仅读取公众号目录与原文链接，不读取书架，不关注公众号。</p>${keepSelect()}`,'<button class="line" data-close>取消</button>')
  if($('rememberSession')){
   $('rememberSession').checked=rememberSupported()
   if($('keepSession'))$('keepSession').value=rememberSupported()?'0':'3600'
   $('rememberSession').onchange=()=>{if($('keepSession'))$('keepSession').value=$('rememberSession').checked?'0':'3600'}
  }
  const target=$('scanImg')
  async function poll(fresh){
   if(target!==$('scanImg')||!$('modal').open)return
   try{
    const body=fresh&&$('rememberSession')?{remember:$('rememberSession').checked}:{}
    const s=await api(fresh?'reader/start':'reader/status',body)
    if(target!==$('scanImg')||!$('modal').open)return
    sessionInfo=s
    if(s.logged){
     online=true
     const val=Number($('keepSession')?.value??(s.remember?0:3600))
     const rem=$('rememberSession')?!!$('rememberSession').checked:s.remember
     if(val!==s.idleLimit||rem!==s.remember)await duration(val,rem)
     dismiss();quick();setTimeout(async()=>{try{await next()}catch(e){toast(errorMsg(e))}},100);return
    }
    $('scanText').textContent=s.message||'请重新扫码'
    if(s.state==='scanning'||s.state==='confirm'){
     if(!target.querySelector('img')){
      const res=await fetch('/reader/picture',{method:'POST',headers:{'X-Shiwen':'1'},body:'{}'})
      if(!res.ok)throw Error('二维码失效，请重试')
      loginImage=URL.createObjectURL(await res.blob())
      const img=new Image();img.src=loginImage;img.alt='微信读书扫码授权';target.replaceChildren(img)
     }
    }
    if(['expired','off'].includes(s.state)){target.textContent='请重新扫码';$('scanAgain').hidden=false;return}
    loginTimer=setTimeout(()=>poll(false),1500)
   }catch(e){if(target===$('scanImg')){target.textContent=errorMsg(e);$('scanAgain').hidden=false}}
  }
  $('scanAgain').onclick=()=>{$('scanAgain').hidden=true;target.textContent='正在获取二维码…';poll(true)}
  poll(true)
 }
 $('modal').addEventListener('close',()=>{clearTimeout(loginTimer);if(loginImage)URL.revokeObjectURL(loginImage);loginImage=''})
 async function needLogin(next){
  try{
   sessionInfo=await api('reader/status');online=sessionInfo.logged
   quick()
   if(!online){login(next);return}
   await next()
  }catch(e){
   const message=errorMsg(e)
   if(/登录已失效|重新扫码/.test(message)){
    online=false;sessionInfo={...sessionInfo,logged:false};quick();login(next)
   }else toast(message)
  }
 }
 function channelBadge(c){
  if(c.phase==='running')return '<span class="phase good">同步中</span>'
  if(c.phase==='end')return `<span class="phase good">${c.caught?'查新完成':'已到末页'}</span>`
  if(c.phase==='paused'&&c.dups>0)return '<span class="phase warn">重复页暂停</span>'
  if(c.phase==='paused')return '<span class="phase warn">已暂停</span>'
  return '<span class="phase warn">未返回</span>'
 }
 function channelDashboard(){
  const readyCount=channels.filter(c=>c.phase==='end').length
  const qRunning=queueInfo?.phase==='running'
  const footer=qRunning
   ?'<button class="line push" id="queueStopModal">停止查新队列</button><button data-close class="line">关闭</button>'
   :`<button class="line push" id="queueAllBtn" ${readyCount?'':'disabled'} title="按 75 秒限频顺序查新所有已到末页的账号">一键查新 (${readyCount})</button><button data-close class="line">关闭</button>`
  modal('全部账号 · 离线与同步总览',`<p class="hint">已保存 ${channels.length} 个公众号（其中 ${readyCount} 个可一键顺序查新）。暂停中的账号可打开后继续、跳过重复页或标记暂告结束。</p>
   <div class="dashTools"><input id="dashQuery" type="search" placeholder="搜索账号名称或编号…" aria-label="搜索已保存账号">
    <select id="dashSort" aria-label="账号排序"><option value="updated">最近更新</option><option value="total">篇数最多</option><option value="missing">缺链最多</option><option value="name">名称 A–Z</option></select></div>
   <div class="channelBoard" id="dashList"></div>`,footer,true)
  function paintBoard(){
   const q=normalize($('dashQuery')?.value||'')
   const sort=$('dashSort')?.value||'updated'
   const list=channels.filter(c=>!q||normalize(c.name+' '+c.id).includes(q)).slice()
   list.sort((a,b)=>{
    if(sort==='total')return b.total-a.total
    if(sort==='missing')return (b.total-b.links)-(a.total-a.links)
    if(sort==='name')return a.name.localeCompare(b.name,'zh-CN')
    return (b.updated||'').localeCompare(a.updated||'')
   })
   $('dashList').innerHTML=list.length?list.map(c=>{
    const missing=c.total-c.links,pct=c.total?Math.round(c.links*100/c.total):0
    const quickLabel=c.phase==='running'?'查看':c.phase==='end'?'查新':'继续'
    return `<div class="channelRow">
     <button type="button" class="chClick" data-id="${c.id}">
      <div class="chMain"><b>${esc(c.name)}</b> ${channelBadge(c)}<small>${esc(c.first?c.first+' 至 '+c.last:'暂无日期')} · ${esc(c.id)}</small></div>
      <div class="chMeta"><strong>${fmt(c.total)} 篇</strong><small class="${missing?'warnTxt':''}">链接 ${c.links}/${c.total}${missing?' (缺 '+missing+')':''}</small><div class="chBar"><i style="width:${pct}%"></i></div><small>更新 ${esc((c.updated||'').slice(5,16))}</small></div>
     </button>
     <button type="button" class="chQuick" data-ch-sync="${c.id}" title="${c.phase==='end'?'对该号启动查新':'打开或继续该号同步'}">${quickLabel}</button>
    </div>`
   }).join(''):'<p class="hint" style="padding:18px;text-align:center">没有匹配的已保存账号。</p>'
   $('dashList').querySelectorAll('[data-id]').forEach(b=>b.onclick=()=>{dismiss();select(b.dataset.id)})
   $('dashList').querySelectorAll('[data-ch-sync]').forEach(b=>b.onclick=()=>{
    const c=byId(b.dataset.chSync)
    dismiss()
    if(!c)return
    if(c.phase==='running'){select(c.id);return}
    const restart=c.phase==='end'
    setTimeout(()=>needLogin(()=>begin(c.id,restart,true,restart)),80)
   })
  }
  $('dashQuery').oninput=paintBoard
  $('dashSort').onchange=paintBoard
  paintBoard()
  if($('queueStopModal'))$('queueStopModal').onclick=async()=>{
   try{queueInfo=await read('queue',{action:'pause'});paintQueue();dismiss();toast('已请求停止查新队列')}catch(e){toast(errorMsg(e))}
  }
  if($('queueAllBtn'))$('queueAllBtn').onclick=()=>{
   dismiss()
   setTimeout(()=>needLogin(async()=>{
    try{
     queueInfo=await read('queue',{action:'start'})
     paintQueue();schedule(pending,900)
     toast(`已启动顺序查新队列（共 ${queueInfo.total} 个公众号）`)
    }catch(e){toast(errorMsg(e))}
   }),80)
  }
 }
 function choose(items,local){
  if(local){channelDashboard();return}
  modal('选择公众号',`<p class="hint">请核对账号名称与简介，选择后将逐页读取该号目录。</p><div class="choices">${items.map(c=>`<button data-id="${c.id}"><div><b>${esc(c.name)}</b> ${c.exact?' · 名称一致':''}<p>${esc(c.intro||'')} </p><small>${esc(c.id)}</small></div>${icon('right')}</button>`).join('')}</div>`,'<button data-close class="line">取消</button>')
  document.querySelector('.choices').insertAdjacentHTML('beforebegin','<label class="withlinks"><input type="checkbox" id="withLinks" checked>同步时逐篇获取微信原文链接，可随时暂停</label>')
  document.querySelectorAll('.choices button').forEach(b=>b.onclick=()=>{
   const id=b.dataset.id,withLinks=!!$('withLinks')?.checked
   dismiss();if(byId(id))select(id);else begin(id,false,withLinks)
  })
 }
 async function search(value){
  const q=value.trim().replace(/^[【「『[]|[】」』\]]$/g,'').trim()
  if(!q){$('term').focus();toast('输入公众号名称后再查询。');return}
  const match=channels.filter(c=>normalize(c.name)===normalize(q)||c.id===q)
  if(match.length===1){await select(match[0].id);return}
  if(match.length>1){choose(match,true);return}
  await needLogin(async()=>{
   if(!active())return
   const seq=++pending
   $('submit').disabled=true;$('goName').textContent='正在查找'
   try{
    const result=await read('lookup',{query:q})
    if(!active()||seq!==pending)return
    if(!result.items.length){modal('没有找到对应账号','<p>微信读书未返回该公众号。请核对名称，或试用含 __biz 的微信原文长链接。部分账号可能未被收录。</p>','<button data-close class="primary">知道了</button>');return}
    choose(result.items,false)
   }catch(e){toast(errorMsg(e))}
   finally{if(active()){$('goName').textContent='查找公众号';$('submit').disabled=false;schedule(pending)}}
  })
 }
 async function begin(id,restart=false,withLinks=false,quick=false){
  if(actionBusy)return
  actionBusy=true
  try{
   const res=await read('start',{id,restart,quick})
   if(withLinks&&(res.phase==='running'||res.total>res.links)){
    try{await read('links',{id,action:'start'})}catch(e){toast(errorMsg(e))}
   }
   if(!active())return
   remember(res);await select(id)
  }catch(e){toast(errorMsg(e))}
  finally{actionBusy=false}
 }
 async function refresh(){
  if(!current)return
  const id=current.id
  if(current.phase==='running'){
   try{await read('pause',{id});toast('已请求暂停目录同步');schedule(pending,550)}catch(e){toast(errorMsg(e))}
  }else{
   const restart=current.phase==='end'
   await needLogin(()=>begin(id,restart,true,restart))
  }
 }
 async function resolve(key,button){
  const d=docById(key)
  if(!d)return
  if($('modal').open)dismiss()
  await needLogin(async()=>{
   button.disabled=true
   try{
    const result=await read('resolve',{id:d.channel,doc:d.id})
    Object.assign(d,result.doc);render();details(d.id)
   }catch(e){toast(errorMsg(e))}finally{button.disabled=false}
  })
 }
 async function links(){
  const id=current.id,action=linking?'pause':'start'
  await needLogin(async()=>{
   const s=await read('links',{id,action});linking=s.running
   if(current?.id===id){paint();schedule(pending,700)}
  })
 }
 function info(){
  const c=current
  modal('账号与同步详情',`<h3>${esc(c.name)}</h3><p class="hint">${esc(c.id)}</p><p>${esc(c.intro)}</p><div class="summary">
    <p>本地目录共 ${c.total} 篇，本次已核对 ${c.scanned} 篇。已保存 ${c.links} 条微信原文链接。</p>
    <p>${c.first?c.first+' 至 '+c.last:''}　·　${c.pages} 页 · 游标 ${c.cursor||0}</p><p>${esc(c.message)} ${esc(c.linksnote)}</p>
    <p class="hint">目录更新于 ${esc(c.updated)}</p></div>
   <p>每隔约 75 秒读取一页。查新时一页内遇到至少 3 篇已收录文章就停止，会保留历史记录。全量复查从第一页重新核对全部可见目录，可发现早期补录。</p>
   <p class="hint">链接由文章详情逐篇核对。微信读书未列出的文章无法从该目录取得，已下架的原文也可能无法打开。</p>`,(c.phase==='end'?'<button class="line push" id="checkAll">全量复查</button>':'')+(c.phase==='paused'&&c.dups>0?'<button class="line push" id="markEndModal">标记暂告结束</button>':'')+'<button class="primary" data-close>知道了</button>')
  if($('checkAll'))$('checkAll').onclick=()=>{dismiss();setTimeout(()=>needLogin(()=>begin(c.id,true,true,false)),100)}
  if($('markEndModal'))$('markEndModal').onclick=async()=>{
   try{remember(await read('mark_end',{id:c.id}));dismiss();paint();toast('已标记暂告结束')}catch(e){toast(errorMsg(e))}
  }
 }
 document.addEventListener('click',async e=>{
  const b=e.target.closest('button')
  if(!b||!active())return
  if(b.dataset.channel)select(b.dataset.channel)
  if(b.id==='channelList')channelDashboard()
  if(b.id==='example'){$('term').value='政驱动';search('政驱动')}
  if(b.id==='resolveAll')links()
  if(b.id==='channelInfo')info()
  if(b.id==='skipDup'&&current){
   await needLogin(async()=>{
    try{remember(await read('skip',{id:current.id}));paint();schedule(pending,600);toast('已跳过重复页，继续同步')}catch(e){toast(errorMsg(e))}
   })
  }
  if(b.id==='markEnd'&&current){
   try{remember(await read('mark_end',{id:current.id}));paint();toast('已标记暂告结束')}catch(e){toast(errorMsg(e))}
  }
  if(b.id==='queuePauseBtn'){
   try{queueInfo=await read('queue',{action:'pause'});paintQueue();toast('已请求停止查新队列')}catch(e){toast(errorMsg(e))}
  }
  if(b.id==='queueDismissBtn'){
   queueInfo={phase:'idle',ids:[],done:[],failed:[],total:0,message:''};paintQueue()
  }
  if(b.id==='connection'){
   if(!online){login(()=>{quick();schedule(pending,500)});return}
   const remHint=sessionInfo.saved&&!sessionInfo.remember?'<p class="notice">本机仍留有已保存的加密登录凭据。若要彻底清除，请点击“断开并忘记登录”。</p>':''
   modal('管理微信读书连接',`<p>当前已连接（${remaining()||'在线'}）。断开后同步会停止，已保存的目录仍可离线查看。</p>${remHint}${keepSelect()}`,
    `<button class="line push" id="disconnect">仅断开连接</button>${(sessionInfo.remember||sessionInfo.saved)&&rememberSupported()?'<button class="line warnAction" id="forgetLogin">断开并忘记登录</button>':''}<button class="line" data-close>取消</button><button class="primary" id="keepApply">应用设置</button>`)
   $('keepSession').value=String(sessionInfo.idleLimit??3600)
   if($('rememberSession'))$('rememberSession').checked=!!sessionInfo.remember
   $('keepApply').onclick=async()=>{
    try{
     await duration(+$('keepSession').value,$('rememberSession')?$('rememberSession').checked:undefined)
     dismiss();setTimeout(()=>toast('已更新连接与记住登录设置'),80)
    }catch(e){toast(errorMsg(e))}
   }
   $('disconnect').onclick=async()=>{
    try{sessionInfo=await api('reader/close');online=false;dismiss();quick();schedule(pending,400);toast('已断开本次连接')}catch(e){toast(errorMsg(e))}
   }
   if($('forgetLogin'))$('forgetLogin').onclick=async()=>{
    try{sessionInfo=await api('reader/forget');online=false;dismiss();quick();schedule(pending,400);toast('已断开并清除本机保存的登录凭据')}catch(e){toast(errorMsg(e))}
   }
  }
 })
 setInterval(async()=>{
  if(!active()||current||!online||$('modal').open)return
  try{sessionInfo=await api('reader/status');online=sessionInfo.logged;quick()}catch{}
 },30000)
 return {quick,home,paint,empty,search,refresh,resolve,resetView}
})()
