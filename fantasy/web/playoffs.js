import { $, core, main, load, page, state, player, teamOptions, tag, inMenu, esc, select, table, tabbed, onTabs, list, signed } from './site.js'

const D = await load('playoffs').catch(() => null), keep = { games: {}, nba: {} }, f = { team: null, hurt: [0, 0, 0] }
let pane = 'games'
const STATS = ['PTS', 'REB', 'AST', 'STL', 'BLK', '3PM', 'TO'], BOOST = { PTS: .38, AST: .38, TO: .36, '3PM': .17 }
const sum = a => a.reduce((s, v) => s + v, 0), clip = (v, a, b) => Math.min(Math.max(v, a), b)

// who takes over an absent player's minutes: the same steps as TeamMinutes in fantasy/absence.py
const CAP = 38
function full(m) {
  m = m.map(v => clip(v, 0, CAP))
  for (let i = 0; i < 12; i++) {
    const gap = 240 - sum(m), want = m.map(v => v > 0 ? v ** .3 * (1 - v / (CAP + 4)) : 0), w = sum(want)
    if (Math.abs(gap) < .05 || w <= 0) break
    m = m.map((v, k) => clip(v + gap * want[k] / w, 0, CAP))
  }
  return m
}
function handOut(T, out) {
  const b = T.base, room = b.map(v => Math.max(CAP - v, 0)), want = b.map((v, i) => out[i] ? 0 : v * room[i] / CAP)
  let gain = b.map(() => 0)
  const give = (minutes, k) => { const s = sum(k); if (s > 0) gain = gain.map((g, i) => g + minutes * k[i] / s) }
  out.forEach((o, x) => { if (o && b[x] >= 1) give(b[x], want.map((w, i) => w * Math.exp(-.5 * Math.abs(T.pos[i] - T.pos[x])))) })
  give(240 - sum(b), want)
  for (let n = 0; n < 4; n++) {
    const over = gain.map((g, i) => Math.max(g - room[i], 0)), s = sum(over)
    if (s < .01) break
    gain = gain.map((g, i) => g - over[i])
    give(s, want.map((w, i) => gain[i] < room[i] - .01 ? w : 0))
  }
  return gain.map((g, i) => out[i] ? -b[i] : Math.max(g, -b[i]))
}
function minutes(T, out) {
  const extra = handOut(T, out)
  let m = T.base.map((v, i) => v + extra[i])
  const missing = T.gone.map(row => Math.max(sum(row.map((g, i) => g * T.base[i])), 1e-9))
  out.forEach((o, x) => {
    if (!o || T.base[x] < 8) return
    const share = T.gone.map((row, g) => row[x] ? T.base[x] / missing[g] : 0)
    m = m.map((v, i) => { let a = 0, b = 0; share.forEach((s, g) => { if (T.on[g][i]) { a += s * T.rest[g][i]; b += s } }); return v + a / (b + 4) })
  })
  return full(m.map((v, i) => out[i] ? 0 : clip(v, 0, CAP)))
}
function rotation(T, out, extra) {
  const bench = T.base.map((_, i) => i).filter(i => !out[i]).sort((a, b) => T.base[b] - T.base[a]).slice(T.size + extra)
  return out.map((o, i) => o || bench.includes(i))
}
export function without(T, hurt) {
  const after = T.ids.map(p => hurt.includes(p)), n = hurt.length, size = Math.max(n, 1)
  const load = T.base.map((b, i) => b * (T.rate[i][7] + .44 * T.rate[i][8] + T.rate[i][6])), all = sum(load)
  const [was, now] = [[T.ids.map(() => false), size], [after, size - n]].map(([out, extra]) => {
    const m = minutes(T, rotation(T, out, extra)), gone = sum(load.filter((_, i) => out[i])) / all
    return m.map((v, i) => [v, ...STATS.map((s, k) => v * T.rate[i][k] * (1 + (BOOST[s] ?? 0) * gone))])
  })
  return T.ids.map((id, i) => ({ id, now: now[i], gain: now[i].map((v, k) => v - was[i][k]) })).filter((r, i) => !after[i] && r.now[0] >= 1)
}
export const usual = T => minutes(T, rotation(T, T.ids.map(() => false), 1))

const cols = () => [['total', 'All weeks'], ...D.weeks.map(([w, d]) => ['w' + w, 'Week ' + w, d])]
const cells = games => Object.fromEntries(cols().map(([k], i) => { const line = i ? .5 : Math.max(.5, D.spread), v = games[i]; return [k, [v, v, '', v >= D.usual[i] + line ? 'hi' : v <= D.usual[i] - line ? 'lo' : '']] }))
const WORDS = ['Most games first', 'Fewest games first']

function games() {
  const all = f.team === 'all', free = f.team === 'fa'
  const squad = D.players.map(player).filter(p => all || (free ? !p.owner : p.owner === +f.team)).sort((a, b) => (D.rank[a.id] ?? 1e6) - (D.rank[b.id] ?? 1e6))
  $('#rounds').innerHTML = `<div class="rnd">${D.rounds.map(([name, dates, weeks]) => `<div><strong>${esc(name)}</strong><span>${dates}</span><span>${weeks.length < 3 ? weeks.map(w => 'Week ' + w).join(' and ') : `Week ${weeks[0]} to Week ${weeks.at(-1)}`}</span>${
    all || free ? '' : `<b>${sum(squad.map(p => sum(weeks.map(w => D.games[p.nba][D.weeks.findIndex(x => x[0] === w) + 1]))))} games</b>`}</div>`).join('')}</div>`
  table($('#games'), { keep: keep.games, words: WORDS, cols: cols(), label: 'Games in each playoff week', limit: 100, rows: squad.map(p => ({ id: p.id, nba: p.nba, name: p.name, me: (all || free) && p.owner === state.me,
    sub: tag(p), c: cells(D.games[p.nba]) })) })
  $('#count').textContent = `${squad.length} players. With the same number of games, the better player this season comes first. Blue: more games than most NBA teams have that week. Orange: fewer. A hurt player’s games are counted too.`
}

function hurt() {
  const T = D.minutes[f.nba], u = usual(T), roster = T.ids.map((id, i) => [id, u[i]]).filter(r => r[1] >= 8).sort((a, b) => b[1] - a[1]).map(r => player(r[0]))
  $('#hurt').innerHTML = select('NBA team', Object.keys(D.minutes).sort((a, b) => core.nba[a][0].localeCompare(core.nba[b][0])).map(t => [t, core.nba[t][0]]), f.nba, 'nba') +
    f.hurt.map((h, i) => select(`Hurt player ${i + 1}`, [[0, 'Nobody'], ...roster.filter(p => p.id === h || !f.hurt.includes(p.id)).map(p => [p.id, inMenu(p)])], h, 'h' + i)).join('')
  $('#nba').onchange = e => { f.nba = e.target.value; f.hurt = [0, 0, 0]; hurt() }
  f.hurt.forEach((_, i) => { $('#h' + i).onchange = e => { f.hurt[i] = +e.target.value; hurt() } })
  const out = f.hurt.filter(Boolean), rows = without(T, out), k = out.length ? 'gain' : 'now'
  rows.sort((a, b) => b[k][0] - a[k][0])
  const names = out.map(p => player(p).name), mean = STATS.map((_, i) => sum(rows.map(r => r.now[i + 1])) / rows.length), gp = Object.fromEntries(rows.map(r => [r.id, D.games[f.nba][0]]))
  $('#say').innerHTML = out.length ? `Without ${list(names.map(n => `<b>${esc(n)}</b>`))}, ${sum(rows.map(r => r.gain[0])).toFixed(0)} minutes mostly go to ${list(rows.slice(0, 3).map(r => `<b>${esc(player(r.id).name)}</b> (${signed(r.gain[0], 0)})`))}.`
    : `The ${core.nba[f.nba][0]} with everyone fit. Pick a hurt player to see who gets the minutes.`
  const cell = (r, i) => { const v = r.now[i], d = r.gain[i], line = i ? .05 * Math.max(mean[i - 1], 1) : 1.5
    return out.length ? [d, v.toFixed(1), signed(d), d >= line && STATS[i - 1] !== 'TO' ? 'hi' : d <= -line ? 'lo' : ''] : [v, v.toFixed(1)] }
  table($('#mates'), { keep: {}, menu: false, first: out.length ? 'Teammate' : 'Player', label: 'Teammates', cols: [['MIN', 'Minutes'], ...STATS.map(s => [s, s]), ['total', 'Playoff games']],
    rows: rows.map(r => { const p = player(r.id); return { id: r.id, nba: p.nba, name: p.name, me: p.owner === state.me, sub: tag(p), c: { MIN: cell(r, 0), ...Object.fromEntries(STATS.map((s, i) => [s, cell(r, i + 1)])), total: [gp[r.id], gp[r.id]] } } }) })
  $('#mates-note').textContent = (out.length ? 'The big number is what to expect per game without them, the small one the change. ' : '') + 'An estimate for when everyone else is fit, from who played the minutes in this season’s games. Coaches can always decide differently.'
}

await page(async () => {
  if (!D) { main.innerHTML = '<h1>Playoffs</h1><p>This page needs a league with playoffs.</p>'; return }
  f.team = state.me
  const first = D.players.map(player).filter(p => p.owner === state.me).sort((a, b) => (D.rank[a.id] ?? 1e6) - (D.rank[b.id] ?? 1e6))[0]
  f.nba = D.minutes[first?.nba] ? first.nba : Object.keys(D.minutes)[0]; f.hurt = [0, 0, 0]
  const mine = teamOptions()
  const panes = {
    games: ['Players', `<div class="ctl small">${select('Team', [mine[0], ['all', 'All players'], ['fa', 'Free agents'], ...mine.slice(1)], f.team, 'team')}</div><div id="rounds"></div><div id="games"></div><p class="note" id="count"></p>`],
    nba: ['NBA teams', '<div id="teams"></div>'],
    hurt: ['If a player gets hurt', '<div class="ctl small" id="hurt"></div><p id="say"></p><div id="mates"></div><p class="note" id="mates-note"></p>'],
  }
  main.innerHTML = `<h1>Playoffs</h1><p>How many games each player has in <b>${esc(core.league)}</b>’s playoffs, ${D.from} to ${D.to}.</p>
    ${tabbed(panes, pane, 'Parts of this page')}`
  onTabs(v => { pane = v })
  $('#team').onchange = e => { f.team = e.target.value; games() }
  games()
  table($('#teams'), { keep: keep.nba, words: WORDS, first: 'NBA team', cols: cols(), label: 'NBA teams’ games in each playoff week', rows: Object.keys(D.games).map(t => ({ logo: t, name: core.nba[t][0], sub: t, c: cells(D.games[t]) })) })
  hurt()
})
