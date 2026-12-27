const $=s=>document.getElementById(s)
let img='',timer
async function call(path){
 const r=await fetch('/reader/'+path,{method:'POST',headers:{'X-Shiwen':'1'},body:'{}'})
 if(!r.ok)throw Error('请求失败')
 return path==='picture'?r.blob():r.json()
}
async function watch(start=false){
 clearTimeout(timer)
 try{
  const s=await call(start?'start':'status')
  $('msg').textContent=s.message
  $('again').hidden=!['expired','off'].includes(s.state)
  $('countdown').textContent=s.seconds>0&&!s.logged?'有效时间约 '+s.seconds+' 秒':''
  if(s.logged){
   if(img)URL.revokeObjectURL(img)
   $('qr').innerHTML='<div style="color:#077763;font-size:60px">✓</div>'
   $('countdown').textContent='已连接。可返回拾文查询公众号历史。'
   $('back').textContent='查看公众号目录';$('back').className='primary'
   return
  }
  if(['scanning','confirm'].includes(s.state)){
   if(!img){
    img=URL.createObjectURL(await call('picture'))
    const el=new Image();el.src=img;el.alt='微信读书登录二维码';$('qr').replaceChildren(el)
   }
  }else{
   if(img)URL.revokeObjectURL(img)
   img='';$('qr').textContent=$('again').hidden?'正在连接…':'请重新扫码'
  }
  if($('again').hidden)timer=setTimeout(()=>watch(),1300)
 }catch{
  $('msg').textContent='本机服务未响应，请重试。';$('again').hidden=false
 }
}
$('again').onclick=()=>watch(true)
watch(true)
