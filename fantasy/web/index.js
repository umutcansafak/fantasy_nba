import { $, core, main, state, load, page, player, face, health, esc, teamName, tabbed, onTabs } from './site.js'
import { squad, versus } from './squad.js'
import strip from './week_strip.js'

const asked = +new URLSearchParams(location.search).get('week')
const f = { week: core.weeks[asked] ? asked : core.now, day: 'all', sort: '' }
let pane = 'both'

const chances = cats => { const all = Object.entries(cats).filter(([, v]) => v[3] != null); return all.length ? `<p><b>Chance to win each category</b>${all.map(([c, v]) => `${c} ${v[3] < 1 ? 'under 1' : v[3] > 99 ? 'over 99' : v[3]}%`).join(', ')}</p>` : '' }

/** The add/drops left this week, day by day: who comes, who goes and what it helps. */
function plan(m, opp) {
  const cats = Object.entries(m.cats), list = x => x.map(c => c[0]).join(', '), past = Object.entries(m.theirs)
  const lost = c => m.cats[c][1] < 15, safe = c => m.cats[c][1] > 85  // chance with the plan; recommend.py gives up below the same 15
  const good = past.filter(([, r]) => r[0] >= 2 * r[1] && r[0]), bad = past.filter(([, r]) => r[1] >= 2 * r[0] && r[1])
  const name = id => `<button type="button" class="name" data-player="${id}">${esc(player(id).name)}</button>`
  const why = m.behind ? (m.behind.length ? `So far you trail in <b>${m.behind.join(', ')}</b>.` : 'So far you trail in nothing.') : `Based on how ${esc(opp)} and you played in past weeks.`
  const facts = [['Fight for', cats.filter(([c]) => !lost(c) && !safe(c))], ['Almost won', cats.filter(([c]) => safe(c))], ['Let go, too far behind', cats.filter(([c]) => lost(c))], [`${opp} usually wins`, good], [`${opp} usually loses`, bad]].filter(x => x[1].length)
  return `<section class="adds"><h3>Add/drop plan <b>${m.now}%${m.moves.length ? ` → ${m.then}%` : ''}</b></h3>
    <p class="note">${why} ${m.moves.length ? `The plan changes every day with the results. You have ${m.left} of ${m.limit} add/drops left.` : m.left ? 'No free agent clearly raises your chance this week.' : `All ${m.limit} add/drops of this week are used.`}</p>
    ${m.moves.map(([day, add, drop, games, waivers, by], i) => { const p = player(add), top = Object.entries(by).sort((a, b) => b[1] - a[1])
      return `${i === 0 ? '<h4>Next move</h4>' : i === 1 ? '<h4>Then, if nothing changes</h4>' : ''}<div class="${i ? '' : 'next'}"><b>${day}</b>${face(add, p.nba)}<div><strong>${name(add)}</strong> <small>${health(p.health)}${p.nba}, ${games} ${games === 1 ? 'game' : 'games'}${waivers ? ', on waivers' : ''}</small><small>Drop ${name(drop)}</small></div>
        <div class="up">${top.filter(x => x[1] > 0 && !lost(x[0])).slice(0, 3).map(x => `<span>${x[0]}</span>`).join('')}</div></div>` }).join('')}
    ${facts.length ? `<dl>${facts.map(([t, c]) => `<dt>${esc(t)}</dt><dd>${list(c)}</dd>`).join('')}</dl>` : ''}</section>`
}

await page(async () => {
  const tiles = (await load('matchup/weeks'))[state.me]
  main.innerHTML = '<div class="week-strip"><div class="strip" role="group" aria-label="Weeks"></div></div><div id="week"></div>'
  const open = async () => {
    strip({ data: { weeks: tiles, chosen: f.week }, parentElement: main, setTriggerValue: (_, w) => { f.week = w; f.day = 'all'; history.replaceState(null, '', w === core.now ? '?' : `?week=${w}`); open() } })
    const at = f.week, soon = at === core.now || at === core.now + 1
    const [d, m] = await Promise.all([load(`matchup/${state.me}-${at}`).catch(() => null), soon ? load(`moves/${state.me}-${at}`).catch(() => null) : null])
    if (at !== f.week) return
    if (!d) { $('#week').innerHTML = `<h1>Week ${at}</h1><p>The opponent isn’t known yet. It depends on who reaches this round of the playoffs.</p>`; return }
    // my team on the left, theirs on the right, the matchup between them, as in ESPN's app
    $('#week').innerHTML = `${d.board}<div class="duel">${tabbed({ me: [teamName(state.me), '<div></div>'], both: ['Matchup', `<div id="players"></div>${m ? plan(m, teamName(d.opp)) : ''}
      <details><summary>${d.side.length ? 'What to work on' : 'About this week'}</summary><div class="say"><p><b>${esc(d.title)}</b>${esc(d.text)}</p>${chances(d.cats)}${d.side.map(([a, b]) => `<p><b>${esc(a)}</b>${esc(b)}</p>`).join('')}</div></details>`], opp: [teamName(d.opp), '<div></div>'] }, pane, 'Matchup and teams')}</div>`
    const draw = v => { pane = v; return v === 'both' ? versus($('#players'), state.me, d.opp, f, d.cats) : squad($(`[data-pane=${v}]>div`), v === 'me' ? state.me : d.opp, f) }
    const to = onTabs(draw)
    document.querySelectorAll('.sb .who').forEach((el, i) => { el.onclick = () => to(i ? 'opp' : 'me') })
    await draw(pane)
  }
  await open()
})
