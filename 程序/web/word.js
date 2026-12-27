'use strict'
;(()=>{
 const busy=j=>['running','waiting','pausing'].includes(j.phase)
 const ask=(action,data={})=>api('word/'+action,data)
 const title=j=>j.phase==='waiting'?'等待确认原文':j.phase==='paused'?'下载已暂停':j.phase==='done'?'任务已结束':j.phase==='pausing'?'正在暂停':j.kind==='offline'?'转换本地网页':'下载微信原文'
 let state={phase:'none'},pollTimer,writing=false,lastRequest=0
 const totals=j=>`已处理 ${j.total-j.todo} / ${j.total} 篇 · 已生成 ${j.ok+j.partial} 份`
 function update(j){
  state=j
  clearTimeout(pollTimer)
  const bar=$('wordTask')
  bar.hidden=!busy(j)&&j.phase!=='paused'
  if(!bar.hidden)bar.innerHTML=`<b>${title(j)}</b><span>${totals(j)}</span><strong>查看进度 ›</strong>`
  if($('wordProgress')&&$('wordProgress').dataset.job===j.id)paint(j)
  if(busy(j))pollTimer=setTimeout(refresh,1600)
 }
 async function refresh(){
  const seq=++lastRequest
  try{
   const j=await ask('status')
   if(seq!==lastRequest||writing)return
   if(busy(state)&&!busy(j)&&!$('wordProgress'))toast(title(j)+'，点击“批量下载”查看文件')
   update(j)
  }catch(e){if(busy(state))pollTimer=setTimeout(refresh,4000)}
 }
 function openProgress(){
  modal('Word 下载任务','<div id="wordProgress"></div>','')
  $('wordProgress').dataset.job=state.id
  paint(state)
 }
 function paint(j){
  const pct=Math.round((j.total-j.todo)*100/j.total)
  $('wordProgress').innerHTML=`<div class="wordHead"><b>${title(j)}</b><span>${pct}%</span></div>
   <progress value="${j.total-j.todo}" max="${j.total}"></progress>
   <div class="wordStats"><span>完整 <b>${j.ok}</b></span><span>有缺图 <b>${j.partial}</b></span><span>失败 <b>${j.failed}</b></span><span>待处理 <b>${j.todo}</b></span></div>
   <p>${esc(j.message)}</p>${j.name?'<p class="hint">'+esc(j.name)+'</p>':''}
   <p class="hint">共 ${j.total} 篇 · 已嵌入 ${j.images} 张图片${j.missing?' · 缺 '+j.missing+' 张':''}</p>
   ${j.issues.length?'<h4>需核对的文章 · 完整记录见下载清单</h4><ul class="wordIssues">'+j.issues.map(x=>'<li>'+esc(x.title)+'<small>'+esc(x.note)+'</small></li>').join('')+'</ul>':''}
   <h4>本机保存位置</h4><p class="hint wordPath">${esc(j.path)}</p>
   ${busy(j)?'<p class="hint">'+(j.kind==='web'?'可关闭此弹窗。请保持阅读窗口与本地服务运行。':'转换期间请不要刷新或关闭网页。')+'</p>':''}`
  const buttons=(busy(j)?'<button class="line push" id="wordPause" '+(j.phase==='pausing'?'disabled':'')+'>'+(j.kind==='web'?'暂停下载':'停止转换')+'</button>':
      '<button class="line push" id="wordNew">新建任务</button>')+
   '<button class="line" id="wordOpen">打开文件夹</button>'+
   (!busy(j)&&j.kind==='web'&&j.phase==='paused'&&j.todo?'<button class="primary" id="wordResume">继续下载</button>':'')+
   (!busy(j)&&j.kind==='web'&&j.failed?'<button class="line" id="wordRetry">重试失败项</button>':'')+
   (!busy(j)&&j.kind==='web'&&j.partial?'<button class="line" id="wordRetryPartial">重下缺图项</button>':'')+
   (!busy(j)&&j.ok+j.partial?'<a class="primary wordZip" href="/word/bundle/'+encodeURIComponent(j.id)+'" download>下载 ZIP</a>':'')
  if($('bottom').dataset.word!==buttons||!$('wordOpen')){
   $('bottom').dataset.word=buttons
   $('bottom').innerHTML=buttons
   $('wordOpen').onclick=async()=>{try{await ask('open',{id:j.id})}catch(e){toast(errorMsg(e))}}
   if($('wordPause'))$('wordPause').onclick=()=>submit('pause',{id:j.id})
   if($('wordNew'))$('wordNew').onclick=()=>compose(true)
   if($('wordResume'))$('wordResume').onclick=()=>submit('resume',{id:j.id})
   if($('wordRetry'))$('wordRetry').onclick=()=>submit('resume',{id:j.id,retry:true})
   if($('wordRetryPartial'))$('wordRetryPartial').onclick=()=>submit('resume',{id:j.id,retry_partial:true})
  }
 }
 async function submit(action,payload){
  if(writing)return
  writing=true;lastRequest++
  try{
   const j=await ask(action,payload)
   update(j)
   openProgress()
   return j
  }catch(e){toast(errorMsg(e));setTimeout(refresh,250)}
  finally{writing=false}
 }
 async function offline(files,replace){
  if(!files.length)return
  if(files.some(f=>f.size>40*1024*1024||!(/\.m?html?$|\.mht$/i.test(f.name)))){toast('请选择不超过 40 MB 的 HTML 或 MHTML 文件');return}
  const j=await submit('begin',{kind:'offline',names:files.map(f=>f.name),replace})
  if(!j)return
  try{
   for(let index=0;index<files.length;index++){
    if(state.id!==j.id||!busy(state))break
    const r=await fetch('/word/file',{method:'POST',headers:{'X-Shiwen':'1','X-Job':j.id,'X-Index':String(index)},body:files[index]})
    const data=await r.json()
    if(!r.ok)throw Error(data.error)
    if(state.id===j.id){lastRequest++;update(data)}
   }
  }catch(e){
   if(state.id===j.id&&busy(state)){await submit('pause',{id:j.id});toast(errorMsg(e))}
  }
 }
 async function compose(fresh=false){
  if(writing)return
  try{update(await ask('status'))}catch(e){toast(errorMsg(e));return}
  if(busy(state)||(!fresh&&state.phase==='paused')){openProgress();return}
  const docs=view.filter(d=>!selected.size||selected.has(d.id))
  const count=docs.length
  const valid=docs.filter(d=>d.url&&(/\/s\//.test(d.url)||(/__biz=/.test(d.url)&&/[?&]mid=/.test(d.url)))).length
  const owners=new Set(docs.map(d=>d.account).filter(Boolean))
  const replace=state.id
  const scope=selected.size?'勾选的文章':'全部筛选结果（含其他页）'
  const label=owners.size===1?[...owners][0]:owners.size?owners.size+' 个公众号':'当前文库'
  modal('批量下载 Word',`
    ${state.id?'<button class="wordLast" id="wordLast">上次任务 · '+totals(state)+'<b>查看文件 ›</b></button>':''}
    ${state.phase==='paused'?'<p class="notice">新任务会替换上次的续传进度，已经生成的文件会保留。</p>':''}
    <div class="wordSummary"><span>${esc(label)} · ${scope}</span><div><b>${fmt(count)}</b> 篇文章 <small>${valid} 篇有原文链接</small></div>
      <small>${count?esc((docs[0].day||'日期未知')+'_'+(docs[0].title||'标题').slice(0,42)+'.docx'):'先在文库选择文章，或直接转换下方的本地网页'}</small></div>
    ${count>valid?'<p class="notice">有 '+(count-valid)+' 篇缺少稳定原文链接，将在清单中标记。'+(mode==='channel'?'<button type="button" class="link" id="filterMissingFromWord">先筛选缺链文章 →</button>':'')+'</p>':''}
    <h4>每篇一份文档，按公众号归档</h4><p>采用 A4 公文排版。正文固定 28 磅，插图保留原文顺序，单倍行距。完成后可打开文件夹或下载 ZIP。</p>
    <p class="hint">阅读窗口逐篇打开微信原文，间隔至少 6 秒。遇验证会暂停，请自行确认。仅保存你有权下载的公开内容，图片可能受限。</p>
    <div class="wordLocal"><button class="line" id="wordLocal">选择本地网页</button><small>支持多选 HTML、MHTML，单个不超过 40 MB。离线转换只嵌入文件中已有的图片。</small></div>
    <input type="file" multiple hidden id="wordFiles" accept=".html,.htm,.mhtml,.mht">
   `,'<button class="line" data-close>取消</button><button class="primary" id="wordStart" '+(!valid?'disabled':'')+'>'+(count?'开始下载 · '+valid+' 篇':'请先选择文章')+'</button>')
  if($('wordLast'))$('wordLast').onclick=openProgress
  if($('filterMissingFromWord'))$('filterMissingFromWord').onclick=()=>{dismiss();$('readFilter').value='missing';page=1;selected.clear();render()}
  $('wordLocal').onclick=()=>$('wordFiles').click()
  $('wordFiles').onchange=e=>offline([...e.target.files],replace)
  $('wordStart').onclick=()=>submit('begin',{kind:'web',ids:docs.map(d=>d.id),replace})
 }
 $('wordBatch').onclick=$('pickWord').onclick=()=>compose()
 $('wordTask').onclick=()=>compose()
 refresh()
})()
