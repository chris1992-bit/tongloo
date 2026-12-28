const $ = id => document.getElementById(id)
const reduced = matchMedia('(prefers-reduced-motion: reduce)')
const still = () => reduced.matches || navigator.hardwareConcurrency <= 2 || navigator.connection?.saveData

// Draw two bundles of threads. Motion affects only the drawing.
const sound = $('sound')
const count = still() ? 14 : 28
let lines = ''
for (let i = 0; i < count; i++) {
  const t = i / (count - 1)
  const a = 2*t - 1
  const amp = 38 * Math.sin(5*t)
  const h = 61 + 12*a
  const w = 64 + 10*a
  const d = 31 + 12*a
  const y = 90 + 4*a
  const x = 242
  lines += `<path d="M0 90 C48 ${90-amp} 95 ${90+amp*2} ${x-w} ${y}
    C${x-w+d} ${y-h} ${x+w+d} ${y-h} ${x+w} ${y}
    C${x+w-d} ${y+h} ${x-w-d+8} ${y+h} ${x-w+3} ${y+12}"/>`
}
sound.innerHTML = ['', 'translate(600 180) rotate(180)'].map(transform =>
  `<g transform="${transform}" opacity=".86" stroke-width=".76"><g>${lines}</g><circle cy="90" r="4" fill="currentColor"/></g>`
).join('')

const fibers = sound.querySelectorAll('g g')
function ripple(event) {
  if (still() || !sound.animate) return
  fibers.forEach((g,i)=>{
    g.getAnimations().forEach(animation=>animation.cancel())
    g.style.transformOrigin = '300px 90px'
    g.animate([{transform:'scaleY(1)'},{transform:event?'scaleY(1.24)':'scaleY(1.09)'},{transform:'scaleY(1)'}],
      {duration:(event ? 840 : 2300) + i*160, easing:'ease-in-out'})
  })
}
ripple()
const art = document.querySelector('.art')
art.addEventListener('pointerenter',ripple)
art.addEventListener('pointerdown',ripple)

let timer
document.querySelectorAll('[data-copy]').forEach(button=>button.onclick=async()=>{
  const source = $(button.dataset.copy)
  const toast = $('feedback')
  clearTimeout(timer)
  try {
    await navigator.clipboard.writeText(source.textContent)
    toast.textContent = source.id==='prompt'
      ? '已复制。粘贴到助手的对话框里发送。'
      : '地址已复制。请粘贴到助手设置里的地址栏。'
  } catch {
    source.closest('details').open = true
    source.focus()
    source.scrollIntoView({block:'center'})
    const range = document.createRange()
    range.selectNodeContents(source)
    const selection = window.getSelection()
    selection.removeAllRanges()
    selection.addRange(range)
    toast.textContent = '没能自动复制。请长按选中的文字，或用键盘复制。'
  }
  timer = setTimeout(()=>toast.textContent='',5500)
})
