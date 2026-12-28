"""The GitHub Pages site: seven static pages from `fantasy/web`, the shared look from `ui.py`, and the data of the day."""
import re
import shutil
from html import escape
from pathlib import Path

from . import leagues, store, trade_board, ui, week_strip
from .site_data import Site

WEB = Path(__file__).parent / "web"
FONTS = ("https://fonts.googleapis.com/css2?family=Sofia+Sans:wght@400;600;700;800&"
         "family=Sofia+Sans+Extra+Condensed:wght@700;800;900&display=swap")
PAGES = [("index", "Matchup", '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M12 5v14M7 10v4M17 10v4"/>'),
         ("players", "Players", '<circle cx="9" cy="8" r="3.5"/><path d="M3 20c0-4 3-6 6-6s6 2 6 6M16 5a3.5 3.5 0 0 1 0 6.5M18 14.5c2 .8 3 2.8 3 5.5"/>'),
         ("betting", "Betting", '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8.5 8.5h.01M15.5 8.5h.01M12 12h.01M8.5 15.5h.01M15.5 15.5h.01"/>'),
         ("trades", "Trades", '<path d="M4 8h15M15 4l4 4-4 4M20 16H5M9 12l-4 4 4 4"/>'),
         ("season", "Season", '<path d="M4 20V10h4.5v10M9.5 20V4h5v16M15.5 20v-7H20v7M3 20h18"/>'),
         ("impact", "Impact", '<path d="M4 20V13M10 20V4M16 20V9M21 20H3"/>'),
         ("playoffs", "Playoffs", '<path d="M7 4h10v5a5 5 0 0 1-10 0zM7 5H4c0 3 1 5 3.5 5M17 5h3c0 3-1 5-3.5 5M12 14v4M8 20h8"/>')]


def shared_css() -> str:
    """The parts of the dashboard's style that aren't about Streamlit's own elements."""
    css = re.search(r"/\* scoreboard:.*(?=</style>)", ui.STYLE, re.S)[0]
    lines = [line for line in css.splitlines() if "st-key" not in line]
    return "\n".join([*lines, f".week-strip{{{week_strip.CSS}}}", f".tb{{{trade_board.CSS}}}"])


def html(name: str, title: str, league: str, built: str, row: str, here: str = "") -> str:
    links = "".join(f'<a href="{n}.html"{" aria-current=page" if n == name else ""}><svg viewBox="0 0 24 24" aria-hidden="true">{icon}</svg>{label}</a>'
                    for n, label, icon in PAGES)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{title}, {escape(league)}</title><link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>🏀</text></svg>">
<script>try{{const t=localStorage.getItem('theme');if(t=='light'||t=='dark')document.documentElement.dataset.theme=t}}catch(e){{}}</script>
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin><link rel="stylesheet" href="{escape(FONTS)}"><link rel="stylesheet" href="site.css?v={built}">
<script type="module" src="leagues.js?v={built}"></script></head>
<body data-built="{built}" data-league="{here}" data-page="./{name}.js?v={built}"><script type="application/json" id="leagues-data">{row}</script><header><nav aria-label="Pages">{links}</nav><label class="f">My team<select id="my-team"></select></label>
<button type="button" class="btn" id="theme">◐ Auto</button></header>
<main><p class="off">Loading…</p><noscript>This page needs JavaScript.</noscript></main>
<footer>Updated <span id="updated"></span>, once a day after the night’s games. Also here: <a href="league.html">League view</a>, <a href="lab.html">Trade lab</a> and <a href="umutcan.html">Umutcan’s view</a>.</footer></body></html>"""


def umutcan_html(league: str, built: str) -> str:
    """Umutcan's view: one page with its own style, on the same data."""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Title race, {escape(league)}</title><meta name="color-scheme" content="light dark">
<link rel="stylesheet" href="umutcan.css?v={built}"><script type="module" src="umutcan.js?v={built}"></script></head>
<body data-built="{built}"><header class="top"><strong id="team"></strong><a href="index.html">Jassam’s view</a></header>
<main><p>Loading…</p><noscript>This page needs JavaScript.</noscript></main>
<footer>Updated <span id="updated"></span>. Title chances come from playing out the rest of the season and the bracket 20,000 times with today’s rosters.</footer></body></html>"""


def build(snap: dict, out: Path, n_sims: int = 5000):
    out.mkdir(parents=True, exist_ok=True)
    built = re.sub(r"\D", "", snap["meta"]["collected_at"])[:14]
    for f in WEB.glob("*.js"):
        # the version in every address keeps a browser from mixing yesterday's code with today's data
        code = re.sub(r"from '\./(\w+)\.js'", rf"from './\1.js?v={built}'", f.read_text(encoding="utf-8"))
        (out / f.name).write_text(code, encoding="utf-8")
    for module in (week_strip, trade_board):
        (out / f"{module.__name__.rpartition('.')[2]}.js").write_text(module.JS, encoding="utf-8")
    (out / "site.css").write_text(f"{shared_css()}\n{(WEB / 'site.css').read_text(encoding='utf-8')}", encoding="utf-8")
    row = leagues.row(snap)
    for name, title, _ in PAGES:
        (out / f"{name}.html").write_text(html(name, title, snap["meta"].get("league_name") or "Fantasy NBA", built, row, store.DATA_DIR.name if store.DATA_DIR.parent == leagues.FOLDER else ""), encoding="utf-8")
    (out / "umutcan.html").write_text(umutcan_html(snap["meta"].get("league_name") or "Fantasy NBA", built), encoding="utf-8")
    shutil.copy(WEB / "umutcan.css", out / "umutcan.css")
    shutil.rmtree(out / "data", ignore_errors=True)
    Site(snap, out / "data", n_sims).build()
