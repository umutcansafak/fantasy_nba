import { $, core, main, load, page, state, teams, teamName, teamOptions, player, photo, color, face, tag, short, inMenu, esc, select, list, pct, table, signed, pills, onPills, tabbed, onTabs } from './site.js'
import board from './trade_board.js'
import { model } from './trade_model.js'
import { openPlayer } from './player_card.js'
import { weights, even, total, heads, tone } from './contributions.js'

const D = await load('trades'), season = await load('season').catch(() => ({ season: [], weeks: {} })), // nothing to load before the first games
   glance = await load('impact'), impact = new Map(Object.values(glance.players).flat().map(r => [r[0], r])), M = D.weeks.length ? model(D) : null
const f = { fair: 50, sort: 'me', size: { 1: true, 2: true, 3: true }, both: true, hurt: false, goal: [], from: '', partner: null, give: [], get: [] }
const SORTS = { me: r => r[3], mutual: r => Math.min(r[3], r[4]), fair: r => r[5] }
const points = v => { const n = Math.round(v * 100); return [n > 0 ? '+' + n : String(n), n > 0 ? 'up' : n < 0 ? 'down' : ''] }
const cards = t => [...D.roster[t]].sort((a, b) => D.players[b].val - D.players[a].val).map(id => { const p = player(id), x = D.players[id]
  return { id, name: p.name, color: color(p.nba), photo: photo(id), line: `${p.nba}, ${x.line}`, health: p.health === 'Healthy' ? '' : short(p.health), tone: core.health[p.health], games: x.games } })

const PLAYERS_NOTE = 'Tap × to take a player out, then add someone else. Blue helps, orange hurts. 0 is an average top-200 player, and turnovers are flipped so a high number means few. Small numbers: the average per game. Win chance: how much your chance to win a week would drop if this player’s spot stayed empty. Tap a heading to sort.'
const nth = n => n + (n % 100 > 10 && n % 100 < 14 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] ?? 'th')
let pane = 'trade', openPane
const keep = {}, league = { on: false, week: 'season', keep: {} }
const move = (a, b) => a === b ? nth(a) : `${nth(a)} → <b class="${b < a ? 'up' : 'down'}">${nth(b)}</b>`
const amount = (c, v) => c.endsWith('%') ? (100 * v).toFixed(1) + '%' : v.toFixed(c === 'PTS' ? 0 : 1)

/** Teams at a glance: every team's players added up over the season, or the league table of a week, with the trade counted in. */
function teamsView(x, e) {
  const me = state.me, n = teams.size, live = season.live && season.weeks[season.live], w = league.week
  const third = p => p <= n / 3 ? 'hi' : p > n * 2 / 3 ? 'lo' : '', row = (t, sub, c) => { const team = teams.get(t); return { star: team.star, team: t, nba: team.nba, name: team.name, me: t === me, sub, c } }
  $('#squad-pick').innerHTML = select('Show', [['season', 'This season'], ...(live ? [['live', `Week ${season.live}, so far`]] : []), ...D.weeks.map(k => { const [a, b] = x.week(k).map(s => nth(s[me].place))
    return [k, `Week ${k}${k > D.regular ? ', playoffs' : ''}: ${a === b ? a : `${a} → ${b}`}`] })], w, 'league-week')
  $('#league-week').onchange = ev => { league.week = ev.target.value; teamsView(x, e) }
  const withIt = e ? ' with this trade' : ''
  let was, is, rows, about
  if (w === 'season') {
    const z = id => impact.get(id)?.[4] ?? [], change = Object.fromEntries([...teams.keys()].map(t => [t, core.cats.map(() => 0)]))
    const shift = (t, id, k) => core.cats.forEach((_, i) => { change[t][i] += k * (z(id)[i] ?? 0) })
    if (e) {
      for (const id of f.give) { shift(me, id, -1); shift(f.partner, id, 1) }
      for (const id of f.get) { shift(me, id, 1); shift(f.partner, id, -1) }
      for (const [t, what, id] of e.moves) shift(t, id, what === 'adds' ? 1 : -1)
    }
    const list = glance.teams.map(([t, ...v]) => [t, v, v.map((y, i) => y + change[t][i])]), place = (all, v) => 1 + all.filter(y => +y.toFixed(2) > +v.toFixed(2)).length
    const old = list.map(l => total(l[1], even)), sums = list.map(l => total(l[2], even)), k = list.findIndex(l => l[0] === me)
    was = place(old, old[k]); is = place(sums, sums[k])
    rows = list.map(([t, , v], i) => { const a = place(old, old[i]), b = place(sums, sums[i])
      return row(t, a === b ? '' : `was ${a} of ${n}`, { total: [sums[i], signed(sums[i]), `${b} of ${n}`, third(b)], ...Object.fromEntries(core.cats.map((c, j) => { const q = place(list.map(l => l[2][j]), v[j]); return [c, [v[j], signed(v[j]), `${q} of ${n}`, third(q)]] })) }) })
    about = `Each team’s players added up${withIt}, this season per game.`
  } else {
    const past = w === 'live', [now, then] = past ? [] : x.week(+w)
    const list = past ? live.rows.map(([t, avg, place, ...v]) => [t, avg, place, v, '']) : [...teams.keys()].map(t => [t, then[t].avg, then[t].place, core.cats.map(c => [amount(c, then[t].cats[c][0]), then[t].cats[c][1]]),
      now[t].place === then[t].place ? '' : `was ${nth(now[t].place)}`])
    is = list.find(l => l[0] === me)[2]; was = past ? is : now[me].place
    rows = list.map(([t, avg, place, v, sub]) => row(t, sub, { total: [past ? avg : -avg, past ? String(avg) : avg.toFixed(1), nth(place), third(place)], ...Object.fromEntries(core.cats.map((c, i) => [c, [-v[i][1], v[i][0], nth(v[i][1]), third(v[i][1])]])) }))
    about = past ? 'What every team did so far. Total is how many of the other teams these numbers would beat, by winning more categories than they lose.' : `Forecast for week ${w}${withIt}. Total is the average place over the nine categories.`
  }
  $('#squad-note').innerHTML = `<b>You: ${move(was, is)}.</b> ${about} Blue is the top third of the league, orange the bottom third.`
  table($('#squad'), { keep: league.keep, menu: false, first: 'Team', label: 'Teams at a glance', cols: heads(even), rows })
}

/** What the trade changes: the win chance, my place in the league, the nine categories, and the roster I'd have. */
function effect() {
  const { give, get, partner } = f, on = give.length + get.length > 0, me = state.me
  const e = on ? M.trade(me, partner, give, get) : null, x = M.afterTrade(me, on ? partner : null, give, get), now = x.now[me], then = x.then[me]
  const arrow = (a, b, better) => a === b ? `${a}` : `${a} → <b class="${better ? 'up' : 'down'}">${b}</b>`
  const a = e ? e.me[0].chance : M.outlook(me).chance, b = e ? e.me[1].chance : a
  const regular = e ? e.me[0].weeks.filter(w => !w.playoff).length : 0, wins = o => o.weeks.reduce((s, w) => s + (w.playoff ? 0 : w.p), 0)
  const rows = D.show.map(c => {
    const [v, r] = now.cats[c], [w, q] = then.cats[c], step = c.endsWith('%') ? 100 * (w - v) : w - v, text = Math.abs(step).toFixed(c === 'PTS' ? 0 : 1), same = +text === 0
    return `<tr><th scope="row">${c}</th><td>${amount(c, v)}</td>${on ? `<td>${amount(c, w)}</td><td class="${same ? '' : (step > 0) === (c !== 'TO') ? 'up' : 'down'}">${same ? '0' : (step > 0 ? '+' : '−') + text}</td>` : ''}<td>${on ? arrow(nth(r), nth(q), q < r) : nth(r)}</td></tr>`
  }).join('')
  $('#effect').innerHTML = `<div class="sum"><div><b>${on ? arrow(pct(a), pct(b), b > a) : pct(a)}</b>Chance to win a week</div><div><b>${on ? arrow(nth(now.place), nth(then.place), then.place < now.place) : nth(now.place)}</b>League place by forecast</div></div>
    <div class="lt fit"><table><thead><tr><th scope="col">A week</th><th scope="col">Now</th>${on ? '<th scope="col">After</th><th scope="col">Change</th>' : ''}<th scope="col">Place</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${on ? `${regular ? `<p>You’d win ${wins(e.me[1]).toFixed(1)} of the ${regular} regular weeks left instead of ${wins(e.me[0]).toFixed(1)}.</p>` : ''}
    <div class="sg">${e.moves.map(([t, what, id]) => `<button type="button" class="p" data-player="${id}">${face(id, player(id).nba)}<span>${esc(`${teamName(t)} ${what} ${player(id).name} to keep the roster size.`)}</span></button>`).join('')}</div>
    ${give.length && get.length ? `<p><b>${esc(teamName(partner))}:</b> ${points(e.theirGain)[0]}% win chance, place ${arrow(nth(x.now[partner].place), nth(x.then[partner].place), x.then[partner].place < x.now[partner].place)}. <b>Fairness:</b> ${e.fairness.toFixed(0)} of 100.</p>` : ''}<button type="button" class="btn" id="clear">Clear</button>` : '<p class="note">Put players in the trade to see what changes.</p>'}`
  if (on) $('#clear').onclick = () => { f.give = []; f.get = []; draw() }

  const old = D.roster[me], gone = old.filter(p => !(p in x.adds) && D.players[p])
  const line = (id, left) => {
    const p = player(id), [, , , , z = [], raw = []] = impact.get(id) ?? [], adds = x.adds[id], fresh = !old.includes(id), t = z.length ? total(z, weights) : null
    // who leaves stays at the bottom, whatever the table is sorted by
    const cell = (v, ...rest) => [left ? null : v ?? null, ...rest]
    const label = left ? `Keep ${p.name}` : fresh ? `Leave ${p.name} out of the trade` : `Take ${p.name} out of your team`
    const act = fresh && !get.includes(id) || left && !give.includes(id) ? '' : `<button type="button" class="act" data-swap="${id}" title="${esc(label)}" aria-label="${esc(label)}">${left ? '↺' : '×'}</button>`
    return { id, act, nba: p.nba, name: p.name, cls: left ? 'gone' : fresh ? 'me' : '', sub: `${tag(p)}${left ? ', leaves' : fresh ? ', <b class="up">new</b>' : ''}`,
      c: { adds: cell(adds, left ? '–' : points(adds)[0] + '%'), total: cell(t, signed(t), '', tone(t, 1)),
        ...Object.fromEntries(core.cats.map((c, i) => [c, cell(z[i], signed(z[i]), raw[i] == null ? '' : c.endsWith('%') ? (100 * raw[i]).toFixed(1) + '%' : raw[i].toFixed(1), tone(z[i], .5))])) } }
  }
  const after = on ? ' after the trade' : ''
  $('#squad-title').innerHTML = (league.on ? 'Teams at a glance' : 'Player contributions') + after + (on ? ` <small>${arrow(pct(a), pct(b), b > a)} chance to win a week</small>` : '')
  for (const b of $('#squad-view').children) b.setAttribute('aria-pressed', String((b.dataset.v === 'teams') === league.on))
  onPills($('#squad-view'), v => { league.on = v === 'teams'; effect() })
  if (league.on) { teamsView(x, e); return }
  $('#squad-note').textContent = PLAYERS_NOTE
  // once someone comes in, the trade is with that team
  $('#squad-pick').innerHTML = `<label class="f">Add a player<select id="add"><option value="">${get.length ? `From ${esc(teamName(partner))}` : 'From any team'}</option>${(get.length ? [partner] : [...teams.keys()].filter(t => t !== me)).map(t =>
    `<optgroup label="${esc(teamName(t))}">${cards(t).filter(p => !get.includes(p.id)).map(p => `<option value="${p.id}">${esc(p.name)}${p.health ? ` (${esc(p.health)})` : ''}</option>`).join('')}</optgroup>`).join('')}</select></label>`
  $('#add').onchange = e => { const id = +e.target.value; f.partner = [...teams.keys()].find(t => D.roster[t].includes(id)); f.get = [...f.get, id]; $('#partner').value = f.partner; draw() }
  table($('#squad'), { keep, menu: false, label: 'Player contributions', cols: [['adds', 'Win chance'], ...heads(weights)], rows: [...Object.keys(x.adds).map(id => line(+id)), ...gone.map(id => line(id, true))] })
}

function draw() {
  $('#board').innerHTML = '<div class="wrap"></div>'
  board({ data: { give: cards(state.me), get: cards(f.partner), offer: { give: f.give, get: f.get } }, parentElement: $('#board'), onInfo: openPlayer, setStateValue: (_, o) => { f.give = o.give; f.get = o.get; effect() } })
  effect()
}

/** What a suggested trade does for a team: the weak spots it fixes, then the categories I'd win more and less often. */
function summary(partner, give, get, team = state.me) {
  const e = M.trade(team, partner, give, get), [a, b] = e.me, my = team === state.me
  const moves = D.show.map(c => [c, Math.round(100 * (b.cats[c] - a.cats[c])), a.cats[c]]).filter(m => Math.abs(m[1]) >= 2).sort((x, y) => y[1] - x[1])
  const up = moves.filter(m => m[1] > 0), down = moves.filter(m => m[1] < 0).reverse(), weak = up.filter(m => m[2] < .45 && m[1] >= 3).slice(0, 3)
  const line = (label, list, tone) => list.length ? `<p><span>${label}</span>${list.map(([c, n]) => `<b class="${tone}">${c} ${n > 0 ? '+' : ''}${n}%</b>`).join('')}</p>` : ''
  return `<div class="why">${weak.length ? `<p>Helps where ${my ? 'you’re' : 'they’re'} weak: ${list(weak.map(([c, , p]) => `${c} (${pct(p)} now)`))}.</p>` : up.length ? `<p>Lifts ${my ? 'your' : 'their'} ${list(up.slice(0, 2).map(m => m[0]))} most.</p>` : ''}
    ${line(my ? 'You win more' : 'They win more', up, 'up')}${line(my ? 'You win less' : 'They win less', down, 'down')}${
    e.moves.filter(m => m[0] === team).map(([, what, id]) => `<p><span>${what === 'drops' ? 'Drops' : 'Picks up'} ${esc(player(id).name)} to keep the roster size.</span></p>`).join('')}</div>`
}

const people = ids => `<div>${ids.map(id => `<button type="button" class="p" data-player="${id}" title="See ${esc(player(id).name)}’s numbers">${face(id, player(id).nba)}<span>${esc(player(id).name)}<small>${tag(player(id))}</small></span></button>`).join('')}</div>`
/** Suggested trades as cards; my own can be loaded into the board. */
function show(el, found, team, none) {
  el.innerHTML = found.length || !none ? found.map((r, i) => { const [t, k] = points(r[3]); return `<div class="box"><div class="sg fx"><div class="swp">${people(r[1])}<b>⇄</b>${people(r[2])}</div><div class="foot"><b class="${k}">${t}% win chance</b><span>Other team ${points(r[4])[0]}%, fairness ${r[5].toFixed(0)}</span></div>${summary(r[0], r[1], r[2], team)}</div>${
    team === state.me ? `<button type="button" class="btn" data-i="${i}">Try it</button>` : ''}</div>` }).join('') : `<p class="off" style="grid-column:1/-1">${none}</p>`
  el.onclick = e => { const b = e.target.closest('[data-i]'); if (!b) return; const r = found[b.dataset.i]; f.partner = r[0]; f.give = [...r[1]]; f.get = [...r[2]]; $('#partner').value = f.partner; draw(); openPane('trade'); $('#build').scrollIntoView({ behavior: 'smooth' }) }
}

/** How much a suggestion lifts the categories I picked, in points of winning them; each has to go up. */
const lift = r => { const d = f.goal.map(c => r[6][D.show.indexOf(c)]); return d.every(v => v >= .01) ? d.reduce((a, b) => a + b, 0) : null }
async function ideas() {
  const all = await load(`ideas/${state.me}`), by = f.sort === 'goal' ? f.goal.length ? lift : SORTS.me : SORTS[f.sort]
  const found = all[f.hurt ? 1 : 0].filter(r => f.size[r[1].length] && r[5] >= f.fair && (!f.both || r[4] > 0) && (!f.from || r[0] === +f.from) && lift(r) != null).sort((a, b) => by(b) - by(a)).slice(0, 6)
  show($('#ideas'), found, state.me, f.goal.length ? `No trade that fits lifts ${list(f.goal)}${f.goal.length > 1 ? ' together' : ''}. Pick fewer categories or lower the minimum fairness.` : 'No trade fits these choices. Lower the minimum fairness or pick all teams.')
}

/** Who a team could get back for one to three of its players. */
const back = { team: null, send: [0, 0, 0], fair: 50, more: false, found: null, run: 0 }
async function returns() {
  const run = ++back.run, { team, send } = back, give = send.filter(Boolean), el = $('#back'), say = $('#back-say')
  const squad = [...D.roster[team]].filter(p => D.players[p]).sort((a, b) => D.players[b].val - D.players[a].val)
  $('#send').innerHTML = send.map((h, i) => select(`Send ${i + 1}`, [[0, i ? 'Nobody' : 'Pick a player'], ...squad.filter(p => p === h || !send.includes(p)).map(p => [p, inMenu(player(p))])], h, 'send' + i)).join('')
  send.forEach((_, i) => { $('#send' + i).onchange = e => { back.send[i] = +e.target.value; returns() } })
  el.innerHTML = ''; back.found = null; $('#back-more').hidden = true; $('#near-say').textContent = $('#near').innerHTML = ''
  if (!give.length) { say.textContent = 'Pick one to three players to send.'; return }
  say.textContent = 'Trying every trade…'
  const found = await M.returns(team, give, p => !player(p).health.startsWith('Out'), () => run !== back.run || !el.isConnected, x => { say.textContent = `Trying every trade… ${pct(x)}` })
  if (!found) return
  back.found = found
  back.more = false
  offers()
}

/** The trades found that help the team, best first. It never gives away much more than it gets; what the other team thinks of
 * it is up to the fairness. */
const offered = () => back.found.filter(r => r[3] >= .005 && r[6] >= .8 && r[4] >= -.15).sort((a, b) => b[3] - a[3])

/** The first `n` of a list, with at most two per team while there are others to show. */
function mix(list, n) {
  const some = list.filter((r, i) => list.slice(0, i).filter(x => x[0] === r[0]).length < 2)
  const out = new Set([...some, ...list].slice(0, some.length + n).filter((r, i, all) => all.indexOf(r) === i).slice(0, n))
  return list.filter(r => out.has(r))
}

function offers() {
  $('#back-fair').value = back.fair; $('#back-fv').textContent = back.fair
  if (!back.found) return
  const { team, send, fair } = back, all = offered(), fits = all.filter(r => r[5] >= fair), n = back.more ? 24 : 6
  const names = `<b>${list(send.filter(Boolean).map(p => esc(player(p).name)))}</b>`, who = team === state.me ? 'you' : esc(teamName(team)), risk = 'Some cost the other team, so they may say no.'
  // never an empty page: when few are this fair, the fairest of the others follow
  const rest = fits.length < 6 ? all.filter(r => r[5] < fair).sort((a, b) => b[5] - a[5]) : []
  $('#back-say').innerHTML = !all.length ? '' : `${fits.length || 'No'} ${fits.length === 1 ? 'trade' : 'trades'} for ${names} with a fairness of ${fair} or more${fits.length ? `, best for ${who} first. ${fits.some(r => r[4] < 0) ? risk : ''}` : '.'}`
  show($('#back'), mix(fits, n), team, all.length ? '' : `No trade for ${names} helps ${who} here. Try other players.`)
  $('#back-more').hidden = back.more || fits.length <= n
  $('#near-say').innerHTML = rest.length ? `Less fair, but good for ${who}. ${risk.replace('Some cost', 'Some may cost')} The fairest come first.` : ''
  if (rest.length) show($('#near'), mix(rest, 6), team, ''); else $('#near').innerHTML = ''
}

main.addEventListener('click', e => {
  const swap = e.target.closest('[data-swap]')
  if (swap) { const id = +swap.dataset.swap, side = D.roster[state.me].includes(id) ? 'give' : 'get'; f[side] = f[side].includes(id) ? f[side].filter(x => x !== id) : [...f[side], id]; draw() }
})
await page(async () => {
  if (!M) { main.innerHTML = '<h1>Trades</h1><p>The last week of the season has started, so a trade can’t change anything anymore.</p>'; return }
  if (f.partner === state.me || !f.partner) f.partner = [...teams.keys()].find(t => t !== state.me)
  f.give = []; f.get = []; f.from = ''
  const others = teamOptions().slice(1)
  const panes = {
    trade: ['Trade', `<div class="ctl">${select('Trade with', others, f.partner, 'partner')}</div>
    <div class="wide even"><div><div class="tb" id="board"></div><p class="note">Games: what each player has left from week ${D.weeks[0]} to the end of the playoffs (${D.end}). Tap a photo to see the player’s numbers.</p></div><section><h2 style="margin-top:0">What changes</h2><div id="effect"></div></section></div>`],
    squad: ['Player contributions', `<h2 id="squad-title"></h2><div class="ctl small">${pills([['players', 'Players'], ['teams', 'Teams']], 'players', 'squad-view', 'Show')}<span id="squad-pick"></span></div><p class="note" id="squad-note"></p><div id="squad"></div>`, 'Contributions'],
    ideas: ['Good for your team', `<p class="note">Each trade is tried in every week you have left, against your real opponents. The percentages show how much more or less often you’d win a week, and each category.</p><div class="ctl">${select('Sort by', [['me', 'Best for me'], ['mutual', 'Most mutual'], ['fair', 'Fairest'], ['goal', 'Picked categories']], f.sort, 'sort')}${select('Trade partner', [['', 'All teams'], ...others], '', 'from')}
    <label class="f">Minimum fairness <span id="fv">${f.fair}</span><input type="range" id="fair" min="0" max="100" step="5" value="${f.fair}"></label>
    ${[[1, '1-for-1'], [2, '2-for-2'], [3, '3-for-3']].map(([n, l]) => `<label class="c"><input type="checkbox" data-n="${n}"${f.size[n] ? ' checked' : ''}>${l}</label>`).join('')}
    <label class="c"><input type="checkbox" id="both"${f.both ? ' checked' : ''}>Only if it helps both teams</label><label class="c"><input type="checkbox" id="inj"${f.hurt ? ' checked' : ''}>Include injured players</label></div>
    <div class="ctl" id="goal" role="group" aria-label="Categories to improve"><b>I want more</b>${D.show.map(c => `<label class="c"><input type="checkbox" value="${c}"${f.goal.includes(c) ? ' checked' : ''}>${c === 'TO' ? 'Fewer TO' : c}</label>`).join('')}</div>
    <div class="cards" id="ideas"></div>`, 'For your team'],
    back: ['What could you get?', `<p class="note">Pick who to send, for any team. You see who could come back, one player for each one sent. Raise the fairness for trades the other team is more likely to take. Players who are out are left out.</p>
    <div class="ctl small">${select('Team', teamOptions(), state.me, 'back-team')}<span id="send"></span>
    <label class="f">Minimum fairness <span id="back-fv">${back.fair}</span><input type="range" id="back-fair" min="0" max="100" step="5" value="${back.fair}"></label></div><p id="back-say"></p><div class="cards" id="back"></div><button type="button" class="btn" id="back-more" style="margin-top:.75rem" hidden>Show more trades</button><p id="near-say"></p><div class="cards" id="near"></div>`, 'Get back'],
  }
  main.innerHTML = `<h1 id="build">Trades</h1>${tabbed(panes, pane, 'Parts of this page')}
    <details><summary>How this is worked out</summary><ul><li>Every week from week ${D.weeks[0]} is played out against the real opponent: who plays on which day, who fits in the daily lineup, and who is injured. This week isn’t counted, because a trade takes a day or two to go through.</li>
    <li>The forecast is pulled toward what each team really scored in the weeks already played.</li><li>Playoff opponents aren’t known yet, so those weeks use the average opponent. They count double.</li>
    <li>If a side gets more players than it gives, it drops its least useful one. If it gets fewer, it picks up the best free player.</li><li>“What could you get?” leaves out trades where the sender gets back less than 80% of what it sends, in value over the nine categories or in points, rebounds and assists.</li><li>League place compares what all 12 teams should do in a normal week from here on, over the nine categories. It isn’t the current standings.</li><li>These are estimates, so don’t read much into a difference of a point or two.</li></ul></details>`
  openPane = onTabs(v => { pane = v })
  $('#partner').onchange = e => { f.partner = +e.target.value; f.give = []; f.get = []; draw() }
  $('#sort').onchange = e => { f.sort = e.target.value; ideas() }
  $('#from').onchange = e => { f.from = e.target.value; ideas() }
  $('#fair').oninput = e => { f.fair = +e.target.value; $('#fv').textContent = f.fair; ideas() }
  for (const b of main.querySelectorAll('[data-n]')) b.onchange = () => { f.size[b.dataset.n] = b.checked; ideas() }
  $('#goal').onchange = () => { // the trades that lift the picked categories most come first
    const had = f.goal.length
    f.goal = [...$('#goal').querySelectorAll('input:checked')].map(x => x.value)
    if (!had !== !f.goal.length) $('#sort').value = f.sort = f.goal.length ? 'goal' : 'me'
    ideas()
  }
  $('#both').onchange = e => { f.both = e.target.checked; ideas() }
  $('#inj').onchange = e => { f.hurt = e.target.checked; ideas() }
  $('#back-team').onchange = e => { back.team = +e.target.value; back.send = [0, 0, 0]; returns() }
  $('#back-fair').oninput = e => { back.fair = +e.target.value; back.more = false; offers() }
  $('#back-more').onclick = () => { back.more = true; offers() }
  back.team = state.me; back.send = [0, 0, 0]
  draw(); returns(); await ideas()
})
