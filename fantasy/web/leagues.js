// The league row above the page menu: the leagues with their own pages, and the + that opens one more league per press.
// ESPN leagues are real: read from ESPN here, and with all seven pages once they are in leagues.json (see fantasy/leagues.py).
// Yahoo and Fantrax are examples until those sites give access.
import { esc } from './text.js'
import { parse, read, matchup, standings, place } from './espn_live.js'

const SITES = { ESPN: 0, Yahoo: 4, Fantrax: 2 } // how many example leagues a made-up account brings; ESPN's are real
const { here, season, leagues } = JSON.parse(document.getElementById('leagues-data').textContent) // leagues with their own pages, the main one first
const store = { get: k => { try { return localStorage.getItem(k) } catch { return null } }, set: (k, v) => { try { localStorage.setItem(k, v) } catch { /* private window */ } } }
const root = here ? '../' : '', page = location.pathname.split('/').pop() || 'index.html'
const built = leagues.map(l => ({ ...l, site: 'ESPN', live: true, sub: l.teams[store.get(l.id ? `team-${l.id}` : 'team')] ?? l.teams[l.me] }))
let accounts = (JSON.parse(store.get('linked') ?? '[]') ?? []).filter(x => (x.site === 'ESPN' ? x.leagues[0].league && !leagues.some(l => l.id === x.id) : x.site in SITES))
const save = () => store.set('linked', JSON.stringify(accounts))
const all = [...built, ...accounts.flatMap(x => x.leagues.filter(l => l.open).map(l => ({ ...l, site: x.site, account: x.id })))]
const asked = new URLSearchParams(location.search).get('league')
const now = all.find(l => !l.live && l.id === asked) ?? built.find(l => l.id === here)
const href = (p, l) => root + (l.live ? (l.id ? `${l.id}/${p}` : p) : `${p}?league=${l.id}`)

const bar = document.createElement('div')
bar.className = 'leagues'; bar.role = 'navigation'; bar.ariaLabel = 'Leagues'
const tab = l => `<a href="${href(page, l)}"${l === now ? ' aria-current="true"' : ''}${l.live || l.league ? '' : ' class="empty"'}><strong>${esc(l.name)}</strong><small>${esc(l.live || l.league ? l.sub : 'Example')}</small></a>`
bar.innerHTML = Object.keys(SITES).map(s => `<div class="site"><b>${s}</b>${all.filter(l => l.site === s).map(l =>
  (l.live || l.league ? tab(l) : `<span class="tab">${tab(l)}<button type="button" class="x" data-close="${l.id}" aria-label="Close ${esc(l.name)}">×</button></span>`)).join('')}
  <button type="button" class="add" data-site="${s}" aria-label="Add ${s === 'ESPN' ? 'an' : 'a'} ${s} league"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg></button></div>`).join('')
document.querySelector('header').before(bar)
const on = bar.querySelector('[aria-current]')
const show = () => { // the league on screen stays in view on a phone
  const b = bar.getBoundingClientRect(), r = on.getBoundingClientRect()
  if (r.left < b.left || r.right > b.right) bar.scrollLeft += r.left - b.left - 16
}
show(); document.fonts.ready.then(show) // the names get their real width with the font
if (!now.live) for (const el of document.querySelectorAll('header nav a')) el.href = href(el.getAttribute('href'), now) // the page menu keeps the league

const box = document.createElement('dialog')
box.className = 'add-league'; box.setAttribute('aria-labelledby', 'add-title')
document.body.append(box)
const $ = q => box.querySelector(q)
const go = l => { save(); location.href = href(page, l) }
const open = l => { l.open = true; go(l) }

function askEspn() {
  box.innerHTML = `<form><h2 id="add-title">Add an ESPN league</h2>
    <label class="f">League link or number<input id="link" autocomplete="off" placeholder="fantasy.espn.com/basketball/league?leagueId=…"></label>
    <p class="note" role="status">Open your league on ESPN and copy its address.</p>
    <p class="tip"><b>Private league?</b> It can’t be added until it is public. The league manager opens League Settings on ESPN, then Basic Settings, and sets <b>Make League Viewable to Public</b> to Yes. Then add it here.</p>
    <div class="row"><button type="button" class="btn" data-no>Cancel</button><button class="btn order">Find league</button></div></form>`
  const say = t => { $('.note').textContent = t }
  $('[data-no]').onclick = () => box.close()
  $('form').onsubmit = async e => {
    e.preventDefault()
    const at = parse($('#link').value)
    if (!at) return say('That isn’t an ESPN league link. It should have leagueId= and a number in it.')
    const id = `espn-${at.league}`, had = all.find(l => l.id === id || l.league === at.league || l.number === at.league)
    if (had) { location.href = href(page, had); return }
    say('Asking ESPN…'); $('.order').disabled = true
    let L
    try { L = await read(at.league, season) } catch (err) { say(err.message); $('.order').disabled = false; return }
    box.innerHTML = `<form><h2 id="add-title">${esc(L.name)}</h2><label class="f">My team<select id="mine">${L.teams.map(t =>
      `<option value="${t.id}"${t.id === at.team ? ' selected' : ''}>${esc(t.name)}</option>`).join('')}</select></label>
      <div class="row"><button type="button" class="btn" data-no>Cancel</button><button class="btn order">Open league</button></div></form>`
    $('[data-no]').onclick = () => box.close()
    $('form').onsubmit = ev => {
      ev.preventDefault()
      const t = L.teams.find(x => x.id === +$('#mine').value)
      const l = { id, league: at.league, team: t.id, name: L.name, sub: `${t.name}, ${place(t.seed)}` }
      accounts.push({ id, site: 'ESPN', leagues: [l] })
      open(l)
    }
    $('#mine').focus()
  }
  box.showModal(); $('#link').focus()
}

// One press opens one league. For an example, the first press connects the account and later ones open its next league.
bar.onclick = e => {
  const shut = e.target.closest('[data-close]')?.dataset.close
  if (shut) {
    for (const l of accounts.flatMap(x => x.leagues)) if (l.id === shut) l.open = false
    accounts = accounts.filter(x => x.leagues.some(l => l.open)) // the last one closed: the account goes too
    return shut === now.id ? go(built[0]) : (save(), location.reload())
  }
  const site = e.target.closest('.add')?.dataset.site
  if (!site) return
  const linked = accounts.filter(x => x.site === site), next = linked.flatMap(x => x.leagues).find(l => !l.open)
  if (next) return open(next)
  if (site === 'ESPN') return askEspn()
  const n = SITES[site], more = linked.length > 0
  box.innerHTML = `<h2 id="add-title">${more ? `Every ${site} league is open` : `Connect a ${site} account`}</h2>
    <p>${more ? `Connect another ${site} account to add more.` : `Sign in once. After that, each press of + opens one more of your leagues.`}</p>
    <p class="note">This is a preview, so there is no real sign-in. The example account has ${n} leagues.</p>
    <div class="row"><button type="button" class="btn" data-no>Cancel</button><button type="button" class="btn order" data-go>Connect ${more ? 'another account' : site}</button></div>`
  $('[data-no]').onclick = () => box.close()
  $('[data-go]').onclick = () => {
    const id = `${site.toLowerCase()}-${Date.now().toString(36)}`, from = linked.flatMap(x => x.leagues).length
    const mine = Array.from({ length: n }, (_, i) => ({ id: `${id}-${i + 1}`, name: `${site} league ${from + i + 1}` }))
    accounts.push({ id, site, leagues: mine })
    open(mine[0])
  }
  box.showModal(); $('[data-go]').focus()
}
box.onclick = e => { // a press beside the window closes it
  const r = box.getBoundingClientRect()
  if (e.target === box && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) box.close()
}

document.getElementById('my-team').addEventListener('change', e => { on.querySelector('small').textContent = now.teams[e.target.value] })

if (now.live) import(document.body.dataset.page)
else {
  const main = document.querySelector('main'), title = document.querySelector('header nav [aria-current]').textContent
  document.querySelector('header label.f').hidden = document.getElementById('theme').hidden = true // site.js runs both, and it stays out here
  document.querySelector('footer').hidden = true
  const frame = (head, body, out) => {
    main.innerHTML = `<div class="connect"><h1>${head}</h1>${body}
      <div class="row"><a class="btn" href="${href(page, built[0])}">Back to ${esc(built[0].name)}</a><button type="button" class="btn" id="hide">Hide this league</button><button type="button" class="btn" id="out">${out}</button></div></div>`
    document.getElementById('hide').onclick = () => { for (const l of accounts.flatMap(x => x.leagues)) if (l.id === now.id) l.open = false; go(built[0]) }
    document.getElementById('out').onclick = () => { accounts = accounts.filter(x => x.id !== now.account); go(built[0]) }
  }
  if (!now.league) frame(`${esc(now.name)} is an example`, `<p>With a real ${esc(now.site)} account, ${esc(title)} opens here with this league’s own teams, players and scores.</p>`, `Disconnect ${esc(now.site)} account`)
  else {
    frame(esc(now.name), '<p>Asking ESPN…</p>', 'Remove this league')
    read(now.league, season).then(L => {
      const t = L.teams.find(x => x.id === now.team), saved = accounts.find(x => x.id === now.account).leagues[0]
      if (t) { saved.sub = `${t.name}, ${place(t.seed)}`; saved.name = L.name; save(); on.querySelector('small').textContent = saved.sub }
      frame(esc(L.name), `<p class="note">Live from ESPN. ${title === 'Matchup' ? '' : `${esc(title)} opens once this league is in the site’s daily update. Until then: `}Week ${L.week}${L.others ? `, without ${L.others} categories this site doesn’t know` : ''}.</p>
        ${matchup(L, now.team)}<h2>Standings</h2>${standings(L, now.team)}`, 'Remove this league')
    }, err => frame(esc(now.name), `<p>${esc(err.message)}</p>`, 'Remove this league'))
  }
}
