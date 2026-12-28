const $ = id => document.getElementById(id)
const stories = [
  ['我把外卖订单都整理到一张表了。','每晚还得挨个平台抄订单。','小满的汇总表，阿远正好用得上。','阿远可以问问，这张表怎么做？'],
  ['周六开车去安吉，有空座。','周六一早去安吉，想搭个车。','同一天去安吉，车上还有空座。','可以一起商量在哪儿上车了。'],
  ['我想找份画童书的工作。','新绘本缺个会画动物的画师。','小满想画童书，阿远正在找画师。','可以聊聊绘本和作品集了。']
]
let scene = 0
const tabs = [...$('scenes').children]
const votes = [$('yesA'), $('yesB')]
const names = ['小满','阿远']
const reduced = matchMedia('(prefers-reduced-motion: reduce)')
const still = () => reduced.matches || navigator.hardwareConcurrency <= 2 || navigator.connection?.saveData

// Sweep two tapered bundles from the lips into inclined loops.
function draw(step, agreed) {
  let paths = ''
  for (let side=0; side<2; side++) {
    const closed = agreed[side]
    const x = step===3 ? 266 : step ? 222 : 242
    const start = step ? 39 : 0
    const count = still() ? 14 : 28
    let lines = ''
    for (let i=0;i<count;i++) {
      const t = i/(count-1)
      const a = (t-.5)*2
      const amp = (scene*8+38)*Math.sin(t*5+scene)
      const h = 61 + 12*a
      const w = 64 + 10*a
      const d = 31 + 12*a
      const y = 90 + a*4
      const end = closed ? x-w : x-w+3
      lines += `<path d="M${start} 90 C${start+48} ${90-amp} 95 ${90+amp*2} ${x-w} ${y}
        C${x-w+d} ${y-h} ${x+w+d} ${y-h} ${x+w} ${y}
        C${x+w-d} ${y+h} ${x-w-d+8} ${y+h} ${end} ${closed?y:y+12}"/>`
    }
    paths += `<g transform="${side?'translate(600 180) rotate(180)':''}" opacity="${closed?1:.78}" stroke-width="${closed?1.25:.72}"><g>${lines}</g><circle cx="${start}" cy="90" r="4" fill="currentColor"/></g>`
  }
  $('sound').innerHTML = paths
  if (!still() && $('sound').animate) {
    $('sound').querySelectorAll('g g').forEach((g,i)=>{
      g.style.transformOrigin = '300px 90px'
      g.animate([{transform:'scaleY(.92)'},{transform:'scaleY(1.08)'},{transform:'scaleY(1)'}],{duration:step ? 650+i*130 : 2400+i*120,iterations:step ? 1 : 2,direction:step ? "normal" : "alternate",easing:'ease-out'})
    })
  }
}

function render(active) {
  const agreed = votes.map(b => b.getAttribute('aria-pressed')==='true')
  const step = active ? 1 + agreed.filter(Boolean).length : 0
  const [a,b,match,next] = stories[scene]
  $('stage').dataset.step = step
  document.querySelector('.intro').hidden = active
  document.querySelector('.story').hidden = !active
  $('her').textContent = a
  $('him').textContent = b
  $('match').textContent = step===3 ? '已相识 · '+next : active ? match : ''
  $('play').hidden = step===1 || step===2
  if (step===3) $('play').textContent='重新体验'
  $('choices').hidden = !$('play').hidden
  votes.forEach((button,i)=>button.textContent=names[i]+(agreed[i]?'已同意 ✓':'愿意'))
  $('note').textContent = [
    '本地示例 · 不上传数据，不匹配真人',
    '模拟两人分别确认 · 尚未建立联系',
    '还在等'+names[agreed.indexOf(false)]+'同意 · 尚未建立联系',
    '仅为本地示例，未联系真人'
  ][step]
  draw(step,agreed)
}

function start() {
  votes.forEach(button=>button.setAttribute('aria-pressed','false'))
  render(true)
}
tabs.forEach((button,i)=>button.onclick=()=>{
  scene=i
  tabs.forEach(tab=>tab.setAttribute('aria-pressed',String(tab===button)))
  start()
})
$('play').onclick=()=>{ start(); votes[0].focus({preventScroll:true}) }
votes.forEach(button=>button.onclick=()=>{
  button.setAttribute('aria-pressed',String(button.getAttribute('aria-pressed')!=='true'))
  render(true)
  if (!$('play').hidden) $('play').focus({preventScroll:true})
})
render(false)

let timer
document.querySelectorAll('[data-copy]').forEach(button=>button.onclick=async()=>{
  const source=$(button.dataset.copy)
  const isPrompt=source.id==='prompt'
  const toast=$('feedback')
  clearTimeout(timer)
  try {
    await navigator.clipboard.writeText(source.textContent)
    toast.textContent=isPrompt?'已复制，粘贴到支持远程 MCP 的 AI 对话里发送，再按提示授权。':'已复制，粘贴到远程 MCP 地址栏。'
  } catch {
    source.closest('details').open=true
    source.focus()
    source.scrollIntoView({block:'center'})
    const range=document.createRange()
    range.selectNodeContents(source)
    const selection=window.getSelection()
    selection.removeAllRanges()
    selection.addRange(range)
    toast.textContent='请长按选中文字或按 ⌘ / Ctrl + C 手动复制。'
  }
  timer=setTimeout(()=>toast.textContent='',5500)
})

document.querySelector('.art').onclick=()=>{
  if ($('stage').dataset.step==='0') $('play').click()
}
