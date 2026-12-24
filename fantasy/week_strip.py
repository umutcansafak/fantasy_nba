"""The season as a row of tiles, one per week, like the levels of a game. Tap one to open that week."""
import streamlit as st

CSS = """
.strip{display:flex;gap:.25rem;overflow-x:auto;padding:.25rem .125rem .5rem;scrollbar-width:thin;font-family:var(--st-font);
  font-variant-numeric:tabular-nums}
.wk{flex:none;font-family:inherit;width:3.5rem;border:2px solid transparent;border-radius:.625rem;padding:.1875rem .125rem .25rem;cursor:pointer;color:#fff;
  background:var(--c);display:grid;justify-items:center;gap:.0625rem;text-align:center;transition:transform .12s}
.wk:hover{transform:translateY(-.1875rem)}
.wk:focus-visible{outline:3px solid #ff8a3d;outline-offset:2px}
.won{--c:#1d4ed8}.lost{--c:#b83c0a}.tied{--c:#475569}
.now{--c:#ff8a3d;color:#1a0f05}
.next{--c:var(--st-secondary-background-color);color:var(--st-text-color);border:2px dashed var(--st-border-color)}
.wk[aria-pressed=true]{border:2px solid var(--st-text-color);box-shadow:0 0 0 2px var(--st-background-color) inset}
.no{font:900 1rem/1 var(--st-heading-font)}
.pic{width:1.5rem;height:1.5rem;border-radius:50%;overflow:hidden;background:var(--t);display:block}
.pic img{width:100%;height:100%;object-fit:cover;object-position:top;display:block}
.wk b{font-size:.6875rem;line-height:1.2;white-space:nowrap}
@media (prefers-reduced-motion:reduce){.wk{transition:none}.wk:hover{transform:none}}
"""

JS = """
export default function ({ data, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector('.strip')
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e }
  root.replaceChildren(...data.weeks.map(w => {
    const b = el('button', 'wk ' + w.state); b.type = 'button'
    b.ariaPressed = String(w.week === data.chosen)
    b.ariaLabel = b.title = `Week ${w.week}, ${w.result}, ${w.opponent}`
    const pic = el('span', 'pic'); pic.style.setProperty('--t', w.color)
    if (w.photo) { const i = el('img'); i.src = w.photo; i.alt = ''; i.onerror = () => i.remove(); pic.append(i) }
    b.append(el('span', 'no', w.week), pic, el('b', '', w.result))
    b.onclick = () => setTriggerValue('week', w.week)
    return b
  }))
  const on = root.querySelector('[aria-pressed=true]')
  if (on) root.scrollLeft = on.offsetLeft - root.offsetLeft - (root.clientWidth - on.offsetWidth) / 2
}
"""

_STRIP = st.components.v2.component("week_strip", html='<div class="strip" role="group" aria-label="Weeks"></div>', css=CSS, js=JS)


def week_strip(weeks: list[dict], chosen: int, target: str, key: str = "week-strip"):
    """weeks: week, state (won / lost / tied / now / next), result, opponent, photo, color.
    A tap writes the week to `st.session_state[target]`."""
    def pick():
        week = st.session_state[key].week
        if week is not None:
            st.session_state[target] = int(week)
    _STRIP(key=key, data={"weeks": weeks, "chosen": chosen}, on_week_change=pick)
