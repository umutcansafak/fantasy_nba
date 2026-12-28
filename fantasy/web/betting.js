import { $, core, main, load, page, player, logo, face, court, health, tag, esc, select, pills, onPills, table, tabbed, onTabs, PLAIN, pct } from './site.js'
import { bets } from './bets.js'

const odds = p => (1 / Math.min(Math.max(p, .01), .99)).toFixed(2)
const CATS = ['PTS', 'REB', 'AST', 'STL', 'BLK', '3PM', 'FG%', 'FT%', 'TO'], keep = { lines: {}, least: {}, box: {} }
const B = await load('betting').catch(() => null)
const NOTE = '<p class="note">These are estimates, not advice. The odds are fair odds (1 divided by the chance), not a bookmaker’s: a bookmaker pays less and also knows late injury news. Games further ahead are less certain, because injuries will change.</p>'
const weekOf = p => B.weeks.find(w => B.games.some(g => g[1] === w && g[2] === p))
const STEPS = { PTS: [10, 15, 20, 25, 30], REB: [4, 6, 8, 10, 12], AST: [2, 4, 6, 8, 10], STL: [1, 2, 3], BLK: [1, 2, 3], '3PM': [1, 2, 3, 4, 5], TO: [1, 2, 3, 4, 5] }
let week = B && weekOf(B.today), day = B?.today, stat = 'PTS', pane = 'bets' // the open tab stays the same from game to game

// chance to finish above a line: negative binomial, as in forecast.chance_over
const lgamma = x => { let s = 1.000000000190015, y = x; const t = x + 5.5; for (const c of [76.18009172947146, -86.50532032941677, 24.01409824083091, -1.231739572450155, .1208650973866179e-2, -.5395239384953e-5]) s += c / ++y; return (x + .5) * Math.log(t) - t + Math.log(2.5066282746310005 * s / x) }
function over(s, mean, line) {
  if (mean <= 0) return 0
  const [a, b] = B.spread[s], v = Math.max(a * mean + b * mean ** 2, mean * 1.02), n = mean ** 2 / (v - mean), q = mean / (mean + n)
  let sum = 0
  for (let k = 0; k <= Math.floor(line); k++) sum += Math.exp(lgamma(k + n) - lgamma(n) - lgamma(k + 1) + n * Math.log(1 - q) + k * Math.log(q))
  return 1 - sum
}
const usual = (s, m) => [.9, .1].map(p => { let k = 0; while (over(s, m, k) > p) k++; return k })

function card([id, , , a, h, sa, sh, win, ra, rh]) {
  const [ca, cb] = B.colors[`${a}-${h}`], done = ra != null
  const foot = done ? [`Final: ${ra} – ${rh}`, (win >= .5) === (rh > ra) ? 'Forecast right' : 'Forecast wrong'] : [`Odds ${odds(1 - win)}`, `Odds ${odds(win)}`]
  return `<a href="?game=${id}" aria-label="${core.nba[a][0]} at ${core.nba[h][0]}"><div class="gc" style="--a:${ca};--b:${cb}"><div class="top"><img class="logo" src="${logo(a)}" alt=""><div class="${win >= .5 ? 'less' : ''}"><b>${sa}</b><span>${a} ${pct(1 - win)}</span></div>
    <div class="r ${win >= .5 ? '' : 'less'}"><b>${sh}</b><span>${h} ${pct(win)}</span></div><img class="logo" src="${logo(h)}" alt=""></div>${court(1 - win)}<div class="foot"><span>${foot[0]}</span><span>${foot[1]}</span></div></div></a>`
}

function all() {
  const inWeek = B.games.filter(g => g[1] === week), days = [...new Set(inWeek.map(g => g[2]))]
  if (day !== 'all' && !days.includes(day)) day = 'all'
  main.innerHTML = `<h1>Betting</h1><p>Who should win each NBA game, by how much, and what every player should do in it. The forecast looks at form, injuries, rest, back-to-backs, minutes and the opponent.</p>
    <p><b>Track record this season:</b> the right winner in ${B.record[0]} of ${B.record[1]} games (${pct(B.record[0] / B.record[1])}). Each forecast uses only what was known before that game.</p>
    <div class="ctl">${select('Week', B.weeks.map(w => [w, `Week ${w} (${core.weeks[w].join(' to ')})${w === weekOf(B.today) ? ', this week' : ''}`]), week, 'week')}${pills([['all', 'Whole week'], ...days.map(d => [d, B.days[d][1]])], day, 'days', 'Day')}</div>
    <p class="note">Tap a game to open it. The big numbers are the forecast score, and the ball moves toward the basket of the team that is more likely to lose.</p>
    ${days.filter(d => day === 'all' || d === day).map(d => `<h3>${B.days[d][0]}</h3><div class="cards games">${inWeek.filter(g => g[2] === d).map(card).join('')}</div>`).join('')}${NOTE}`
  $('#week').onchange = e => { week = +e.target.value; day = week === weekOf(B.today) ? B.today : 'all'; all() }
  onPills($('#days'), v => { day = v === 'all' ? v : +v; all() })
}

/** Who is hurt on both sides, the players with the most minutes first. */
function hurt(g, d, averages) {
  if (!d.injured) return '<p class="note">No injury list was saved that day.</p>'
  const [, , p, a, h] = g, of = id => averages.find(r => r[0] === id)
  const side = t => {
    const all = d.injured.filter(r => r[1] === t).sort((x, y) => (of(y[0])?.[3] ?? 0) - (of(x[0])?.[3] ?? 0))
    return `<section><h3>${core.nba[t][0]}</h3>${all.map(([id, , status, what, chance]) => { const s = of(id)
      return `<div class="hurt"><button type="button" class="pic" data-player="${id}" tabindex="-1" aria-hidden="true">${face(id, t)}</button><div><strong><button type="button" class="name" data-player="${id}">${esc(player(id).name)}</button></strong><small>${tag({ ...player(id), health: 'Healthy' }, t)}</small><small>${s ? `${s[4].toFixed(1)} PTS, ${s[5].toFixed(1)} REB, ${s[6].toFixed(1)} AST` : 'No games this season'}</small></div><div>${health(status)}<small>${[what, chance ? `${chance}% to play` : ''].filter(Boolean).map(esc).join(', ')}</small></div></div>` }).join('') || '<p class="note">Nobody listed.</p>'}</section>`
  }
  const note = d.real ? 'Listed out that day and did not play.' : p === B.today ? 'Players who are out get no minutes in this forecast. Their minutes go to their teammates.'
    : 'Status today. By this game some of them may be back, and the forecast counts that chance.'
  return `<p class="note">${note} The numbers are their season averages.</p><div class="wide even">${side(a)}${side(h)}</div>`
}

async function one(g) {
  const [id, w, , a, h] = g, d = (await load(`betting/${w}`))[id], averages = (await load('players')).game
  week = w
  const nba = t => core.nba[t][0], panes = {
    bets: ['Bets', '<div id="bets"></div>'],
    players: ['Players', `<div class="ctl">${pills([[a, nba(a)], [h, nba(h)]], a, 'side', 'Team')}${d.real ? pills([['players', 'Forecast'], ['real', 'Final']], 'players', 'mode', 'Numbers') : ''}</div><div id="box"></div>
      <p class="note">What each player should do if they play. A tired, returning or doubtful player is already marked down.</p>`],
    odds: ['Player odds', `<div class="ctl">${pills(Object.keys(B.spread).map(s => [s, s]), stat, 'stat', 'Category')}${pills([['line', 'Over or under'], ['least', 'At least']], 'line', 'kind', 'Kind of bet')}</div><div id="lines"></div>`],
    injuries: ['Injuries', hurt(g, d, averages)],
    cats: ['Nine categories', `<div class="wide even"><section><p>${d.lead}</p>${d.cats}</section><section class="say"><h3>Why</h3><ul>${d.why.map(x => `<li>${x}</li>`).join('')}</ul></section></div>`],
  }
  main.innerHTML = `<div class="ctl"><a class="btn" href="betting.html" style="text-decoration:none">← All games</a></div>${d.board}<p>${d.text}</p>
    ${tabbed(panes, pane, 'Parts of this game')}${NOTE}`
  onTabs(v => { pane = v })
  bets($('#bets'), g, d, { odds, over, CATS })
  let side = a, mode = 'players', kind = 'line'
  const under = (p, nba) => tag(d.real ? { ...p, health: 'Healthy' } : p, nba) // today's health says nothing about a past game
  const box = () => table($('#box'), { keep: keep.box, menu: false, label: 'Players in this game', cols: [['MIN', 'MIN'], ...(mode === 'players' ? [['plays', 'Plays']] : []), ...CATS.map(c => [c, c])],
    rows: d[mode].filter(r => r[1] === side).map(([pid, nba, chance, min, ...v]) => { const p = player(pid); return { id: pid, nba, name: p.name, sub: under(p, nba), c: { MIN: [min, Math.round(min)], plays: [chance, chance + '%'],
      ...Object.fromEntries(CATS.map((c, i) => [c, [v[i], v[i] == null ? '–' : c.endsWith('%') ? v[i].toFixed(1) + '%' : mode === 'real' ? v[i] : v[i].toFixed(1)]])) } } }) })
  const lines = () => {
    const i = 4 + CATS.indexOf(stat), regulars = d.players.filter(r => r[2] >= 40 && r[3] >= 18), final = r => d.real?.find(x => x[0] === r[0])?.[i]
    if (kind === 'least') return table($('#lines'), { keep: keep.least, menu: false, label: `Chance of at least this many ${PLAIN[stat]}`, cols: [['sure', '9 in 10 games'], ...STEPS[stat].map(k => [k, `${k}+`]), ...(d.real ? [['final', 'Final']] : [])],
      rows: regulars.map(r => { const p = player(r[0]), m = r[i], real = final(r), low = usual(stat, m)[0]
        return { id: r[0], nba: r[1], name: p.name, sub: under(p, r[1]), c: { sure: [low + m / 1000, `${low}+`], final: [real ?? null, real ?? 'Did not play'],
          ...Object.fromEntries(STEPS[stat].map(k => { const o = over(stat, m, k - 1); return [k, [o, pct(o), odds(o), real == null ? '' : real >= k ? 'hi' : 'lo']] })) } } }) })
    table($('#lines'), { keep: keep.lines, menu: false, label: `Chance to go over a ${PLAIN[stat]} line`, cols: [['mean', 'Forecast'], ['usual', 'Usually'], ['line', 'Line'], ['over', 'Over'], ['oo', 'Over odds'], ['uo', 'Under odds'], ...(d.real ? [['final', 'Final']] : [])],
      rows: regulars.map(r => { const p = player(r[0]), m = r[i], line = Math.floor(m) + .5, o = over(stat, m, line), [lo, hi] = usual(stat, m), real = final(r)
        return { id: r[0], nba: r[1], name: p.name, sub: under(p, r[1]), c: { mean: [m, m.toFixed(1)], usual: [m, `${lo} to ${hi}`], line: [line, line], over: [o, pct(o)], oo: [-o, odds(o)], uo: [o, odds(1 - o)], final: [real ?? null, real ?? 'Did not play', '', real == null ? '' : real > line ? 'hi' : 'lo'] } } }) })
  }
  onPills($('#side'), v => { side = v; box() })
  if (d.real) onPills($('#mode'), v => { mode = v; box() })
  onPills($('#stat'), v => { stat = v; lines() })
  onPills($('#kind'), v => { kind = v; lines() })
  box(); lines(); scrollTo(0, 0)
}

let at
const route = async () => {
  at = location.search
  if (!B) { main.innerHTML = '<h1>Betting</h1><p>Forecasts appear after the next daily update.</p>'; return }
  const id = +new URLSearchParams(location.search).get('game'), g = B.games.find(x => x[0] === id)
  await (g ? one(g) : all())
}
main.addEventListener('click', e => { // open games without loading the page again
  const a = e.target.closest('a[href^="?game="],a[href="betting.html"]')
  if (!a || e.ctrlKey || e.metaKey || e.shiftKey) return
  e.preventDefault(); history.pushState(null, '', a.getAttribute('href')); page(route)
})
addEventListener('popstate', () => { if (location.search !== at) page(route) }) // closing a player's window changes nothing here
await page(route)
