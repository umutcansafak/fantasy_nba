import { $, core, main, load, page, state, teams, teamName, teamOptions, esc, select, pills, onPills, table, tabbed, onTabs } from './site.js'

const D = await load('season'), keep = {}, keepV = { high: false }, f = { span: 'season', week: D.now, cat: core.cats[0] }
let pane = 'league'
const nth = n => n + (n % 100 >= 10 && n % 100 <= 20 ? 'th' : { 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] ?? 'th')
const pct = p => p > 0 && p < .005 ? '<1%' : p < 1 && p > .995 ? '>99%' : Math.round(p * 100) + '%'
const ODDS = [['title', 'Title', 'champion'], ['final', 'Final', 'reach it'], ['playoffs', 'Playoffs', `top ${D.playoff_teams}`], ['round', 'Round', 'win one']]
const weeks = Object.keys(D.weeks).map(Number)

function league() {
  const W = f.span === 'week' ? D.weeks[f.week] : null, rows = W ? W.rows : D.season, n = rows.length
  const tone = p => p <= n / 3 ? 'hi' : p > n * 2 / 3 ? 'lo' : ''
  $('#pick-week').hidden = !W
  $('#back').disabled = f.week <= weeks[0]; $('#next').disabled = f.week >= weeks.at(-1); $('#week').value = f.week
  const odds = !W && D.odds, first = odds ? ODDS : [['all', 'Beats', `of ${n - 1} teams`]]
  const rank = k => t => 1 + Object.values(odds).filter(o => o[k] > odds[t][k]).length, places = odds && ODDS.map((_, k) => rank(k))
  const lead = (t, beats, place) => !odds ? { all: [beats, String(beats), '', tone(place)] }
    : Object.fromEntries(ODDS.map(([key], k) => [key, odds[t] ? [odds[t][k], pct(odds[t][k]), '', tone(places[k](t))] : [null, '–', '', '']]))
  table($('#league'), { keep, first: 'Team', label: 'League table', words: ['Best first', 'Worst first'], cols: [...first, ...core.cats.map(c => [c, c])],
    rows: rows.map(([t, beats, place, ...v]) => { const x = teams.get(t); return { star: x.star, team: t, nba: x.nba, name: x.name, me: t === state.me, sub: esc(W ? W.sub[t] ?? '' : D.record[t]),
      c: { ...lead(t, beats, place), ...Object.fromEntries(core.cats.map((c, i) => [c, [-v[i][1], v[i][0], nth(v[i][1]), tone(v[i][1])]])) } } }) })
  $('#about').innerHTML = (W ? W.coming ? `<b>Forecast</b> for week ${f.week}, from today’s rosters and the games on the schedule. ` : `Week ${f.week} totals. ` : odds ? '<b>Title</b> is the chance to become champion: the rest of the season, the seeding and the playoff bracket played out 20,000 times with today’s rosters. ' +
      'A round goes to whoever wins more of the nine categories; seeds go by all categories won. <b>Round</b> is the chance to win one playoff round against the teams likely to be there. The categories are season totals. ' : 'Season totals. ') +
    (odds ? '' : '<b>Beats</b> is how many of the other teams these numbers would beat, by winning more categories than they lose; a tie counts half. ') + 'Blue is the top third of the league, orange the bottom third.' + (D.live && (!W || D.live === f.week) ? ` Week ${D.live} is still being played.` : '')
}

function versus(t) {
  const tone = p => p >= .6 ? 'hi' : p <= .4 ? 'lo' : ''
  table($('#versus'), { keep: keepV, first: 'Opponent', label: 'Chances in a playoff round', words: ['Easiest first', 'Hardest first'],
    cols: [['win', 'Win', 'the round'], ...core.cats.map(c => [c, c])], rows: (D.versus[t] ?? []).map(([o, win, v]) => { const x = teams.get(o)
      return { star: x.star, team: o, nba: x.nba, name: x.name, me: o === state.me, sub: `${pct(D.odds[o][0])} to win the title`,
        c: { win: [win, pct(win), '', tone(win)], ...Object.fromEntries(core.cats.map((c, i) => [c, [v[i], pct(v[i]), '', tone(v[i])]])) } } }) })
}

function trend() {
  const i = core.cats.indexOf(f.cat) + 3, done = weeks.filter(w => !D.weeks[w].coming && w !== D.live), v = x => parseFloat(x[i][0].replace(/[,%]/g, ''))
  const mine = done.map(w => v(D.weeks[w].rows.find(r => r[0] === state.me))), mid = done.map(w => { const s = D.weeks[w].rows.map(v).sort((a, b) => a - b), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2 })
  const lo = Math.min(...mine, ...mid), hi = Math.max(...mine, ...mid), X = k => 40 + 700 * k / Math.max(done.length - 1, 1), Y = n => 170 - 130 * (n - lo) / ((hi - lo) || 1), unit = f.cat.endsWith('%') ? '%' : ''
  const line = (a, c, dash) => `<polyline points="${a.map((n, k) => `${X(k)},${Y(n)}`).join(' ')}" fill="none" stroke="${c}" stroke-width="3" ${dash ? 'stroke-dasharray="3 6"' : ''}/>` + a.map((n, k) => `<circle cx="${X(k)}" cy="${Y(n)}" r="5" fill="${c}"><title>Week ${done[k]}: ${n}${unit}</title></circle>`).join('')
  $('#trend').innerHTML = `<svg class="trend" viewBox="0 0 780 205" role="img" aria-label="Weekly ${f.cat}">${line(mid, '#8a8984', true)}${line(mine, '#3b82f6')}${mine.map((n, k) => `<text x="${X(k)}" y="${Y(n) - 11}" text-anchor="middle">${n}${unit}</text><text x="${X(k)}" y="200" text-anchor="middle">Week ${done[k]}</text>`).join('')}</svg>
    <p class="note">Blue is ${esc(teamName(state.me))}, the dotted line is the middle of the league.</p>`
}

await page(async () => {
  const team = id => `<div class="ctl small">${select('Team', teamOptions(), state.me, id)}</div>`
  const panes = {
    league: ['League table', `<div class="ctl">${pills([['season', 'Season'], ['week', 'Weekly']], f.span, 'span', 'Show')}
    <span id="pick-week" class="ctl" style="margin:0;align-items:center;gap:.375rem"><button type="button" class="btn icon" id="back" aria-label="Previous week">‹</button><select id="week" aria-label="Week">${weeks.map(w =>
      `<option value="${w}">Week ${w}${{ [D.now - 1]: ', last week', [D.now]: ', this week', [D.now + 1]: ', next week' }[w] ?? ''}</option>`).join('')}</select><button type="button" class="btn icon" id="next" aria-label="Next week">›</button></span></div>
    <div id="league"></div><p class="note" id="about"></p>`, 'League'],
    ...(D.odds ? { versus: ['In a playoff round', `${team('versus-team')}<div id="versus"></div><p class="note">The chance to win a two-week playoff round against each team, and each category in it. Five categories are enough.</p>`, 'Playoff round'] } : {}),
    cats: ['Categories', `${team('cat-team')}<p class="note">Weeks won, lost and tied in each category, strongest first. The corner shows the place in the league.</p><div id="cats"></div>`],
    weeks: ['Weeks', `${team('week-team')}<p class="note">Blue categories are the ones this team won.</p><div id="weeks"></div>
    <details><summary>My weekly totals against the league</summary><div class="ctl">${pills(core.cats.map(c => [c, c]), f.cat, 'tc', 'Category')}</div><div id="trend"></div></details>`],
  }
  main.innerHTML = D.teams[state.me].profile + tabbed(panes, pane, 'Parts of this page')
  onTabs(v => { pane = v })
  onPills($('#span'), v => { f.span = v; league() })
  const go = w => { f.week = w; league() }
  $('#back').onclick = () => go(f.week - 1); $('#next').onclick = () => go(f.week + 1); $('#week').onchange = e => go(+e.target.value)
  const cats = t => { $('#cats').innerHTML = D.teams[t].cats }, wk = t => { $('#weeks').innerHTML = D.teams[t].weeks }
  $('#cat-team').onchange = e => cats(e.target.value); $('#week-team').onchange = e => wk(e.target.value)
  onPills($('#tc'), v => { f.cat = v; trend() })
  if (D.odds) { $('#versus-team').onchange = e => versus(e.target.value); versus(state.me) }
  league(); cats(state.me); wk(state.me); trend()
})
