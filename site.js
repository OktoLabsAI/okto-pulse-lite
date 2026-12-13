const one = s => document.querySelector(s)
const all = s => [...document.querySelectorAll(s)]
const pt = document.documentElement.lang === 'pt-BR'
const modal = one('dialog')
const zoom = one('dialog img')
const notice = one('.toast')
const commands = [
  one('pre code').textContent,
  ['py -3.12 -m venv pulse-lite-env',
   'if ($LASTEXITCODE) { throw "venv" }',
   '& .\\pulse-lite-env\\Scripts\\python.exe -m pip install okto-pulse-lite',
   'if ($LASTEXITCODE) { throw "pip" }',
   '& .\\pulse-lite-env\\Scripts\\pulse-lite.exe serve'].join('\n'),
  ['py -3.12 -m venv pulse-lite-env',
   'call pulse-lite-env\\Scripts\\activate.bat',
   'python -m pip install okto-pulse-lite',
   'pulse-lite serve'].join('\n')
]
function tabs(selector, change) {
  const buttons = all(selector + ' button')
  function activate(index) {
    buttons.forEach((b, i) => {
      b.setAttribute('aria-selected', String(index === i))
      b.tabIndex = index === i ? 0 : -1
    })
    const tab = buttons[index]
    document.getElementById(tab.getAttribute('aria-controls')).setAttribute('aria-labelledby',tab.id)
    change(index)
  }
  buttons.forEach((btn, index) => {
    btn.addEventListener('click', () => activate(index))
    btn.addEventListener('keydown', e => {
      const count = buttons.length
      const n = {ArrowLeft:(index+count-1)%count, ArrowRight:(index+1)%count,
        Home:0,End:count-1}[e.key]
      if (n === undefined) return
      e.preventDefault()
      activate(n)
      buttons[n].focus()
    })
  })
  return activate
}
tabs('.switch', n => {
  for (const sel of ['.photo img','.caption p']) {
    all(sel).forEach((item,i) => item.hidden = i !== n)
  }
})
const setShell = tabs('.shells', n => one('pre code').textContent = commands[n])
if (/Windows/i.test(navigator.userAgent)) setShell(1)
one('.photo').onclick = () => {
  const selected = one('.photo img:not([hidden])')
  zoom.src = selected.src
  zoom.alt = selected.alt
  modal.showModal()
  modal.scrollLeft = 0
}
one('.x').onclick = () => modal.close()
modal.onclick = e => {if (e.target === modal) modal.close()}
let timer
function notify(text) {
  clearTimeout(timer)
  notice.textContent = text
  notice.classList.add('on')
  timer = setTimeout(() => notice.classList.remove('on'), 2500)
}
for (const button of all('.copy')) {
  button.onclick = async () => {
    const target = button.querySelector('code') || one('pre code')
    try {
      await navigator.clipboard.writeText(button.dataset.copy || target.textContent)
      notify(pt ? 'Copiado!' : 'Copied to clipboard')
    } catch {
      const range = document.createRange()
      range.selectNodeContents(target)
      const selection = window.getSelection()
      selection.removeAllRanges()
      selection.addRange(range)
      notify(pt ? 'Use Ctrl+C ou ⌘C para copiar' : 'Press Ctrl+C or ⌘C to copy')
    }
  }
}
const menu = one('.menu')
function toggleNav(open) {
  one('nav').classList.toggle('open',open)
  menu.setAttribute('aria-expanded',String(open))
}
menu.onclick = () => toggleNav(menu.getAttribute('aria-expanded') !== 'true')
document.addEventListener('click', e => {if (!menu.contains(e.target)) toggleNav(false)})
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && menu.getAttribute('aria-expanded') === 'true') {
    toggleNav(false)
    menu.focus()
  }
})
one('.lang').onclick = () => {
  one('.lang').href = one('.lang').getAttribute('href').split('#')[0] + location.hash
}
