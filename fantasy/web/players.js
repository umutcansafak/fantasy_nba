import { $, core, main, load, page, player, teamName, teamOptions, photo, color, face, health, tag, esc, select, pills, onPills, table, state } from './site.js'
import { text as number, openPlayer, VIEWS, weekOptions, rowsOf } from './player_card.js'

const D = await load('players'), keep = { by: 'rank' }, f = { view: 'game', nba: '', owner: '', week: Object.keys(D.weeks).at(-1) }
const best = D.game.map(r => r[0])
const flat = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ı/g, 'i').toLowerCase()
const text = (c, v) => number(c, v, f.view)

function matches(q) {
  q = flat(q.trim())
  if (!q) return []
  const at = id => { const n = flat(player(id).name), i = n.split(/[\s-]+/).findIndex(w => w.startsWith(q)); return n.startsWith(q) || i >= 0 ? 0 : n.includes(q) ? 1 : 2 }
  return best.map(id => [at(id), id]).filter(x => x[0] < 2).sort((a, b) => a[0] - b[0]).slice(0, 12).map(x => x[1])
}

function search() {
  const box = $('#find'), menu = $('#names')
  let at = 0, ids = []
  const draw = () => {
    ids = matches(box.value); at = Math.min(at, Math.max(ids.length - 1, 0)); menu.hidden = !ids.length; box.ariaExpanded = String(!menu.hidden)
    menu.innerHTML = ids.map((id, i) => { const p = player(id); return `<li role="option" id="o${i}" data-id="${id}" aria-selected="${i === at}">${face(id, p.nba)}<span>${esc(p.name)}<small>${tag(p)}</small></span></li>` }).join('')
    if (ids.length) box.setAttribute('aria-activedescendant', 'o' + at); else box.removeAttribute('aria-activedescendant')
  }
  const pick = id => { box.value = ''; draw(); menu.hidden = true; openPlayer(id) }
  box.oninput = () => { at = 0; draw() }
  box.onfocus = draw
  box.onblur = () => setTimeout(() => { menu.hidden = true }, 150)
  box.onkeydown = e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); at = (at + (e.key === 'ArrowDown' ? 1 : -1) + ids.length) % (ids.length || 1); draw() }
    else if (e.key === 'Enter' && ids[at]) pick(ids[at])
    else if (e.key === 'Escape') menu.hidden = true
  }
  menu.onpointerdown = e => { const li = e.target.closest('li'); if (li) { e.preventDefault(); pick(+li.dataset.id) } }
}

function show() {
  const all = rowsOf(D, f.view, f.week)
  $('#week-box').hidden = f.view !== 'week'
  const rows = all.filter(([id]) => { const p = player(id); return (!f.nba || p.nba === f.nba) && (!f.owner || String(p.owner) === f.owner) })
  const top = rows.filter(r => r[1]).slice(0, 3)
  $('#out').innerHTML = `<p class="note">${rows.length} of ${all.length} ${f.view === 'week' ? 'players who played that week' : 'players'}. Tap a heading to sort by it.</p>
    ${top.length === 3 ? `<div class="top3">${top.map(r => { const p = player(r[0]); return `<button type="button" class="pc" data-player="${r[0]}" style="--c:${color(p.nba)}"><div class="no">${r[1]}</div><img src="${photo(r[0], 420)}" alt=""><div class="txt"><strong>${esc(p.name)}</strong>${health(p.health)}${p.nba}, ${esc(teamName(p.owner))}<br>${text('PTS', r[4])} pts, ${text('REB', r[5])} reb, ${text('AST', r[6])} ast</div></button>` }).join('')}</div>` : ''}<div id="table"></div>`
  if (!rows.length) { $('#table').innerHTML = '<p class="off">No players here. Set the menus back to all teams.</p>'; return }
  table($('#table'), { keep, label: 'Players', menu: false, limit: 100, cols: [['rank', 'Rank'], ...core.cats.map(c => [c, c]), ['GP', 'Games'], ['MIN', 'MIN']],
    rows: rows.map(([id, rank, gp, min, ...v]) => { const p = player(id); return { id, nba: p.nba, name: p.name, me: p.owner === state.me, sub: `${tag(p)}${p.injury ? ', ' + esc(p.injury.toLowerCase()) : ''}`,
      c: { rank: [rank && -rank, rank ?? '–'], GP: [gp, gp], MIN: [min, text('MIN', min)], ...Object.fromEntries(core.cats.map((c, i) => [c, [v[i], text(c, v[i])]])) } } }) })
}

function draw_page() {
  const nba = [...new Set(best.map(id => player(id).nba))].sort()
  main.innerHTML = `<h1>Players</h1><p>Every active NBA player who has played in the ${core.season - 1}–${core.season % 100} season. <b>Rank</b> counts all nine categories equally, and turnovers count against a player. Per game, it takes ${D.min_games} games to get a rank.</p>
    <div class="ctl"><label class="f combo">Find a player<input type="search" id="find" role="combobox" aria-expanded="false" aria-controls="names" autocomplete="off" placeholder="Type a name"><ul id="names" role="listbox" hidden></ul></label>
    ${select('NBA team', [['', 'All teams'], ...nba.map(t => [t, core.nba[t][0]])], f.nba, 'nba')}
    ${select('Fantasy team', [['', 'All teams'], [0, 'Free agents'], ...teamOptions()], f.owner, 'owner')}</div>
    <div class="ctl">${pills(VIEWS, f.view, 'view', 'Show')}
    <span id="week-box">${select('Week', weekOptions(D), f.week, 'week')}</span></div><div id="out"></div>`
  search()
  $('#nba').onchange = e => { f.nba = e.target.value; show() }
  $('#owner').onchange = e => { f.owner = e.target.value; show() }
  $('#week').onchange = e => { f.week = e.target.value; show() }
  onPills($('#view'), v => { f.view = v; show() })
  show()
}
await page(async () => draw_page())
const asked = +new URLSearchParams(location.search).get('player') // a link to one player
if (core.players[asked]) { history.replaceState(null, '', '?'); openPlayer(asked) }
