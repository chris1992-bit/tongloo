const scene = document.querySelector('.scene')
const light = scene.querySelector('.light')
const motion = matchMedia('(prefers-reduced-motion: no-preference)')
function illuminate() {
  if (motion.matches && navigator.hardwareConcurrency > 2 && !navigator.connection?.saveData) {
    scene.classList.add('lit')
  }
}
light.addEventListener('animationend', () => scene.classList.remove('lit'))
scene.addEventListener('pointerdown', illuminate)
document.querySelector('.primary').addEventListener('pointerenter', illuminate)
window.addEventListener('scroll', illuminate, { once: true, passive: true })

function clearFeedback() {
  document.getElementById('step').textContent = '复制后，粘贴到和助手的对话里发送'
  document.querySelectorAll('.guide [role=status]').forEach(node => { node.textContent = '' })
}

for (const button of document.querySelectorAll('[data-copy]')) {
  button.addEventListener('click', async () => {
    const source = document.getElementById(button.dataset.copy)
    const status = button.nextElementSibling
    clearFeedback()
    try {
      await navigator.clipboard.writeText(source.textContent)
      status.textContent = source.id === 'address'
        ? '地址已复制，请粘贴到助手的设置里。'
        : '已复制，请粘贴到和助手的对话里发送。'
    } catch {
      source.closest('details').open = true
      source.focus({ preventScroll: true })
      source.scrollIntoView({ block: 'start' })
      const range = document.createRange()
      range.selectNodeContents(source)
      const selection = window.getSelection()
      selection.removeAllRanges()
      selection.addRange(range)
      source.previousElementSibling.textContent =
        '没能自动复制。请长按选中的文字，或用键盘复制。'
    }
  })
}
