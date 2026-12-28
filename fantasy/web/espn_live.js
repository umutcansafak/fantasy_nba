// Reads an ESPN league straight from ESPN in the browser. Public leagues only: a private one needs its owner's cookies.
import { esc } from './text.js'

const URL_ = 'https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/'
const CATS = { 19: 'FG%', 20: 'FT%', 17: '3PM', 6: 'REB', 3: 'AST', 2: 'STL', 1: 'BLK', 11: 'TO', 0: 'PTS' } // in the order Matchup shows them
const ORDER = [19, 20, 17, 6, 3, 2, 1, 11, 0], LOWER = new Set([11])
export const place = n => n + ([, 'st', 'nd', 'rd'][n % 100 > 10 && n % 100 < 14 ? 0 : n % 10] ?? 'th')

/** The league number and team number in a pasted link, or just a number. */
export const parse = text => {
  const league = text.match(/leagueId=(\d+)/i)?.[1] ?? text.trim().match(/^\d+$/)?.[0]
  return league ? { league, team: +(text.match(/teamId=(\d+)/i)?.[1] ?? 0) } : null
}

/** {name, week, cats, teams, games} of a league, or an Error whose message can be shown. */
export async function read(league, season) {
  const views = ['mTeam', 'mSettings', 'mMatchup', 'mStandings', 'mStatus'].map(v => `view=${v}`).join('&')
  const r = await fetch(`${URL_}${season}/segments/0/leagues/${league}?${views}`).catch(() => { throw new Error('ESPN didn’t answer. Check your connection and try again.') })
  if (r.status === 401 || r.status === 403) throw new Error('This league is private, so ESPN doesn’t show it here. Its manager can make it viewable to public in ESPN’s League Settings.')
  if (r.status === 404) throw new Error(`ESPN has no basketball league with number ${league} this season. Check the link.`)
  if (!r.ok) throw new Error('ESPN has a problem right now. Try again later.')
  const d = await r.json(), s = d.settings
  if (!/CATEGORY/.test(s.scoringSettings.scoringType)) throw new Error(`${s.name} plays for points. Only category leagues work here.`)
  const counted = new Set(s.scoringSettings.scoringItems.map(x => x.statId)), week = d.status.currentMatchupPeriod
  return {
    name: s.name, week, cats: ORDER.filter(c => counted.has(c)), others: [...counted].filter(c => !(c in CATS)).length,
    teams: d.teams.map(t => ({ id: t.id, name: t.name || `${t.location ?? ''} ${t.nickname ?? ''}`.trim(), seed: t.playoffSeed, ...t.record.overall })).sort((a, b) => a.seed - b.seed),
    games: d.schedule.filter(m => m.matchupPeriodId === week && m.home && m.away).map(m => [m.home, m.away].map(x => ({ team: x.teamId, stats: x.cumulativeScore?.scoreByStat ?? {} }))),
  }
}

/** This week's matchup of one team, category by category. */
export function matchup(L, me) {
  const game = L.games.find(g => g.some(x => x.team === me))
  if (!game) return '<p>No matchup this week.</p>'
  const [a, b] = game[0].team === me ? game : [...game].reverse(), name = id => esc(L.teams.find(t => t.id === id)?.name ?? '')
  const text = (v, c) => (v == null || !Number.isFinite(v) ? '–' : c === 19 || c === 20 ? `${(100 * v).toFixed(1)}%` : Math.round(v))
  const rows = L.cats.map(c => {
    const x = a.stats[c]?.score, y = b.stats[c]?.score, known = Number.isFinite(x) && Number.isFinite(y)
    return [CATS[c], text(x, c), text(y, c), known && x !== y ? ((x > y) !== LOWER.has(c) ? 'a' : 'b') : '']
  })
  const won = s => rows.filter(r => r[3] === s).length
  return `<div class="nine9"><div><strong>${name(a.team)}</strong><strong>${won('a')}–${won('b')}</strong><strong>${name(b.team)}</strong></div>${rows.map(([c, x, y, w]) =>
    `<div><b class="${w === 'a' ? 'mine' : ''}">${x}</b><span>${c}</span><b class="${w === 'b' ? 'theirs' : ''}">${y}</b></div>`).join('')}</div>`
}

export const standings = (L, me) => `<ol class="places">${L.teams.map(t =>
  `<li${t.id === me ? ' class="me"' : ''}><b>${t.seed}</b><span>${esc(t.name)}</span><span>${t.wins}-${t.losses}-${t.ties}</span></li>`).join('')}</ol>`
