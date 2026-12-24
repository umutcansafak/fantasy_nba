// How each player helps or hurts every category. Shared by Matchup and Impact.
import { core, saved, load, player, tag, signed, table, pills, onPills, PLAIN, list, state } from './site.js'

export const weights = { ...core.weights, ...JSON.parse(saved.get('weights') ?? '{}') }
export const saveWeights = () => saved.set('weights', JSON.stringify(weights))
export const even = Object.fromEntries(core.cats.map(c => [c, 1]))
export const total = (z, w) => z.every(v => v == null) ? null : core.cats.reduce((s, c, i) => s + (z[i] ?? 0) * w[c], 0)
export const heads = (w, first = 'Total') => [['total', first], ...core.cats.map(c => [c, w[c] === 0 ? c + ' (off)' : w[c] === 1 ? c : `${c} ×${w[c]}`])]
export const tone = (v, line) => v == null || Math.abs(v) < line ? '' : v > 0 ? 'hi' : 'lo'
export const who = id => { const p = player(id); return { id, nba: p.nba, name: p.name, sub: tag(p) } }

export async function contributions(el, team, keep) {
  const D = await load('impact'), w = +team === state.me || team === 'fa' ? weights : even
  const draw = () => {
    const weekly = keep.mode === 'week'
    const rows = D.players[team].map(([id, gp, played, left, z, raw, wk]) => {
      const v = weekly ? wk : z, t = total(v, w)
      return { ...who(id), v, c: { total: [t, signed(t), weekly ? `${played} played, ${left} left` : `${gp} games`, tone(t, 1)],
        ...Object.fromEntries(core.cats.map((c, i) => [c, [v[i], signed(v[i]), weekly || raw[i] == null ? '' : c.endsWith('%') ? (100 * raw[i]).toFixed(1) + '%' : raw[i].toFixed(1), tone(v[i], .5)]])) } }
    })
    el.innerHTML = `<div class="ctl">${pills([['season', 'Season so far'], ['week', `Week ${D.week}`]], keep.mode ?? 'season', 'mode', 'Show')}</div><div data-t></div><p class="note"></p>`
    onPills(el.querySelector('#mode'), v => { keep.mode = v; draw() })
    table(el.querySelector('[data-t]'), { cols: heads(w), rows, label: 'Player contributions', keep: keep.contrib ??= {}, limit: 40 })
    const sums = core.cats.map((c, i) => [c, rows.reduce((s, r) => s + (r.v[i] ?? 0), 0)]).filter(([c]) => w[c] > 0).sort((a, b) => b[1] - a[1]).map(([c]) => PLAIN[c].toLowerCase())
    el.querySelector('.note').textContent = 'Blue helps, orange hurts. 0 is an average top-200 player, and turnovers are flipped so a high number means few.' + (weekly ? '' : ' Small numbers: the average per game.') +
      (team === 'fa' ? '' : ` Strongest: ${list(sums.slice(0, 3))}. Weakest: ${list(sums.slice(-3).reverse())}.`)
  }
  draw()
}
