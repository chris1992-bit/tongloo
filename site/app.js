const $=s=>document.querySelector(s),art=$('.primary'),message=$('#prompt').textContent,statusLine=$('.hint div'),dialog=$('dialog'),scene=$('.scene')
let suppress=false
function manual(value){
 const box=$('textarea')
 box.value=value
 dialog.showModal()
 box.focus()
 box.select()
}
$('.close').onclick=()=>dialog.close()
function clear(){
 document.querySelectorAll('[role=status]').forEach(el=>el.textContent='')
}
async function copy(value,notice){
 clear()
 try{
  await navigator.clipboard.writeText(value)
  notice.textContent=value===message?'已复制。请粘贴给你常用的 AI，核对后发送。':'地址已复制，请粘贴到设置里。'
 }catch{manual(value)}
}
for(const b of document.querySelectorAll('[data-copy]')){
 b.onclick=e=>{if(e.detail&&suppress)return;copy($('#'+b.dataset.copy).textContent,b.classList.contains('primary')?statusLine:b.nextElementSibling)}
}
const ghost=document.createElement('canvas')
ghost.width=108;ghost.height=116
const ctx=ghost.getContext('2d')
if(ctx){ctx.font="bold 32px system-ui";ctx.fillStyle="#006ad8";ctx.beginPath();ctx.arc(54,58,50,0,7);ctx.fill();ctx.fillStyle="white";ctx.fillText("同路",22,69)}
art.ondragstart=e=>{
 clear();suppress=true
 e.dataTransfer.clearData()
 e.dataTransfer.setData('text/plain',message)
 e.dataTransfer.effectAllowed='copy'
 if(ctx)e.dataTransfer.setDragImage(ghost,54,58)
 statusLine.textContent='拖进输入框后松手。'
}
art.ondragend=e=>{
 setTimeout(()=>suppress=false,100)
 if(e.dataTransfer.dropEffect==='copy'){
  statusLine.textContent='请在对话里核对内容，再决定是否发送。'
 }else{clear()}
}
const share=$('.share')
share.hidden=!navigator.share || !!navigator.canShare && !navigator.canShare({text:message})
share.onclick=async()=>{
 clear()
 try{await navigator.share({text:message});statusLine.textContent='请回到对话里核对内容。'}
 catch(e){statusLine.textContent=e.name==='AbortError'?'已取消分享。':'无法分享，请复制后粘贴到对话里。'}
}

document.querySelectorAll('.more').forEach(a=>a.onclick=()=>$('#full').open=true)
const reduce=matchMedia('(prefers-reduced-motion:reduce)'),mobile=matchMedia('(max-width:740px),(max-aspect-ratio:9/10)')
const echo=scene.cloneNode(true);echo.classList.add('echo');$('.next').prepend(echo)
let pending=false
const clamp=x=>Math.max(0,Math.min(1,x))
function draw(){
 pending=false
 if(reduce.matches){scene.removeAttribute('style');echo.removeAttribute('style');$('.next').removeAttribute('style');return}
 const t=clamp(scrollY/($('.hero').offsetHeight||1)),m=mobile.matches
 scene.style.setProperty('--advance',((m?5:6)*t*t*(3-2*t))+'vw')
 scene.style.setProperty('--light',Math.sin(t*Math.PI*.61)*.94)
 echo.style.setProperty('--advance',3.6*t+'vw');echo.style.setProperty('--light',Math.sin(t*Math.PI*.66)*.95)
 $('.next').style.setProperty('--gap',(1-t)*2.5+'vw')
 scene.style.setProperty('--veil',m?1:1-.18*t)
}
function update(){if(!pending){pending=true;requestAnimationFrame(draw)}}
addEventListener('scroll',update,{passive:true});addEventListener('resize',update);reduce.addEventListener('change',update);draw()
function openSection(){
 const section=document.getElementById(location.hash.slice(1))
 if(section instanceof HTMLDetailsElement)section.open=true
}
addEventListener('hashchange',openSection)
openSection()
