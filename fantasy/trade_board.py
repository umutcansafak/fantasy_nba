"""Two rosters side by side: tap a player, or drag him, to put him in the trade or take him out."""
import streamlit as st

CSS = """
.wrap{display:grid;grid-template-columns:1fr 1fr;gap:.75rem;font-family:var(--st-font);color:var(--st-text-color);
  font-variant-numeric:tabular-nums}
.zone{border:2px dashed color-mix(in srgb,var(--side) 70%,transparent);border-radius:.75rem;padding:.5rem;min-height:4.25rem;
  display:flex;flex-wrap:wrap;align-content:flex-start;gap:.375rem;background:color-mix(in srgb,var(--side) 14%,transparent)}
.zone.over{border-style:solid;background:color-mix(in srgb,var(--side) 34%,transparent)}
.zone h4{flex-basis:100%;margin:0;font-size:.875rem;font-weight:700}
.zone p{margin:0;font-size:.8125rem;opacity:.8}
.mine{--side:#2f6bff}.theirs{--side:#f2691d}
.chip{display:flex;align-items:center;gap:.375rem;border:0;border-radius:2rem;padding:.1875rem .625rem .1875rem .1875rem;
  background:var(--c);color:#fff;font:700 .8125rem var(--st-font);max-width:100%}
.ghost{position:fixed;z-index:9999;pointer-events:none;box-shadow:0 .25rem .75rem rgb(0 0 0/.5)}
.row,.chip{user-select:none}.chip{cursor:grab}.chip.leaving{opacity:.35}
.chip span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.list{margin-top:.5rem;max-height:25rem;overflow-y:auto;scrollbar-width:thin}
.row{display:grid;grid-template-columns:2.25rem minmax(0,1fr) auto;align-items:center;gap:.5rem;width:100%;padding:.25rem .375rem;border:0;
  border-bottom:1px solid var(--st-border-color);background:none;color:inherit;text-align:left;cursor:grab;font:400 .75rem var(--st-font)}
.item{position:relative}
.info{position:absolute;left:.375rem;top:50%;translate:0 -50%;width:2.25rem;height:2.25rem;border:0;border-radius:50%;background:none;padding:0;cursor:pointer;
  display:flex;align-items:flex-end;justify-content:flex-end;font:800 0/1 var(--st-font);user-select:none}
.info::after{content:'i';font-size:.6875rem;width:.9375rem;height:.9375rem;line-height:.9375rem;text-align:center;border-radius:50%;background:#ff8a3d;color:#1a0d03}
.info:hover{box-shadow:0 0 0 2px #ff8a3d}
.row:hover{background:color-mix(in srgb,var(--side) 14%,transparent)}
.row[aria-pressed=true]{opacity:.38}
button:focus-visible{outline:2px solid #ff8a3d;outline-offset:-2px}
.pic{width:2.25rem;height:2.25rem;border-radius:50%;overflow:hidden;background:var(--c);display:block}
.chip .pic{width:1.75rem;height:1.75rem}
.pic img{width:100%;height:100%;object-fit:cover;object-position:top;display:block;pointer-events:none}
.row b{display:block;font-size:.875rem;line-height:1.2;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.row small{font-size:.75rem;opacity:.8;display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.row .out{color:light-dark(#b42318,#ff9b8f);opacity:1;font-weight:700}
.row .hp{display:inline-block;border-radius:.25rem;padding:0 .25rem;margin-right:.25rem;font-size:.625rem;font-weight:800;line-height:1.4}
.row .n{text-align:right}.row .n b{font-size:1rem}
@media (max-width:640px){.wrap{gap:.5rem}.row{grid-template-columns:2rem minmax(0,1fr) auto;gap:.375rem;padding:.25rem 0}.row .n small{display:none}
  .pic,.info{width:2rem;height:2rem}.info{left:0}}
"""

JS = """
export default function ({ data, parentElement, setStateValue, onInfo }) {
  const root = parentElement.querySelector('.wrap')
  let offer = { give: [...data.offer.give], get: [...data.offer.get] }
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e }
  const face = p => { const s = el('span', 'pic'); s.style.setProperty('--c', p.color); const i = el('img'); i.src = p.photo; i.alt = ''
    i.onerror = () => i.remove(); s.append(i); return s }
  const scroll = [...root.querySelectorAll('.list')].map(l => l.scrollTop)
  const put = (side, id, on) => {
    const has = offer[side].includes(id)
    if (has === on) return
    offer = { ...offer, [side]: on ? [...offer[side], id] : offer[side].filter(x => x !== id) }
    draw(); setStateValue('offer', offer)
  }
  // Mouse drag with pointer events: buttons don't take part in native drag and drop everywhere. On touch, tap.
  let dragged = false
  const drag = (down, side, p, zone, chip) => { // chip: already in the trade, so dropping it outside takes him out
    dragged = false
    if (down.pointerType === 'touch' || down.button !== 0) return
    let ghost = null
    const inside = e => { const z = zone.getBoundingClientRect()
      return e.clientX >= z.left && e.clientX <= z.right && e.clientY >= z.top && e.clientY <= z.bottom }
    const move = e => {
      if (!ghost) {
        if (Math.hypot(e.clientX - down.clientX, e.clientY - down.clientY) < 6) return
        dragged = true
        ghost = el('span', 'chip ghost'); ghost.style.setProperty('--c', p.color); ghost.append(face(p), el('span', '', p.name)); root.append(ghost)
      }
      ghost.style.left = e.clientX + 8 + 'px'; ghost.style.top = e.clientY - 16 + 'px'
      zone.classList.toggle('over', inside(e)); chip?.classList.toggle('leaving', !inside(e))
    }
    const end = e => {
      removeEventListener('pointermove', move); removeEventListener('pointerup', end); removeEventListener('pointercancel', end)
      ghost?.remove(); zone.classList.remove('over'); chip?.classList.remove('leaving')
      if (ghost && e.type === 'pointerup' && inside(e) === !chip) put(side, p.id, !chip)
      setTimeout(() => { dragged = false })
    }
    addEventListener('pointermove', move); addEventListener('pointerup', end); addEventListener('pointercancel', end)
  }
  const draw = () => {
    const keep = [...root.querySelectorAll('.list')].map(l => l.scrollTop)
    root.replaceChildren(...[['give', 'mine', 'You give'], ['get', 'theirs', 'You get']].map(([side, cls, title], n) => {
      const col = el('section', cls), zone = el('div', 'zone'), list = el('div', 'list')
      zone.append(el('h4', '', title))
      const chosen = data[side].filter(p => offer[side].includes(p.id))
      if (!chosen.length) zone.append(el('p', '', 'Tap or drag players here'))
      for (const p of chosen) {
        const c = el('button', 'chip'); c.type = 'button'; c.style.setProperty('--c', p.color)
        c.append(face(p), el('span', '', p.name)); c.title = c.ariaLabel = `Take ${p.name} out of the trade`
        c.onclick = () => { if (!dragged) put(side, p.id, false) }
        c.onpointerdown = e => drag(e, side, p, zone, c); zone.append(c)
      }
      for (const p of data[side]) {
        const r = el('button', 'row'); r.type = 'button'; r.ariaPressed = String(offer[side].includes(p.id))
        const t = el('span'); t.style.minWidth = 0; t.append(el('b', '', p.name))
        const s = el('small', '', p.line)
        if (p.health && p.tone) { const h = el('span', 'hp', p.health); [h.style.background, h.style.color] = p.tone; s.prepend(h) } else if (p.health) { s.append(' ', el('span', 'out', p.health)) } t.append(s)
        const g = el('span', 'n'); g.append(el('b', '', p.games), el('small', '', 'games'))
        r.append(face(p), t, g)
        r.onclick = () => { if (!dragged) put(side, p.id, !offer[side].includes(p.id)) }
        r.onpointerdown = e => drag(e, side, p, zone)
        if (!onInfo) { list.append(r); continue }
        // the photo opens the player's numbers; it can still be dragged with the rest of the row
        const box = el('div', 'item'), i = el('button', 'info', 'i'); i.type = 'button'; i.title = i.ariaLabel = `See ${p.name}’s numbers`
        i.onclick = () => { if (!dragged) onInfo(p.id) }
        i.onpointerdown = r.onpointerdown
        box.append(r, i); list.append(box)
      }
      col.append(zone, list); return col
    }))
    root.querySelectorAll('.list').forEach((l, i) => { l.scrollTop = keep[i] ?? scroll[i] ?? 0 })
  }
  draw()
}
"""

_BOARD = st.components.v2.component("trade_board", html='<div class="wrap"></div>', css=CSS, js=JS)


def trade_board(give: list[dict], get: list[dict], start: dict, key: str) -> dict:
    """Players are dicts with id, name, line, health, games, color, photo, and optionally tone ([background, text] of a health tag). Returns {"give": [ids], "get": [ids]}."""
    offer = (st.session_state.get(key) or {}).get("offer") or start
    result = _BOARD(key=key, data={"give": give, "get": get, "offer": offer}, on_offer_change=lambda: None)
    return result.get("offer") or offer
