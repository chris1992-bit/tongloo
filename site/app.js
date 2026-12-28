const $ = id => document.getElementById(id)
const scenes = [
  [$('a').textContent, '对方授权的经验', $('b').textContent, $('c').textContent],
  ['明天我从甲地开车去乙地。', '对方授权的需求', '有一本书要从甲地带到乙地，两头都能自取。', '方向一致。想先确认时间、交接点和是否绕路吗？'],
  ['想找人一起练习拍星空。', '对方授权的兴趣', '我爱观星，想学怎么拍下星轨。', '都想练星空摄影，愿意问问对方要不要一起学习吗？']
]
const tabs = document.querySelectorAll('.switch button')
tabs.forEach((button,i)=>button.onclick=()=>{
  tabs.forEach(tab=>tab.setAttribute('aria-pressed', String(tab===button)))
  const [a,label,b,c]=scenes[i]
  $('index').textContent='0'+(i+1)+' / 03'
  $('a').textContent=a
  document.querySelector('.second strong').textContent=label
  $('b').textContent=b
  $('c').textContent=c
  document.querySelector('.paths').setCurrentTime(0)
})
document.querySelectorAll('[data-copy]').forEach(button=> {
  const original=button.innerHTML
  let timer
  button.onclick=async()=>{
    clearTimeout(timer)
    const source=$(button.dataset.copy)
    const status=button.closest('.lead,details,li').querySelector('.status')
    try{
      await navigator.clipboard.writeText(source.textContent)
      button.textContent='已复制 ✓'
      status.textContent=source.id==='prompt'?'粘贴到支持配置连接器的 AI 客户端，按提示授权。':'请粘贴到远程 MCP 地址栏。'
    }catch{
      if(source.id==='prompt') $('full').open=true
      source.focus()
      const range=document.createRange()
      range.selectNodeContents(source)
      const selection=getSelection()
      selection.removeAllRanges()
      selection.addRange(range)
      button.textContent='请手动复制'
      status.textContent='内容已选中，请按 ⌘C 或 Ctrl+C，手机长按复制。'
      if(source.id==='prompt') $('full').querySelector('.status').textContent=status.textContent
    }
    timer=setTimeout(()=>button.innerHTML=original,4500)
  }
})
