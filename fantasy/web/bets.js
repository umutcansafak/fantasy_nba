// The Bets box of one NBA game: tap an option to see its forecast. Lines can be moved to match a bookmaker's.
import { $, core, esc, player, tag, pills, onPills, table, pct } from './site.js'

const phi = z => { // normal distribution, Abramowitz and Stegun 26.2.17
  const t = 1 / (1 + .2316419 * Math.abs(z)), d = .3989422804 * Math.exp(-z * z / 2)
  const p = d * t * (.31938153 + t * (-.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))))
  return z > 0 ? 1 - p : p
}
const above = (line, mean, sd) => 1 - phi((line - mean) / sd)
const ahead = (line, mean, sd) => above(Math.abs(line) === .5 ? 0 : line, mean, sd) // a whole game's margin: it never ends level
const sign = v => (v > 0 ? '+' : '−') + Math.abs(v)
const QS = ['q1', 'q2', 'q3', 'q4'], keep = { by: 'PTS', high: true }
let tab = 'total' // stays the same from game to game

/** g: the game's line in betting.json; d: its details; tools: odds(p), over(stat, mean, line) and the category order. */
export function bets(el, g, d, { odds, over, CATS }) {
  const [, , , a, h, , , win, realA, realH] = g, { parts, double, most, fewest } = d.bets, lines = {}
  // real [home margin, points of both teams] of each part, once it has been played
  const real = {}
  if (realH != null) real.game = [realH - realA, realH + realA]
  if (d.quarters) {
    const [qa, qh] = d.quarters, of = ix => { const s = q => ix.reduce((t, i) => t + q[i], 0); return [s(qh) - s(qa), s(qh) + s(qa)] }
    Object.assign(real, { h1: of([0, 1]) }, Object.fromEntries(QS.map((q, i) => [q, of([i])])))
  }
  const split = (home, [m, t]) => (t + (home ? m : -m)) / 2
  const team = (part, home) => [split(home, parts[part]), Math.hypot(parts[part][2], parts[part][3]) / 2]
  const realTeam = (part, home) => real[part] && split(home, real[part])

  // options: [name, chance, did it happen (undefined: not known)]
  const row = (name, note, options, key) => {
    const best = Math.max(...options.map(o => o[1])), top = options.length === 2 && best < .52 ? null : best // no favourite in a coin flip
    return `<div class="bet"><div><strong>${esc(name)}</strong><small>${esc(note)}</small></div>${key ? `<div class="step"><button type="button" class="btn" data-line="${key}" data-by="-1" aria-label="${esc(name)}: lower the line">−</button><button type="button" class="btn" data-line="${key}" data-by="1" aria-label="${esc(name)}: raise the line">+</button></div>` : ''}
      <div class="opts">${options.map(([n, p, hit]) => `<div class="${p === top ? 'top' : ''}${hit ? ' hit' : ''}"><span>${esc(n)}${hit ? ' ✓' : ''}</span><b>${pct(p)}</b><small>${odds(p)}</small></div>`).join('')}</div></div>`
  }
  const overUnder = (name, key, mean, sd, got) => {
    const line = lines[key] ??= Math.floor(mean) + .5, o = above(line, mean, sd)
    return row(name, `Forecast ${mean.toFixed(0)}, usually ${Math.round(mean - 1.28 * sd)} to ${Math.round(mean + 1.28 * sd)}${got == null ? '' : `. Real: ${got}`}`,
      [[`Over ${line}`, o, got == null ? undefined : got > line], [`Under ${line}`, 1 - o, got == null ? undefined : got < line]], key)
  }
  const points = part => overUnder('Both teams', part + '-t', parts[part][1], parts[part][3], real[part]?.[1])
  const of = (part, home) => overUnder(core.nba[home ? h : a][0], part + (home ? '-h' : '-a'), ...team(part, home), realTeam(part, home))
  const handicap = part => {
    const [m, , sd] = parts[part], key = part + '-m', x = lines[key] ??= Math.floor(m) + .5, o = (part === 'game' ? ahead : above)(x, m, sd), got = real[part]?.[0]
    return row('Handicap', `${m >= 0 ? h : a} ahead by ${Math.abs(m).toFixed(1)}. −4.5 means a win by 5 or more; +4.5 also wins with a loss by up to 4`,
      [[`${a} ${sign(x)}`, 1 - o, got == null ? undefined : got < x], [`${h} ${sign(-x)}`, o, got == null ? undefined : got > x]], key)
  }
  const three = part => { // quarters and halves can end level
    const [m, , sd] = parts[part], ph = above(.5, m, sd), pa = 1 - above(-.5, m, sd), got = real[part]?.[0]
    return [[a, pa, got == null ? undefined : got < 0], ['Level', 1 - ph - pa, got === 0 || undefined], [h, ph, got == null ? undefined : got > 0]]
  }

  const total = () => {
    const [, T, , ST] = parts.game, mid = 10 * Math.floor(T / 10), cut = [mid - 10, mid, mid + 10, mid + 20], got = real.game?.[1]
    const bands = [[0, cut[0] - 1], ...cut.slice(0, 3).map(c => [c, c + 9]), [cut[3], 999]]
    return points('game') + of('game', false) + of('game', true) + row('Total points range', 'Both teams together, overtime counts', bands.map(([lo, hi]) =>
      [!lo ? `Under ${hi + 1}` : hi > 900 ? `${lo}+` : `${lo}–${hi}`, (lo ? above(lo - .5, T, ST) : 1) - (hi > 900 ? 0 : above(hi + .5, T, ST)), got == null ? undefined : got >= lo && got <= hi]))
  }
  /** One team: its points, then what each regular should do, with the highest number he reaches in 7 of 10 games. */
  const side = home => {
    const t = home ? h : a, stats = [['PTS', 'Points'], ['AST', 'Assists'], ['REB', 'Rebounds'], ['3PM', '3-pointers']]
    $('#bet-list', el).innerHTML = of('game', home) + '<div id="bet-players"></div><p class="note">The big number is the forecast if he plays. The small one is what he reaches in at least 7 of 10 games, with its chance.</p>'
    table($('#bet-players', el), { keep, menu: false, label: 'Forecast by player', cols: stats, rows: d.players.filter(r => r[1] === t && r[2] >= 40 && r[3] >= 18).map(r => {
      const p = player(r[0]), done = d.real?.find(x => x[0] === r[0])
      return { id: r[0], nba: t, name: p.name, sub: tag(d.real ? { ...p, health: 'Healthy' } : p, t) + (d.real && !done ? ', did not play' : ''), c: Object.fromEntries(stats.map(([s]) => {
        const i = 4 + CATS.indexOf(s), m = r[i]; let k = 0
        while (over(s, m, k) >= .7) k++ // over(k) is the chance of k + 1 or more
        return [s, [m, m.toFixed(1), done ? `real ${done[i]}` : k ? `${k}+ ${pct(over(s, m, k - 1))}` : '', done && k ? done[i] >= k ? 'hi' : 'lo' : '']]
      })) }
    }) })
  }
  const quarters = () => {
    const cols = [...QS, 'h1', 'game'], cell = (p, v, got) => `<td${p === 'game' ? ' class="on"' : ''}><span>${v}${got == null ? '' : `<small>real ${got}</small>`}</span></td>`
    const line = (name, v, got) => `<tr><th scope="row">${name}</th>${cols.map(p => cell(p, v(p), got(p))).join('')}</tr>`
    const q = QS.map(k => real[k]), rank = (name, ps, f) => {
      const t = q[0] && q.map(x => x[1]), v = t && f(...t), i = !t ? -1 : t.filter(x => x === v).length > 1 ? 4 : t.indexOf(v)
      return row(name, 'Both teams together', ps.map((p, j) => [j < 4 ? `Quarter ${j + 1}` : 'Tied', p, i < 0 ? undefined : i === j]))
    }
    return `<div class="lt qt" tabindex="0" role="region" aria-label="Points by quarter"><table><thead><tr><th scope="col">Points</th>${['Q1', 'Q2', 'Q3', 'Q4', 'Half', 'Final'].map(x => `<th scope="col">${x}</th>`).join('')}</tr></thead><tbody>
      ${line(a, p => team(p, false)[0].toFixed(0), p => realTeam(p, false))}${line(h, p => team(p, true)[0].toFixed(0), p => realTeam(p, true))}${line('Both', p => parts[p][1].toFixed(0), p => real[p]?.[1])}</tbody></table></div>
      <p class="note">Final also counts overtime, so it can be a little more than the four quarters.</p>
      ${QS.map((p, i) => row(`Quarter ${i + 1} winner`, 'A quarter can end level', three(p))).join('')}${rank('Highest-scoring quarter', most, Math.max)}${rank('Lowest-scoring quarter', fewest, Math.min)}
      <p class="note">Single quarters are hard to call: this season the stronger team won only 52 to 58% of them.</p>`
  }
  const half = () => {
    const word = { H: h, A: a, D: 'Level' }, s = v => v > 0 ? 'H' : v < 0 ? 'A' : 'D'
    return row('First half winner', 'Half time can be level', three('h1')) + handicap('h1') + points('h1') + of('h1', false) + of('h1', true) +
      row('Half time / full time', 'Who leads at half time, then who wins', Object.entries(double).map(([k, p]) => [`${word[k[0]]} / ${word[k[1]]}`, p, real.h1 && real.game ? k === s(real.h1[0]) + s(real.game[0]) : undefined]))
  }
  const winner = () => {
    const [M, , SM] = parts.game, got = real.game?.[0]
    const by = (lo, hi) => [[a, -1], [h, 1]].map(([t, s]) => [`${t} by ${lo}${hi > 99 ? '+' : `–${hi}`}`,
      s > 0 ? ahead(lo - .5, M, SM) - (hi > 99 ? 0 : ahead(hi + .5, M, SM)) : (hi > 99 ? 1 : ahead(-hi - .5, M, SM)) - ahead(-lo + .5, M, SM), got == null ? undefined : s * got >= lo && s * got <= hi])
    return row('Winner', 'Overtime counts', [[a, 1 - win, got == null ? undefined : got < 0], [h, win, got == null ? undefined : got > 0]]) + handicap('game') +
      row('Winning margin', 'Which team wins, and by how many points', [...by(1, 5), ...by(6, 10), ...by(11, 999)])
  }

  const tabs = { total: ['Total points', total], away: [core.nba[a][0], () => side(false)], home: [core.nba[h][0], () => side(true)], quarters: ['Quarters', quarters], half: ['First half', half], winner: ['Winner', winner] }
  const met = (d.met ?? []).map(([date, x, sx, y, sy]) => `<li>${esc(date)}: ${x} ${sx}, <b>${y} ${sy}</b> at ${y}</li>`).join('')
  el.innerHTML = `<div class="ctl">${pills(Object.entries(tabs).map(([k, v]) => [k, v[0]]), tab, 'bet-tab', 'Bets')}</div><div id="bet-list"></div>
    <details><summary>What these numbers count</summary><ul>
      <li><b>Counted:</b> who is hurt and how likely each player is to play, tiredness (games in the last six days, back-to-backs, days of rest), every player’s minutes and form so far, what the opponent gives up, and home court.</li>
      <li><b>Earlier meetings:</b> this season’s count like any other result. Giving them extra weight did not clearly help in a test on two seasons.</li>
      <li><b>Coaches:</b> only through what they have done so far: who plays, how long, and how much the team scores and gives up. Tactics for one game can’t be known before it.</li>
      <li><b>Weather:</b> not used. The games are indoors.</li></ul>
      ${met ? `<b>Last meetings</b><ul>${met}</ul>` : ''}</details>`
  const draw = () => { const html = tabs[tab][1](); if (html) $('#bet-list', el).innerHTML = html }
  onPills($('#bet-tab', el), v => { tab = v; draw() })
  $('#bet-list', el).addEventListener('click', e => {
    const b = e.target.closest('[data-line]')
    if (!b) return
    lines[b.dataset.line] += +b.dataset.by
    draw()
    $(`[data-line="${b.dataset.line}"][data-by="${b.dataset.by}"]`, el).focus()
  })
  draw()
}
