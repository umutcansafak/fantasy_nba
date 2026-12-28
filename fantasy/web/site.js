// Frame shared by every page: data, my team, menus, tables. Each page has its own module next to this one.
export const $ = (q, el = document) => el.querySelector(q)
export const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c])
const files = {}
export const load = name => files[name] ??= fetch(`data/${name}.json?v=${document.body.dataset.built}`).then(r => {
  if (!r.ok) { delete files[name]; throw new Error(`${name}: ${r.status}`) }
  return r.json()
})
export const core = await load('core')
export const main = $('main')
const saved = { get: k => { try { return localStorage.getItem(k) } catch { return null } }, set: (k, v) => { try { localStorage.setItem(k, v) } catch { /* private window */ } } }
export { saved }

export const teams = new Map(core.teams.map(([id, name, star, nba]) => [id, { id, name, star, nba }]))
const TEAM = document.body.dataset.league ? `team-${document.body.dataset.league}` : 'team' // each league remembers its own
export const state = { me: teams.has(+saved.get(TEAM)) ? +saved.get(TEAM) : core.me }
export const teamName = t => teams.get(+t)?.name ?? 'Free agent'
export const PLAIN = { PTS: 'Points', REB: 'Rebounds', AST: 'Assists', STL: 'Steals', BLK: 'Blocks', '3PM': 'Threes made', 'FG%': 'Field goal %', 'FT%': 'Free throw %', TO: 'Turnovers' }
export const player = id => { const p = core.players[id] ?? ['Unknown player', 'FA', 0, 'Healthy', '']; return { id, name: p[0], nba: p[1], owner: p[2], health: p[3], injury: p[4] } }

const IMG = 'https://a.espncdn.com/combiner/i?img=/i'
export const photo = (id, w = 130) => `${IMG}/headshots/nba/players/full/${id}.png&w=${w}&h=${Math.round(w * .73)}`
export const logo = (t, s = 96) => `${IMG}/teamlogos/nba/500/${{ UTA: 'utah', NOP: 'no' }[t] ?? t.toLowerCase()}.png&w=${s}&h=${s}`
export const color = t => core.nba[t]?.[1] ?? '#33415f'
export const face = (id, nba) => `<span class="face" style="--c:${color(nba)}">${id ? `<img src="${photo(id)}" alt="" loading="lazy">` : ''}</span>`
const SHORT = { Probable: 'PROB', Questionable: 'QUES', Doubtful: 'DOUBT', 'Day to day': 'DTD', Suspended: 'SUSP', Out: 'OUT', 'Out for season': 'OUT, season' } // as short as in ESPN's app
export const short = h => SHORT[h] ?? h
/** The same in a menu, where only text fits. */
export const inMenu = p => p.name + (p.health === 'Healthy' ? '' : ` (${short(p.health)})`)
export const health = h => h === 'Healthy' || !core.health[h] ? '' : `<span class="hp" style="background:${core.health[h][0]};color:${core.health[h][1]}" title="${h}">${short(h)}</span> `
/** The line under a player's name on every page: health, NBA team, fantasy team. */
export const tag = (p, nba = p.nba) => `${health(p.health)}${nba}, <span class="own">${esc(teamName(p.owner))}</span>`
export const signed = (v, d = 1, unit = '') => v == null ? '–' : (n => (n < 0 ? '' : '+') + n.toFixed(d) + unit)(+v.toFixed(d) + 0 || 0)
export const pct = v => Math.round(100 * v) + '%'
export const list = w => w.length < 2 ? w.join('') : w.slice(0, -1).join(', ') + ' and ' + w.at(-1)

/** A menu: options are [value, label]; `pick` gets the value as text. */
export const select = (label, options, value, id) => `<label class="f">${esc(label)}<select id="${id}">${options.map(([v, l]) =>
  `<option value="${esc(v)}"${String(v) === String(value) ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select></label>`
export const teamOptions = (first = [], skip) => [...first, ...[state.me, ...[...teams.keys()].filter(t => t !== state.me)].filter(t => t !== skip)
  .map(t => [t, teamName(t) + (t === state.me ? ' (you)' : '')])]
export const pills = (options, value, id, label) => `<div class="pills" id="${id}" role="group" aria-label="${esc(label)}">${options.map(([v, l]) =>
  `<button type="button" data-v="${esc(v)}" aria-pressed="${String(v) === String(value)}">${esc(l)}</button>`).join('')}</div>`
export function onPills(el, pick) {
  el.onclick = e => {
    const b = e.target.closest('button[data-v]')
    if (!b) return
    for (const x of el.children) x.ariaPressed = String(x === b)
    pick(b.dataset.v)
  }
}

/** One box with a tab for each part. panes: {key: [name, html, shorter name for a phone]}. All parts stay in the page; one shows. */
export const tabbed = (panes, open, label) => `<div class="tabbed"><div class="tabs" role="group" aria-label="${esc(label)}">${Object.entries(panes).map(([k, [name, , short]]) =>
  `<button type="button" data-v="${k}" aria-pressed="${k === open}">${short ? `<span class="long">${esc(name)}</span><span class="short">${esc(short)}</span>` : esc(name)}</button>`).join('')}</div>
  ${Object.entries(panes).map(([k, [, html]]) => `<div data-pane="${k}"${k === open ? '' : ' hidden'}>${html}</div>`).join('')}</div>`
/** Makes the tabs work; returns a function that opens a tab. */
export function onTabs(pick, el = main) {
  const box = $('.tabbed', el), bar = $('.tabs', box)
  const open = v => { for (const p of box.querySelectorAll(':scope > [data-pane]')) p.hidden = p.dataset.pane !== v; for (const b of bar.children) b.ariaPressed = String(b.dataset.v === v); pick(v) }
  onPills(bar, open)
  return open
}

/** Table with photos, sorted by the pills, the order button or a tap on a heading.
 * cols: [key, heading, small line]; rows: {id (a player) or star (a team's best player, for the photo) with team, nba, logo, name, sub (html), me, c: {key: [number to sort by, text, small line, "hi" / "lo"]}}.
 * `keep` holds the sorting, so it survives a change of team. */
export function table(el, { cols, rows, first = 'Player', words = ['Highest first', 'Lowest first'], label, keep, low = false, menu = true, limit }) {
  keep.by = cols.some(c => c[0] === keep.by) ? keep.by : cols[0][0]
  keep.high ??= true
  const draw = () => {
    const { by, high } = keep, v = r => r.c[by][0]
    const known = rows.filter(r => v(r) != null).sort((a, b) => v(b) - v(a))
    let place = 0
    known.forEach((r, i) => { if (!i || v(r) !== v(known[i - 1])) place = i + 1; r.place = place })
    const none = rows.filter(r => v(r) == null)
    none.forEach(r => { r.place = '–' })
    const shown = [...(high ? known : [...known].reverse()), ...none]
    const cut = keep.all ? shown : shown.slice(0, limit ?? shown.length)
    const old = el.querySelector('.lt'), left = old?.scrollLeft ?? 0
    el.innerHTML = (menu ? `<div class="ctl">${pills(cols.map(c => [c[0], c[1]]), by, 'x', 'Sort by').replace('id="x"', 'data-sort')}
      <button type="button" class="btn order">${high ? '↓ ' + words[0] : '↑ ' + words[1]}</button></div>` : '') +
      `<div class="lt" tabindex="0" role="region" aria-label="${esc(label)}"><table><thead><tr><th scope="col" class="who">${esc(first)}</th>${cols.map(([k, h, s]) =>
        `<th scope="col" class="${k === by ? 'on' : ''}"${k === by ? ` aria-sort="${high ? 'descending' : 'ascending'}"` : ''}><button type="button" data-k="${esc(k)}">${esc(h)}${k === by ? (high ? ' ▼' : ' ▲') : ''}${s ? `<small>${esc(s)}</small>` : ''}</button></th>`).join('')
      }</tr></thead><tbody>${cut.map(r => `<tr class="${r.me ? 'me' : r.cls ?? ''}"><th scope="row" class="who"><div><b>${r.place}</b>${r.logo
        ? `<span class="face" style="--c:#fff"><img src="${logo(r.logo)}" alt="" loading="lazy" style="object-fit:contain;padding:.125rem"></span>` : face(r.id ?? r.star, r.nba)
      }<div><strong>${r.id ? `<button type="button" class="name" data-player="${r.id}">${esc(r.name)}</button>` : r.team ? `<button type="button" class="name" data-team="${r.team}">${esc(r.name)}</button>` : esc(r.name)}</strong><small>${r.sub ?? ''}</small></div>${r.act ?? ''}</div></th>${cols.map(([k]) => {
        const [, text, small, tone] = r.c[k]
        return `<td class="${tone ?? ''}${k === by ? ' on' : ''}"><span>${esc(text)}${small ? `<small>${esc(small)}</small>` : ''}</span></td>`
      }).join('')}</tr>`).join('')}</tbody></table></div>` + (cut.length < shown.length ? `<button type="button" class="btn" data-all>Show all ${shown.length}</button>` : '')
    el.querySelector('.lt').scrollLeft = left
  }
  el.onclick = e => {
    const b = e.target.closest('button')
    if (!b) return
    if (b.matches('.order')) keep.high = !keep.high
    else if (b.dataset.k) { if (keep.by === b.dataset.k) keep.high = !keep.high; else { keep.by = b.dataset.k; keep.high = true } }
    else if (b.dataset.v) keep.by = b.dataset.v
    else if ('all' in b.dataset) keep.all = true
    else return
    draw()
  }
  draw()
}

/** The court: the ball nears the right basket as the left side gets closer to winning. Same drawing as ui.court_html. */
export function court(chance, h = 110) {
  const mid = h / 2, key = h * .17, arc = h * .42, x = 70 + 800 * Math.min(Math.max(chance, 0), 1)
  const side = `<rect x="8" y="${mid - key}" width="150" height="${2 * key}"/><path d="M158 ${mid - key * .7}a${key * .7} ${key * .7} 0 0 1 0 ${key * 1.4}"/><path d="M8 ${mid - arc}H90A${arc * 1.9} ${arc} 0 0 1 90 ${mid + arc}H8"/><circle cx="44" cy="${mid}" r="7"/>`
  return `<div class="floor" style="--ball:${(x / 9.4).toFixed(1)}%"><svg class="court" viewBox="0 0 940 ${h}" aria-hidden="true"><g fill="none" stroke="#fff" stroke-width="3" opacity=".5"><rect x="8" y="6" width="924" height="${h - 12}"/><path d="M470 6V${h - 6}"/><circle cx="470" cy="${mid}" r="${h * .24}"/>${side}<g transform="matrix(-1 0 0 1 940 0)">${side}</g></g><g transform="translate(${x.toFixed(0)} ${mid})"><circle r="${h * .17}" fill="#ff8a3d" stroke="#0f1b3d" stroke-width="3"/><g fill="none" stroke="#0f1b3d" stroke-width="3" transform="scale(${h * .17 / 25})"><path d="M-25 0H25M0-25V25M-17-18Q-5 0-17 18M17-18Q5 0 17 18"/></g></g></svg></div>`
}

// ------------------------------------------------------------------ my team, light and dark
let redraw = () => {}
/** The page's own drawing; runs now and again whenever my team changes. */
export async function page(draw) {
  redraw = async () => {
    try { await draw() } catch (e) {
      console.error(e)
      main.innerHTML = '<p class="off">This page couldn’t load its numbers. Reload the page to try again.</p>'
    }
  }
  await redraw()
}
const mine = $('#my-team')
mine.innerHTML = [...teams.values()].map(t => `<option value="${t.id}"${t.id === state.me ? ' selected' : ''}>${esc(t.name)}</option>`).join('')
mine.onchange = () => { state.me = +mine.value; saved.set(TEAM, state.me); redraw() }
$('#updated').textContent = core.updated
const theme = $('#theme'), MODES = ['auto', 'light', 'dark'], WORDS = { auto: '◐ Auto', light: '☀ Light', dark: '☾ Dark' }
const paint = m => { if (m === 'auto') delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = m; theme.textContent = WORDS[m]; theme.ariaLabel = `Colours: ${m}. Tap to change` }
let mode = MODES.includes(saved.get('theme')) ? saved.get('theme') : 'auto'
paint(mode)
theme.onclick = () => { mode = MODES[(MODES.indexOf(mode) + 1) % 3]; saved.set('theme', mode); paint(mode) }
// a tap on a player or a fantasy team anywhere opens its window over the page
document.addEventListener('click', async e => {
  const any = '[data-player],[data-team]', at = e.target.closest(any) ?? (e.target.closest('button,a,select,input') ? null : e.target.closest('.lt .who')?.querySelector(any)), v = document.body.dataset.built
  if (at?.dataset.player) (await import(`./player_card.js?v=${v}`)).openPlayer(+at.dataset.player)
  else if (at) (await import(`./squad.js?v=${v}`)).openTeam(+at.dataset.team)
})
addEventListener('error', e => { if (e.target.tagName === 'IMG') e.target.style.visibility = 'hidden' }, true) // no photo: leave the colour
