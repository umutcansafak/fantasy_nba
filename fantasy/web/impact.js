import { $, core, main, load, page, state, teams, teamName, teamOptions, player, inMenu, select, table, tabbed, onTabs, signed, list, pct } from './site.js'
import { fitModel } from './fit_model.js'
import { weights, saveWeights, even, total, heads, tone, who, contributions } from './contributions.js'

const D = await load('impact'), F = await load('fit'), keep = { teams: {}, fit: {}, list: {} }, f = {}
let pane = 'teams'

function glance() {
  const n = D.teams.length, sums = D.teams.map(([, ...z]) => total(z, even))
  const place = (a, v) => a.filter(x => x > v).length + 1, t3 = p => p <= n / 3 ? 'hi' : p > 2 * n / 3 ? 'lo' : ''
  table($('#teams'), { keep: keep.teams, first: 'Team', label: 'Teams at a glance', cols: heads(even), rows: D.teams.map(([t, ...z], k) => {
    const x = teams.get(t), p = place(sums, sums[k])
    return { star: x.star, team: t, nba: x.nba, name: x.name, me: t === state.me, sub: t === state.me ? `${signed(total(z, weights))} with your weights` : '', c: { total: [sums[k], signed(sums[k]), `${p} of ${n}`, t3(p)],
      ...Object.fromEntries(core.cats.map((c, i) => { const q = place(D.teams.map(r => r[i + 1]), z[i]); return [c, [z[i], signed(z[i]), `${q} of ${n}`, t3(q)]] })) } }
  }) })
}

function fit() {
  const team = f.to, M = fitModel(F, team), w = team === state.me ? weights : even
  const value = Object.fromEntries(D.players[team].map(([id, gp, , , z]) => [id, gp ? total(z, w) : null]))
  const order = [...F.roster[team]].sort((a, b) => (value[a] ?? -1e9) - (value[b] ?? -1e9)), least = order.find(p => value[p] != null) ?? order[0]
  if (!f.out[0]) f.out = [least, 0, 0]
  $('#drop-box').innerHTML = f.out.map((h, i) => select(`In place of ${i + 1}`, [...(i ? [[0, 'Nobody']] : []), ...order.filter(p => p === h || !f.out.includes(p)).map(p =>
    [p, inMenu(player(p)) + (p === least ? ' (lowest total)' : '')])], h, 'drop' + i)).join('')
  f.out.forEach((_, i) => { $('#drop' + i).onchange = e => { f.out[i] = +e.target.value; fit() } })
  const out = f.out.filter(Boolean), free = D.players.fa.map(r => r[0]).filter(id => F.players[id]), extra = M.fillers(out, out.length > 1 ? free : [], out.length, z => total(z, w))
  const others = id => extra.filter(p => p !== id).slice(0, out.length - 1)
  const pool = f.from === 'all' ? Object.keys(D.players).filter(t => t !== String(team)).flatMap(t => D.players[t].map(r => r[0])) : D.players[f.from].map(r => r[0])
  const rows = pool.filter(id => F.players[id]).map(id => {
    const z = M.swap(out, [id, ...others(id)]), t = total(z, w), x = who(id), owner = player(id).owner
    return { ...x, me: owner === state.me,
      c: { total: [t, signed(t, 2), 'wins a week', tone(t, .05)], ...Object.fromEntries(core.cats.map((c, i) => [c, [z[i], signed(100 * z[i], 0, '%'), '', tone(z[i], .02)]])) } }
  })
  table($('#fit'), { keep: keep.fit, label: 'If they played for another team', cols: heads(w, 'Overall'), rows, limit: 40 })
  const name = id => player(id).name
  $('#fit-note').textContent = (out.length > 1 ? `Each player comes in for ${list(out.map(name))}. The open ${out.length > 2 ? 'places go' : 'place goes'} to the best free ${out.length > 2 ? 'players' : 'player'}: ${list(extra.slice(0, out.length - 1).map(name))}. ` : '') +
    `How much more or less often ${teamName(team)} would win each category in an average week. Overall: extra categories won a week. Chances now: ` + core.cats.map((c, i) => `${c} ${pct(M.base[i])}`).join(', ') + '.'
}

await page(async () => {
  Object.assign(f, { team: state.me, from: 'fa', to: state.me, out: [0, 0, 0] })
  const panes = {
    teams: ['Teams at a glance', `<div id="teams"></div><p class="note">Each team’s players added up, this season per game. Blue is the top third of the league, orange the bottom third.</p>`, 'Teams'],
    players: ['Player contributions', `<div class="ctl small">${select('Team', [...teamOptions(), ['fa', 'Free agents']], f.team, 'team')}</div><div id="players"></div>`, 'Contributions'],
    fit: ['If they played for another team', `<div class="ctl small"><span id="from-box"></span>${select('Would play for', teamOptions(), f.to, 'to')}<span id="drop-box"></span></div><div id="fit"></div><p class="note" id="fit-note"></p>`, 'Another team'],
  }
  main.innerHTML = `<h1>Impact</h1><p>How every player helps or hurts a team, from this season’s games.</p>
    <details><summary>Category weights</summary><p class="note">How much each category counts in the totals of your team. 0 leaves it out (a punt).</p><div class="ctl" id="weights">${core.cats.map(c =>
      `<label class="f">${c}<select data-c="${c}" style="width:5.5rem">${[0, .25, .5, .75, 1, 1.25, 1.5, 2, 2.5, 3].map(v => `<option${v === weights[c] ? ' selected' : ''}>${v}</option>`).join('')}</select></label>`).join('')}</div></details>
    ${tabbed(panes, pane, 'Parts of this page')}`
  onTabs(v => { pane = v })
  const players = () => contributions($('#players'), f.team, keep.list)
  const from = () => { if (String(f.from) === String(f.to)) f.from = 'fa'; $('#from-box').innerHTML = select('Players from', teamOptions([['all', 'All players'], ['fa', 'Free agents']], f.to), f.from, 'from'); $('#from').onchange = e => { f.from = e.target.value; fit() } }
  $('#weights').onchange = e => { weights[e.target.dataset.c] = +e.target.value; saveWeights(); glance(); players(); fit() }
  $('#team').onchange = e => { f.team = e.target.value === 'fa' ? 'fa' : +e.target.value; players() }
  $('#to').onchange = e => { f.to = +e.target.value; f.out = [0, 0, 0]; from(); fit() }
  glance(); from(); await players(); fit()
})
