// Windows over the page. The cross, Escape, a tap outside and the browser's back button close the top one; the page behind stays as it was.
import { $ } from './site.js'

const open = []
let leaving = Promise.resolve()
addEventListener('popstate', () => {
  const top = open.at(-1)
  if (top && (history.state?.sheet ?? 0) < open.length) { top.byBack = true; top.box.close() }
})

/** Returns show(label, html): puts the html in the window, opens it, and gives back its element. */
export function sheet() {
  const box = document.createElement('dialog'), me = { box, byBack: false }
  let opener
  box.className = 'sheet'
  document.body.append(box)
  box.onclick = e => { if (e.target === box || e.target.closest('.x')) box.close() }
  box.onclose = () => {
    open.splice(open.indexOf(me), 1)
    if (!open.length) document.documentElement.style.overflow = ''
    // wait until this window has left the browser's history before the next one opens
    if (!me.byBack) { leaving = new Promise(r => { addEventListener('popstate', r, { once: true }); setTimeout(r, 1000) }); history.back() }
    me.byBack = false
    opener?.focus({ preventScroll: true })
  }
  return async (label, html) => {
    const from = document.activeElement
    await leaving
    box.setAttribute('aria-label', label)
    box.innerHTML = html
    if (!box.open) {
      opener = from
      open.push(me)
      history.pushState({ sheet: open.length }, '')
      document.documentElement.style.overflow = 'hidden'
      box.showModal()
    }
    box.scrollTop = 0
    return box
  }
}
export const hero = (color, img, name, lines) => `<div class="hero" style="--c:${color}"><img src="${img}" alt=""><div><h2>${name}</h2>${lines.map(l => `<p>${l}</p>`).join('')}</div><button type="button" class="x" aria-label="Close">✕</button></div>`
