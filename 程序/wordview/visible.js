// Extract only the displayed article. Never click, submit forms, reveal content or read session state.
(() => {
 const body=document.querySelector('#js_content')
 const title=document.querySelector('#activity-name, #js_video_page_title')
 const visible=el=>{
   const s=getComputedStyle(el)
   return !el.hidden && s.display!=='none' && s.visibility!=='hidden' && s.opacity!=='0'
 }
 if(!title||!body||!visible(body)||!body.getClientRects().length ||
    [...document.querySelectorAll('#js_pay_area, #js_pay_content, .pay_reading_area, #js_verify, .weui-dialog, #verify_container')].some(e=>visible(e)&&e.getClientRects().length))return null
 const result=[]
 let buf=''
 const flush=()=>{const t=buf.replace(/\s+/g,' ').trim();if(t)result.push(['text',t]);buf=''}
 function visit(node){
  if(node.nodeType===3){buf+=node.textContent;return}
  if(node.nodeType!==1||!visible(node))return
  const tag=node.tagName
  if(['SCRIPT','STYLE','TEMPLATE','NOSCRIPT','BUTTON','FORM','INPUT'].includes(tag))return
  if(tag==='IMG'){
   flush()
   result.push(['image',node.getAttribute('data-src')||node.currentSrc||node.src||''])
   return
  }
  if(['VIDEO','IFRAME','AUDIO','MPVIDEO','MPVOICE','MPAUDIO'].includes(tag)){
   flush();result.push(['media','']);return
  }
  const block=/^(BR|P|DIV|SECTION|ARTICLE|BLOCKQUOTE|H[1-6]|LI|TR|PRE|FIGURE|FIGCAPTION|HR)$/.test(tag)
  if(block)flush()
  if(tag==='TD'||tag==='TH')buf+='  '
  for(const child of node.childNodes)visit(child)
  if(block)flush()
 }
 visit(body);flush()
 const account=document.querySelector('#js_name')?.innerText.trim()||''
 const date=document.querySelector('#publish_time')?.innerText.trim()||''
 if(!result.length||!title.innerText.trim())return null
 return {title:title.innerText.trim(),account,date,blocks:result}
})()
