// Fantasy teams with their players, like the team and matchup screens of ESPN's app: any day, any week, the last days, two seasons.
import { $, core, load, player, teams, photo, color, face, health, esc } from './site.js'
import { sheet, hero } from './sheet.js'

const Q = await load('squads'), today = Q.today
// a game of a day: [opponent, at home, own score, their score, ...box]; a box: [MIN, PTS, REB, AST, STL, BLK, 3PM, FGM, FGA, FTM, FTA, TO]
const COLS = [['MIN', 0], ['PTS', 1], ['REB', 2], ['AST', 3], ['STL', 4], ['BLK', 5], ['3PM', 6], ['FG', 7], ['FT', 9], ['TO', 11]]
const RANGES = [['7', 'Last 7 days'], ['15', 'Last 15 days'], ['30', 'Last 30 days'], ['season', `${core.season} season`], ['prev', `${core.season - 1} season`]]
const bench = s => Q.bench.includes(s), ORDER = s => bench(s) ? 100 + s : s
const add = boxes => boxes.length ? boxes.reduce((a, b) => a.map((v, i) => v + b[i])) : null
const clock = at => at ? new Date(at * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : ''

/** One menu for the days: the whole week, a day of it and, with `ranges`, the last days and the seasons. */
function when(W, f, ranges, pick) {
  const box = document.createElement('label'), now = f.range ?? 'd' + f.day, opt = (v, t) => `<option value="${v}"${v === now ? ' selected' : ''}>${t}</option>`
  const days = opt('dall', 'Whole week') + W.days.map(([d, name, n, month]) => opt('d' + d, `${d === today ? 'Today, ' : ''}${name} ${month} ${n}`)).join('')
  box.className = 'when'
  box.innerHTML = `<select aria-label="Show">${ranges ? `<optgroup label="Week ${f.week}">${days}</optgroup><optgroup label="Per game">${RANGES.map(r => opt(...r)).join('')}</optgroup>` : days}</select>`
  box.firstChild.onchange = e => { const v = e.target.value; if (v[0] === 'd') { f.range = null; f.day = v === 'dall' ? 'all' : +v.slice(1) } else f.range = v; pick() }
  return box
}

/** Who was on a team on a day, or at any time in the week, with what he did: {id, slot, box, games, line, left}. */
function lines(W, team, day) {
  const now = Q.teams[team] ?? [], on = d => W.rosters[d]?.[team] ?? (d < today ? [] : now)
  const meet = g => g ? `${g[1] === 0 ? '@' : 'vs'} ${g[0]}` : ''
  if (day !== 'all') return on(day).map(([id, slot]) => {
    const g = W.games[id]?.[day], next = W.plan[player(id).nba]?.[day]
    return { id, slot, box: g ? g.slice(4) : null, line: g ? `${meet(g)}${g[2] == null ? '' : `, ${g[2] > g[3] ? 'W' : 'L'} ${g[2]}–${g[3]}`}` : !next ? 'No game' : day < today ? `${meet(next)}, did not play` : `${meet(next)} ${clock(next[2])}` }
  })
  const found = new Map(), days = W.days.map(d => d[0])
  for (const d of days) for (const [id, slot] of on(d)) { const r = found.get(id) ?? { id, boxes: [], left: 0 }; r.slot = slot; r.last = d; const g = W.games[id]?.[d]; if (g) r.boxes.push(g.slice(4)); else if (d >= today && W.plan[player(id).nba]?.[d]) r.left++; found.set(id, r) }
  return [...found.values()].map(r => ({ id: r.id, slot: r.slot, gone: r.last < days.at(-1), box: add(r.boxes), games: r.boxes.length,
    line: [r.boxes.length || !r.left ? `${r.boxes.length} ${r.boxes.length === 1 ? 'game' : 'games'}` : '', r.left ? `${r.left} ${r.boxes.length ? 'left' : r.left === 1 ? 'game to come' : 'games to come'}` : '', r.last < days.at(-1) ? 'left the team' : ''].filter(Boolean).join(', ') }))
}
const lineup = rows => rows.sort((a, b) => (a.gone ?? 0) - (b.gone ?? 0) || ORDER(a.slot) - ORDER(b.slot) || (b.box?.[1] ?? -1) - (a.box?.[1] ?? -1))

function grid(rows, { per = false, sort, sum }) {
  const cell = (b, k, n) => { if (!b) return '–'; const v = i => per ? (b[i] / n).toFixed(1) : b[i]; return k === 7 || k === 9 ? `${v(k)}-${v(k + 1)}<small>${b[k + 1] ? Math.round(100 * b[k] / b[k + 1]) + '%' : '–'}</small>` : v(k) }
  const by = r => { const k = COLS.find(c => c[0] === sort)[1]; return !r.box ? -1 : k === 7 || k === 9 ? r.box[k] / (r.box[k + 1] || 1e9) : r.box[k] / (per ? r.games : 1) }
  const part = s => s === 13 ? 'Injured reserve' : bench(s) ? 'Bench' : 'Starters'
  let title = ''
  const all = sort ? [...rows].sort((a, b) => by(b) - by(a)) : lineup(rows), total = sum && add(rows.map(r => r.box).filter(Boolean))
  return `<div class="lt log sq" tabindex="0" role="region" aria-label="Players"><table><thead><tr><th scope="col"><button type="button" data-sort="">Player</button></th>${COLS.map(([c]) => `<th scope="col"${c === sort ? ' class="on" aria-sort="descending"' : ''}><button type="button" data-sort="${c}">${c}${c === sort ? ' ▼' : ''}</button></th>`).join('')}</tr></thead><tbody>${all.map(r => {
    const p = player(r.id), t = r.gone ? 'Left during the week' : part(r.slot), head = !sort && t !== title ? `<tr class="mon"><th scope="colgroup" colspan="${COLS.length + 1}">${title = t}</th></tr>` : ''
    return `${head}<tr><th scope="row" class="who"><div><b>${Q.slots[r.slot] ?? ''}</b>${face(r.id, p.nba)}<div><strong><button type="button" class="name" data-player="${r.id}">${esc(p.name)}</button></strong><small>${health(p.health)}${p.nba}${r.line ? `, ${r.line}` : ''}</small></div></div></th>${COLS.map(([c, k]) => `<td${c === (sort || 'PTS') ? ' class="on"' : ''}>${cell(r.box, k, r.games)}</td>`).join('')}</tr>`
  }).join('')}${total ? `<tr class="sum-row"><th scope="row">All players</th>${COLS.map(([, k]) => `<td>${cell(total, k, 1)}</td>`).join('')}</tr>` : ''}</tbody></table></div>`
}

/** A team's players in `el`. f holds the choices: {week, day, range, sort}. `arrows`: the week can be changed here too. */
export async function squad(el, team, f, { arrows = false } = {}) {
  const redraw = () => squad(el, team, f, { arrows }), W = await load(`squads/${f.week}`), left = $('.sq', el)?.scrollLeft ?? 0
  const rows = f.range ? (Q.teams[team] ?? []).map(([id, slot]) => { const b = Q.numbers[id]?.[f.range]; return { id, slot, box: b?.slice(1) ?? null, games: b?.[0], line: b ? `${b[0]} ${b[0] === 1 ? 'game' : 'games'}` : 'no games' } }) : lines(W, team, f.day)
  const note = f.range ? 'Per game, for the players on the team today.' : f.day === 'all' ? 'Totals of the days a player was on the team, bench games too, so they can be more than the team’s score.' : dayNote(W, f.day)
  el.innerHTML = `${arrows && !f.range ? `<div class="ctl wk"><button type="button" class="btn icon" data-step="-1" aria-label="Previous week"${core.weeks[f.week - 1] ? '' : ' disabled'}>‹</button><b>Week ${f.week}</b><button type="button" class="btn icon" data-step="1" aria-label="Next week"${core.weeks[f.week + 1] ? '' : ' disabled'}>›</button></div>` : ''}${
    rows.length ? grid(rows, { per: !!f.range, sort: f.sort, sum: !f.range }) : '<p>No lineup was saved for this day.</p>'}<p class="note">${note}</p>`
  el.prepend(when(W, f, true, redraw))
  if ($('.sq', el)) $('.sq', el).scrollLeft = left
  for (const b of el.querySelectorAll('[data-step]')) b.onclick = () => { f.week += +b.dataset.step; f.day = 'all'; redraw() }
  for (const b of el.querySelectorAll('[data-sort]')) b.onclick = () => { f.sort = b.dataset.sort === f.sort ? '' : b.dataset.sort; redraw() }
}
const busy = (W, d) => Object.values(W.plan).some(p => p[d])
function dayNote(W, day) {
  if (!busy(W, day)) { const next = W.days.find(d => d[0] > day && busy(W, d[0])); return `No NBA games ${day === today ? 'today' : 'on this day'}.${next && day >= today ? ` The next ones are on ${next[1]} ${next[2]}.` : ''}` }
  return day >= today ? 'Numbers appear the morning after the games. Times are your own.' : 'The lineup as it was saved that day; a later change can be missing.'
}

const SHOWN = ['FG%', 'FT%', '3PM', 'REB', 'AST', 'STL', 'BLK', 'TO', 'PTS'], NINE = [...SHOWN.filter(c => core.cats.includes(c)), ...core.cats.filter(c => !SHOWN.includes(c))]
/** The nine categories: the week's, or a finished day's, added up from the starters. Nothing for a day still to come. */
function score(week, sides, day) {
  if (day === 'all') return NINE.filter(c => week[c]).map(c => [c, ...week[c]])
  if (!sides.some(s => s.some(r => r.box))) return []
  const [x, y] = sides.map(s => add(s.filter(r => r.box && !bench(r.slot)).map(r => r.box)))
  return NINE.map(c => {
    const k = COLS.find(col => col[0] === c.replace('%', ''))?.[1], pc = c.endsWith('%')
    const [a, b] = [x, y].map(v => !v || k == null ? null : pc ? v[k + 1] ? 100 * v[k] / v[k + 1] : null : v[k]), text = v => v == null ? '–' : pc ? v.toFixed(1) + '%' : v
    return [c, text(a), text(b), a == null || b == null || a === b ? null : (a > b) === (c !== 'TO') ? 'left' : 'right']
  })
}

/** The matchup: the nine categories side by side, the winner's number in the team's colour. `week`: the categories so far. */
export async function versus(el, mine, theirs, f, week) {
  const W = await load(`squads/${f.week}`), rows = score(week, [mine, theirs].map(t => lines(W, t, f.day)), f.day)
  const won = side => rows.filter(r => r[3] === side).length
  el.innerHTML = `${rows.length ? `<div class="nine9">${rows.map(([c, a, b, lead]) => `<div><b class="${lead === 'left' ? 'mine' : ''}">${a}</b><span>${c}</span><b class="${lead === 'right' ? 'theirs' : ''}">${b}</b></div>`).join('')}</div>` : ''}${
    f.day === 'all' ? '' : `<p class="note">${rows.length ? `${won('left')}–${won('right')} on this day. ` : ''}${dayNote(W, f.day)}</p>`}`
  el.prepend(when(W, f, false, () => versus(el, mine, theirs, f, week)))
}

let show
/** Opens a team's window. */
export async function openTeam(team) {
  show ??= sheet()
  const t = teams.get(team), box = await show(t.name, `${hero(color(t.nba), photo(t.star, 350), esc(t.name), [`Week ${core.now} is on now`])}<div class="body"></div>`)
  await squad($('.body', box), team, { week: core.now, day: 'all', sort: '' }, { arrows: true })
}
