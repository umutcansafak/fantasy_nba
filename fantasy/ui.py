"""The look shared by every page: tabs, scoreboard, court, player photos and side-by-side category rows.

Functions ending in _html are pure and return markup; the others draw with Streamlit. Photos and logos are
loaded by the browser from ESPN's image server, by ESPN player id.
"""
from html import escape
from urllib.parse import quote

import streamlit as st

from .config import PRO_TEAMS
from .injuries import COLORS, DARK_TEXT

IMG = "https://a.espncdn.com/combiner/i?img=/i"
PAGES = [("app.py", "Matchup", ":material/scoreboard:"), ("pages/4_Players.py", "Players", ":material/groups:"),
         ("pages/5_Betting.py", "Betting", ":material/casino:"), ("pages/1_Trades.py", "Trades", ":material/swap_horiz:"),
         ("pages/3_Season.py", "Season", ":material/leaderboard:"),
         ("pages/2_Player_contributions.py", "Impact", ":material/bar_chart:"),
         ("pages/6_Playoffs.py", "Playoffs", ":material/trophy:")]
NL = "\n"
MINE, THEIRS = "#1d4ed8", "#c2410c"
# main and second colour of each NBA team
TEAM_COLORS = {
    "ATL": ("#c8102e", "#26282a"), "BOS": ("#007a33", "#8b6f35"), "NOP": ("#0c2340", "#85714d"),
    "CHI": ("#ce1141", "#1a1a1a"), "CLE": ("#860038", "#041e42"), "DAL": ("#0053bc", "#0c2340"),
    "DEN": ("#0e2240", "#8b2131"), "DET": ("#1d42ba", "#c8102e"), "GSW": ("#1d428a", "#8a6500"),
    "HOU": ("#ce1141", "#1a1a1a"), "IND": ("#002d62", "#8a6200"), "LAC": ("#c8102e", "#1d428a"),
    "LAL": ("#552583", "#8a6200"), "MIA": ("#98002e", "#1a1a1a"), "MIL": ("#00471b", "#0077c0"),
    "MIN": ("#0c2340", "#236192"), "BKN": ("#1a1a1a", "#5f6368"), "NYK": ("#006bb6", "#b8480f"),
    "ORL": ("#0077c0", "#1a1a1a"), "PHI": ("#006bb6", "#c8102e"), "PHX": ("#1d1160", "#b8480f"),
    "POR": ("#c8102e", "#1a1a1a"), "SAC": ("#5a2d81", "#50565b"), "SAS": ("#3f464b", "#1a1a1a"),
    "OKC": ("#0072b8", "#b83a1e"), "UTA": ("#002b5c", "#00471b"), "WAS": ("#002b5c", "#c8102e"),
    "TOR": ("#ce1141", "#1a1a1a"), "MEM": ("#12173f", "#4a6a9c"), "CHA": ("#1d1160", "#00788c"),
}

STYLE = """<style>
.stMainBlockContainer{max-width:76rem;padding-top:1.25rem}
.stAppHeader{background:transparent}
/* the header lies over the tabs: let clicks through, except on its own menu and buttons */
.stAppHeader,.stAppHeader *{pointer-events:none}
.stAppHeader :is(button,a,[role="button"]),.stAppHeader :is(button,a,[role="button"]) *{pointer-events:auto}
/* tabs: across the top on a computer, a fixed bar at the bottom on a phone */
.st-key-tabs{border-bottom:2px solid color-mix(in srgb,currentColor 16%,transparent);padding-bottom:.25rem;padding-right:3rem}
.st-key-tabs a{border-radius:.5rem;padding:.375rem .75rem}
.st-key-tabs a p{font-weight:700;font-size:1rem;white-space:nowrap}
.st-key-tab-on a,.st-key-tab-on a:is(:hover,:focus,:active){background:#ff8a3d!important}
.st-key-tab-on a p,.st-key-tab-on a span{color:#0f1b3d!important}
@media (max-width:640px){
  .st-key-tabs{position:fixed;left:0;right:0;bottom:0;z-index:999;padding:.375rem .25rem calc(.375rem + env(safe-area-inset-bottom));
    background:#0a0a0a;color:#fff;border:0;flex-wrap:nowrap!important;gap:0!important;justify-content:space-between}
  .st-key-tabs>div{flex:1 1 0!important;min-width:0;width:auto!important}
  .st-key-tabs a{flex-direction:column;gap:.125rem;padding:.25rem 0;justify-content:center;align-items:center}
  .st-key-tabs a p{font-size:.6875rem;color:#fff;overflow:visible}
  .st-key-tabs a span{color:#fff}
  .stMainBlockContainer{padding:1rem .875rem 6.5rem}
}
/* scoreboard: two halves in the two sides' colours, the court below */
.sb{container-type:inline-size;color:#fff;border-radius:1rem;overflow:hidden;position:relative;isolation:isolate;
  background:var(--a);font-variant-numeric:tabular-nums}
.sb .row{display:grid;grid-template-columns:1fr auto 1fr;align-items:end;gap:.5rem;padding:.625rem 1rem 0}
.sb .who{display:flex;align-items:end;gap:.625rem;min-width:0}
.sb .who.r{flex-direction:row-reverse;text-align:right}
.sb .face{height:5rem;width:6.875rem;object-fit:contain;object-position:bottom;flex:none;margin-bottom:-1px;
  filter:drop-shadow(0 .25rem .5rem rgb(0 0 0/.35))}
.sb .name{font:800 1.25rem/1.05 "Sofia Sans Extra Condensed",sans-serif;padding-bottom:.625rem;overflow-wrap:anywhere}
.sb .name small{display:block;font:600 .75rem/1.3 "Sofia Sans",sans-serif;margin-top:.125rem}
.sb .score{font:900 2.75rem/.9 "Sofia Sans Extra Condensed",sans-serif;padding-bottom:.625rem;white-space:nowrap;text-align:center}
.sb .score small{display:block;font:600 .75rem/1.3 "Sofia Sans",sans-serif;margin-top:.25rem}
/* the right side's colour starts at the ball; the slanted edge turns around the court's middle, where the ball is */
.floor{position:relative}
.floor::before{content:"";position:absolute;z-index:-1;top:-60rem;bottom:-60rem;left:var(--ball);width:200%;background:var(--b);transform:skewX(-12deg)}
.sb .court{display:block;width:100%;height:auto}
.sb .odds{display:flex;justify-content:space-between;gap:1rem;padding:.3125rem 1rem .375rem;font-size:.8125rem;font-weight:700;background:rgb(0 0 0/.28)}
@container (max-width:620px){
  .sb .row{padding:.625rem .75rem 0;gap:.25rem}
  .sb .who,.sb .who.r{flex-direction:column-reverse;align-items:flex-start;gap:.25rem}.sb .who.r{align-items:flex-end}
  .sb .face{width:4.5rem;height:3.25rem}.sb .name{font-size:1.0625rem;padding:0}.sb .score{font-size:2.5rem;padding-bottom:.25rem}
  .sb .score small{font-size:.6875rem;white-space:normal;max-width:7rem;margin-inline:auto}
  .sb .odds{padding:.3125rem .75rem .375rem;font-size:.75rem}
}
/* game card: the scoreboard, small, and the whole card opens the game */
.gc{color:#fff;border-radius:.875rem;overflow:hidden;position:relative;isolation:isolate;background:var(--a);
  font-variant-numeric:tabular-nums;box-shadow:0 0 0 1px rgb(255 255 255/.14)}
.gc .top{display:grid;grid-template-columns:auto 1fr 1fr auto;align-items:center;gap:.625rem;padding:.875rem .875rem .625rem}
.gc .logo{width:3rem;height:3rem;padding:.25rem;border-radius:50%;background:#fff;object-fit:contain}
.gc b{display:block;font:900 2.5rem/.9 "Sofia Sans Extra Condensed",sans-serif}
.gc .top span{font-weight:700;font-size:.9375rem}
.gc .r{text-align:right}
.gc .less{opacity:.8}
.gc .court{display:block;width:100%;height:auto}
.gc .foot{display:flex;justify-content:space-between;gap:.5rem;padding:.5rem .875rem .625rem;background:rgb(0 0 0/.34);font-size:.875rem;font-weight:600}
[class*="st-key-game-"]{position:relative;transition:transform .15s}
[class*="st-key-game-"]:hover{transform:translateY(-2px)}
[class*="st-key-game-"] .stElementContainer:has(.stButton),[class*="st-key-game-"] .stButton{position:absolute!important;inset:0;width:100%!important;height:100%}
[class*="st-key-game-"] button{position:absolute;inset:0;width:100%;height:100%;background:transparent!important;border-color:transparent;color:transparent!important;border-radius:.875rem}
[class*="st-key-game-"] button:focus-visible{outline:3px solid #ff8a3d;outline-offset:2px}
@media (prefers-reduced-motion:reduce){[class*="st-key-game-"]{transition:none}[class*="st-key-game-"]:hover{transform:none}}
/* category rows: one side, the category, the other side */
.vs{font-variant-numeric:tabular-nums}
.vs .cat{display:grid;grid-template-columns:minmax(4.5rem,1fr) minmax(9rem,2fr) minmax(4.5rem,1fr);align-items:center;gap:.75rem;
  padding:.3125rem 0;border-bottom:1px solid color-mix(in srgb,currentColor 14%,transparent)}
.vs .v{font:800 1.25rem/1 "Sofia Sans Extra Condensed",sans-serif;opacity:.7}
.vs .v small{display:block;font:400 .6875rem/1.3 "Sofia Sans",sans-serif;margin-top:.0625rem}
.vs .v.up{opacity:1}
.vs .v.r{text-align:right}
.vs .label{text-align:center;font-size:.8125rem;line-height:1.3;font-weight:700}
.vs .label small{display:block;font-weight:400;font-size:.6875rem;opacity:.85}
.vs .bar{display:flex;gap:2px;height:.3125rem;margin:.1875rem 0 .125rem}
.vs .bar i{display:block;border-radius:.25rem;min-width:.25rem}
.vs .cut{display:flex;align-items:center;gap:.75rem;padding:.25rem 0;font-size:.75rem;font-weight:700}
.vs .cut::before,.vs .cut::after{content:"";flex:1;height:2px;background:#ff8a3d;border-radius:2px}
/* player rows and cards */
.pl{display:grid;grid-template-columns:3.5rem 1fr auto;align-items:center;gap:.75rem;padding:.5rem 0;
  border-bottom:1px solid color-mix(in srgb,currentColor 14%,transparent);font-variant-numeric:tabular-nums}
.pl .pic{width:3.5rem;height:3.5rem;border-radius:50%;overflow:hidden;background:var(--c)}
.pl .pic img{width:100%;height:100%;object-fit:cover;object-position:top}
.pl strong{display:block;font-size:1.0625rem;line-height:1.2}
.pl span{font-size:.875rem;opacity:.85}
.pl .bad{opacity:1;font-weight:700;color:light-dark(#b42318,#ff9b8f)}
.pl .end{text-align:right}.pl .end b{font:800 1.75rem/1 "Sofia Sans Extra Condensed",sans-serif;display:block}
.top3{display:grid;grid-template-columns:repeat(3,1fr);gap:.875rem;container-type:inline-size}
.pc{color:#fff;background:var(--c);border-radius:1rem;overflow:hidden;position:relative;min-width:0;font-variant-numeric:tabular-nums}
.pc .no{position:absolute;top:.25rem;left:.625rem;font:900 2.5rem/1 "Sofia Sans Extra Condensed",sans-serif;opacity:.9}
.pc img{display:block;width:100%;height:5.5rem;object-fit:contain;object-position:right bottom;position:relative}
.pc .txt{padding:.375rem .75rem .5rem;font-size:.8125rem;line-height:1.35;background:rgb(0 0 0/.32);position:relative}
.pc .txt strong{display:block;font:800 1.125rem/1.05 "Sofia Sans Extra Condensed",sans-serif}
@container (max-width:560px){.pc img{height:4rem}.pc .no{font-size:1.75rem;left:.375rem}.pc .txt{padding:.375rem;font-size:.6875rem}.pc .txt strong{font-size:1rem}}
.rnd{display:flex;gap:.5rem;flex-wrap:wrap}
.rnd>div{flex:1 1 6.5rem;display:grid;gap:.0625rem;color:#fff;background:#1d4ed8;border-radius:.625rem;padding:.4375rem .75rem;font-size:.75rem;font-variant-numeric:tabular-nums}
.rnd>div:last-child:not(:first-child){background:#ff8a3d;color:#1a0f05}
.rnd strong{font:900 1.125rem/1.05 "Sofia Sans Extra Condensed",sans-serif}
.rnd b{font-size:.8125rem;margin-top:.125rem}
.lt thead th small{display:block;font-weight:500;white-space:nowrap}
[class*="st-key-order-"] button{background:#ff8a3d;border:0;border-radius:2rem;padding-inline:.625rem .875rem;min-height:2rem;transition:background .12s}
[class*="st-key-order-"] button:is(:hover,:focus,:active){background:#ffa566}
[class*="st-key-order-"] button :is(p,span){color:#1a0f05;font-weight:700;white-space:nowrap}
.hp{display:inline-block;border-radius:.375rem;padding:.0625rem .4375rem;font-size:.75rem;font-weight:800;line-height:1.4}
.prof{color:#fff;background:var(--c);border-radius:1rem;overflow:hidden;display:grid;grid-template-columns:auto 1fr;align-items:end;
  font-variant-numeric:tabular-nums;container-type:inline-size}
.prof>img{height:7rem;width:9.625rem;object-fit:contain;object-position:bottom}
.prof .in{padding:.75rem 1rem}
.prof h2{color:#fff;font:900 1.75rem/1 "Sofia Sans Extra Condensed",sans-serif;padding:0;margin:0 0 .25rem}
.prof .nine{display:grid;grid-template-columns:repeat(9,1fr);gap:.5rem;margin-top:.5rem}
.prof .nine b{display:block;font:900 1.375rem/1 "Sofia Sans Extra Condensed",sans-serif}
.prof .nine span{font-size:.75rem;font-weight:600}
@media (max-width:900px){.prof{grid-template-columns:1fr}.prof>img{height:6rem;width:100%}.prof .nine{grid-template-columns:repeat(5,1fr)}.prof .in{background:rgb(0 0 0/.25)}}
/* what a trade does: before and after, small */
.fx{font-variant-numeric:tabular-nums}
.fx .big{display:flex;align-items:baseline;gap:.5rem;flex-wrap:wrap;font:900 1.75rem/1 "Sofia Sans Extra Condensed",sans-serif}
.fx .big span{font-size:1.125rem;opacity:.65}
.fx .up{color:light-dark(#15703c,#5fd694)}.fx .down{color:light-dark(#b42318,#ff9b8f)}
.fx p{margin:.25rem 0 .75rem;font-size:.875rem}
.fx .wks{display:flex;align-items:flex-end;gap:.25rem;height:5.5rem;margin-bottom:.25rem}
.fx .wks div{flex:1;min-width:0;text-align:center;font-size:.6875rem;height:100%;display:flex;flex-direction:column;justify-content:flex-end}
.fx .wks i{display:block;border-radius:.1875rem .1875rem 0 0;background:#2f6bff;position:relative}
.fx .wks .po i{background:#f2691d}
.fx .wks u{position:absolute;left:-1px;right:-1px;border-top:2px solid currentColor;text-decoration:none}
.fx .nine{display:grid;grid-template-columns:repeat(3,1fr);gap:.375rem;margin-top:.75rem}
.fx .nine div{border-radius:.5rem;padding:.3125rem .5rem;font-size:.8125rem;display:flex;justify-content:space-between;gap:.25rem;
  background:color-mix(in srgb,currentColor 8%,transparent)}
.fx .nine b.up,.fx .nine b.down{font-weight:800}
/* a suggested trade */
.sg{font-variant-numeric:tabular-nums}
.sg .swp{display:grid;grid-template-columns:1fr auto 1fr;gap:.5rem;align-items:center}
.sg .swp>b{color:#ff8a3d;font-size:1.25rem}
.sg .p{display:flex;align-items:center;gap:.5rem;font-size:.875rem;font-weight:700;line-height:1.15;margin:.1875rem 0;min-width:0}
.sg .foot{display:flex;justify-content:space-between;gap:.5rem;font-size:.8125rem;margin-top:.5rem}
.face{width:2.25rem;height:2.25rem;flex:none;border-radius:50%;overflow:hidden;background:var(--c);display:block}
.face img{width:100%;height:100%;object-fit:cover;object-position:top;display:block}
/* the numbers under a name stay on one line */
.prof .nine b{white-space:nowrap}
/* stats table, small like a box score; scrolls both ways, header and name column stay put */
.lt{overflow:auto;max-height:36rem;border-radius:.75rem;background:var(--lt);--lt:light-dark(#ffffff,#131417);font-variant-numeric:tabular-nums;
  --line:light-dark(#e3e7f1,#26282e)}
.lt:focus-visible{outline:2px solid #ff8a3d}
.lt table{border-collapse:separate;border-spacing:0;width:100%;margin:0;border:0}
.lt th,.lt td{border:0;border-bottom:1px solid var(--line);padding:.25rem .5rem;text-align:center;white-space:nowrap;background:var(--lt);
  font-size:.8125rem;line-height:1.2}
.lt tbody tr:last-child>*{border-bottom:0}
.lt thead th{position:sticky;top:0;z-index:2;font-size:.75rem;font-weight:600;padding:.5rem}
.lt thead th.on{color:light-dark(#a3480c,#ff8a3d)}
.lt .who{position:sticky;left:0;z-index:1;text-align:left;padding-left:.75rem}
.lt thead .who{z-index:3}
.lt .who>div{display:grid;grid-template-columns:1.125rem 1.75rem minmax(8rem,1fr);gap:.5rem;align-items:center;font-weight:400}
.lt .who b{font-size:.75rem;font-weight:600;text-align:right;opacity:.75}
.lt .face{width:1.75rem;height:1.75rem}
.lt .who strong{display:block;font-size:.8125rem;font-weight:600;overflow:hidden;text-overflow:ellipsis}
.lt small{display:block;font-size:.6875rem;font-weight:400;opacity:.75;color:var(--st-text-color,inherit)}
.lt .me>*{background:light-dark(#e4ecff,#16233f)}
.lt .who small{overflow:hidden;text-overflow:ellipsis}
.lt td span{display:block;font-weight:500}
.lt td.on{background:light-dark(#f4f6fb,#1c1e23)}
.lt td.hi span{color:light-dark(#1d4ed8,#86b4ff);font-weight:700}
.lt td.lo span{color:light-dark(#a83a08,#ff9d66);font-weight:700}
@media (max-width:640px){.lt{max-height:30rem}.lt th,.lt td{padding:.25rem .375rem}.lt .who{padding-left:.5rem}
  .lt .who>div{grid-template-columns:1rem 1.5rem 6.25rem;gap:.375rem}.lt .face{width:1.5rem;height:1.5rem}}
/* my nine categories, and my weeks */
.cats{display:grid;grid-template-columns:repeat(3,1fr);gap:.75rem;font-variant-numeric:tabular-nums}
.cats>div{border-radius:.875rem;padding:.75rem 1rem;color:#fff;background:var(--c)}
.cats .h{display:flex;justify-content:space-between;font-weight:700}
.cats .r{font:900 2.75rem/1 "Sofia Sans Extra Condensed",sans-serif;margin:.25rem 0 .5rem}
.cats .dots{display:flex;gap:.25rem}
.cats .dots i{flex:1;font:700 .75rem/1.375rem "Sofia Sans",sans-serif;text-align:center;border-radius:.25rem;background:rgb(255 255 255/.24)}
.cats .dots i.w{background:#fff;color:#0f1b3d}
@media (max-width:640px){.cats{grid-template-columns:repeat(2,1fr);gap:.5rem}.cats>div{padding:.625rem .75rem}.cats .dots{gap:.125rem}.cats .r{font-size:2.25rem}}
.wkl>div{display:grid;grid-template-columns:3rem minmax(8rem,1fr) auto minmax(0,2fr);gap:.875rem;align-items:center;padding:.5rem 0;
  border-bottom:1px solid color-mix(in srgb,currentColor 14%,transparent);font-variant-numeric:tabular-nums}
.wkl .face{width:3rem;height:3rem}
.wkl .sc{font:900 2rem/1 "Sofia Sans Extra Condensed",sans-serif;min-width:4rem;text-align:center}
.wkl small{display:block;font-size:.8125rem;opacity:.8}
.wkl .pills{display:flex;flex-wrap:wrap;gap:.25rem}
.wkl .pills i{font:700 .75rem/1.5rem "Sofia Sans",sans-serif;padding:0 .5rem;border-radius:1rem;border:1px solid color-mix(in srgb,currentColor 30%,transparent)}
.wkl .pills i.w{background:#1d4ed8;color:#fff;border-color:#1d4ed8}
.wkl .pills i.l{opacity:.7;text-decoration:line-through}
@media (max-width:640px){.wkl>div{grid-template-columns:2.5rem 1fr auto;gap:.5rem}.wkl .face{width:2.5rem;height:2.5rem}.wkl .pills{grid-column:1/-1;gap:.1875rem}
  .wkl .pills i{padding:0 .3125rem;font-size:.6875rem}}
</style>"""


def page(title: str, tab: str):
    """Page settings, shared style and the page tabs. Call first on every page."""
    st.set_page_config(page_title=title, page_icon=":material/sports_basketball:", layout="wide",
                       initial_sidebar_state="collapsed")
    st.html(STYLE)
    with st.container(horizontal=True, key="tabs", gap="small"):
        for path, label, icon in PAGES:
            with st.container(key="tab-on" if label == tab else f"tab-{label.lower()}", width="content"):
                st.page_link(path, label=label, icon=icon)


def order_button(bar, key: str, high: str, low: str) -> bool:
    """One button that says how the list is ordered and turns it around when clicked. True: `high` comes first."""
    state = f"order_{key}"
    down = st.session_state.setdefault(state, True)

    def turn():
        st.session_state[state] = not st.session_state[state]
    bar.button(high if down else low, icon=":material/arrow_downward:" if down else ":material/arrow_upward:",
               key=f"order-{key}", on_click=turn, help="Turn the order around")
    return down


def photo(player_id, width: int = 350) -> str:
    return f"{IMG}/headshots/nba/players/full/{int(player_id)}.png&w={width}&h={round(width * 0.73)}"


def logo(team: str, size: int = 96) -> str:
    code = {"UTA": "utah", "NOP": "no"}.get(team, team.lower())
    return f"{IMG}/teamlogos/nba/500/{code}.png&w={size}&h={size}"


def team_color(team: str) -> str:
    return TEAM_COLORS.get(team, ("#33415f",))[0]


def _rgb(c):
    return [int(c[i:i + 2], 16) for i in (1, 3, 5)]


def two_colors(left: str, right: str) -> tuple[str, str]:
    """A colour for each NBA team; the left one changes to its second colour when they look alike."""
    def far(a, b):
        return sum(abs(x - y) for x, y in zip(_rgb(a), _rgb(b)))
    a, b = TEAM_COLORS[left], TEAM_COLORS[right]
    if far(a[0], b[0]) >= 130:
        return a[0], b[0]
    return (a[1], b[0]) if far(a[1], b[0]) >= far(a[0], b[1]) else (a[0], b[1])


def court_html(chance_left: float, height: int = 150) -> str:
    """A court seen from above. The ball nears the right basket as the left side gets closer to winning,
    and the two sides' colours meet at the ball."""
    h, mid = height, height / 2
    key, arc = h * 0.17, h * 0.42
    x = 70 + 800 * min(max(chance_left, 0.0), 1.0)
    side = (f'<rect x="8" y="{mid - key}" width="150" height="{2 * key}"/><path d="M158 {mid - key * .7}a{key * .7} {key * .7} 0 0 1 0 {key * 1.4}"/>'
            f'<path d="M8 {mid - arc}H90A{arc * 1.9} {arc} 0 0 1 90 {mid + arc}H8"/><circle cx="44" cy="{mid}" r="7"/>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 940 {h}"><g fill="none" stroke="#fff" stroke-width="3" opacity=".5">'
            f'<rect x="8" y="6" width="924" height="{h - 12}"/><path d="M470 6V{h - 6}"/><circle cx="470" cy="{mid}" r="{h * .24}"/>{side}'
            f'<g transform="matrix(-1 0 0 1 940 0)">{side}</g></g>'
            f'<g transform="translate({x:.0f} {mid})"><circle r="{h * .17}" fill="#ff8a3d" stroke="#0f1b3d" stroke-width="3"/>'
            f'<g fill="none" stroke="#0f1b3d" stroke-width="3" transform="scale({h * .17 / 25})"><path d="M-25 0H25M0-25V25M-17-18Q-5 0-17 18M17-18Q5 0 17 18"/></g></g></svg>')
    # st.html drops inline svg, so it goes in as an image
    return f'<div class="floor" style="--ball:{x / 9.4:.1f}%"><img class="court" src="data:image/svg+xml,{quote(svg)}" alt=""></div>'


def scoreboard_html(left: dict, right: dict, score: str, note: str, chance_left: float, colors=(MINE, THEIRS),
                    foot: tuple[str, str] | None = None, now: tuple[int, int, int] | None = None) -> str:
    """left / right: name, sub (small line), img (photo url or None). `foot` replaces the two chances at the bottom.
    `now` is a live score (won, lost, tied): the ball follows it, in the middle when level, instead of the chance to win."""
    def who(s, side):
        img = f'<img class="face" src="{escape(s["img"])}" alt="">' if s.get("img") else ""
        return f'<div class="who {side}">{img}<div class="name">{escape(s["name"])}<small>{escape(s.get("sub", ""))}</small></div></div>'
    def pct(p):
        return "under 1%" if p < 0.01 else "over 99%" if p > 0.99 else f"{p:.0%}"
    ball = (now[0] + now[2] / 2) / sum(now) if now else chance_left
    foot = foot or (f"{pct(chance_left)} chance to win", f"{pct(1 - chance_left)} chance to win")
    return (f'<div class="sb" style="--a:{colors[0]};--b:{colors[1]}"><div class="row">{who(left, "")}'
            f'<div class="score">{escape(score)}<small>{escape(note)}</small></div>{who(right, "r")}</div>'
            f'{court_html(ball, 84)}<div class="odds"><span>{escape(foot[0])}</span>'
            f'<span>{escape(foot[1])}</span></div></div>')


def game_card_html(away: str, home: str, score: tuple[int, int], home_win: float, foot: tuple[str, str]) -> str:
    a, b = two_colors(away, home)
    less = (" less", "") if home_win >= 0.5 else ("", " less")
    return (f'<div class="gc" style="--a:{a};--b:{b}"><div class="top"><img class="logo" src="{escape(logo(away))}" alt="">'
            f'<div class="{less[0]}"><b>{score[0]}</b><span>{away} {1 - home_win:.0%}</span></div>'
            f'<div class="r{less[1]}"><b>{score[1]}</b><span>{home} {home_win:.0%}</span></div>'
            f'<img class="logo" src="{escape(logo(home))}" alt=""></div>{court_html(1 - home_win, 110)}'
            f'<div class="foot"><span>{escape(foot[0])}</span><span>{escape(foot[1])}</span></div></div>')


def versus_html(rows: list[dict], colors=(MINE, THEIRS), cut_after: int | None = None, cut_text: str = "") -> str:
    """rows: label, note, left, right (texts), left_note, right_note, share (0-1, the left side's part of the bar),
    lead ("left", "right" or None)."""
    out = []
    for i, r in enumerate(rows):
        def val(side):
            up, small = " up" if r.get("lead") == side else "", r.get(f"{side}_note", "")
            return (f'<div class="v{up}{" r" if side == "right" else ""}">{escape(r[side])}'
                    + (f"<small>{escape(small)}</small>" if small else "") + "</div>")
        share = min(max(r["share"], 0.02), 0.98) * 100
        out.append(f'<div class="cat">{val("left")}<div class="label">{escape(r["label"])}<div class="bar" aria-hidden="true">'
                   f'<i style="width:{share:.0f}%;background:{colors[0]};box-shadow:0 0 0 1px rgb(255 255 255/.35)"></i>'
                   f'<i style="flex:1;background:{colors[1]};box-shadow:0 0 0 1px rgb(255 255 255/.35)"></i></div>'
                   f'<small>{escape(r.get("note", ""))}</small></div>{val("right")}</div>')
        if cut_after == i + 1:
            out.append(f'<div class="cut">{escape(cut_text)}</div>')
    return f'<div class="vs">{"".join(out)}</div>'


def player_rows_html(rows: list[dict]) -> str:
    """rows: id, name, team, sub, health ("" when fine), value, unit."""
    return "".join(
        f'<div class="pl"><div class="pic" style="--c:{team_color(r["team"])}"><img src="{escape(photo(r["id"], 130))}" alt="" loading="lazy"></div>'
        f'<div><strong>{escape(r["name"])}</strong><span>{escape(r["team"])}{", " if r["sub"] else ""}{escape(r["sub"])}</span>'
        + (f' <span class="bad">{escape(r["health"])}</span>' if r.get("health") else "")
        + f'</div><div class="end"><b>{escape(r["value"])}</b><span>{escape(r["unit"])}</span></div></div>' for r in rows)


def health_html(label: str) -> str:
    """Coloured tag like ESPN's; nothing for a healthy player."""
    if label == "Healthy":
        return ""
    return f'<span class="hp" style="background:{COLORS[label]};color:{"#1a0f05" if label in DARK_TEXT else "#fff"}">{escape(label)}</span> '


def top_players_html(rows: list[dict]) -> str:
    """rows: rank, id, name, team, line, health."""
    return '<div class="top3">' + "".join(
        f'<div class="pc" style="--c:{team_color(r["team"])}"><div class="no">{r["rank"]}</div>'
        f'<img src="{escape(photo(r["id"], 420))}" alt=""><div class="txt"><strong>{escape(r["name"])}</strong>{health_html(r["health"])}'
        f'{escape(r["team"])}, {escape(r["line"])}</div></div>' for r in rows) + "</div>"


def profile_html(player_id, name: str, team: str, line: str, stats: list[tuple[str, str]], health: str = "Healthy", news: str = "") -> str:
    return (f'<div class="prof" style="--c:{team_color(team)}"><img src="{escape(photo(player_id, 600))}" alt="">'
            f'<div class="in"><h2>{escape(name)}</h2>{health_html(health)}{escape(line)}{"<br>" if news else ""}{escape(news)}<div class="nine">'
            + "".join(f"<div><b>{escape(v)}</b><span>{escape(k)}</span></div>" for k, v in stats) + "</div></div></div>")


def face_html(player_id, team: str) -> str:
    """Round photo on the colour of the player's NBA team."""
    img = f'<img src="{escape(photo(player_id, 130))}" alt="" loading="lazy">' if player_id is not None else ""
    return f'<span class="face" style="--c:{team_color(team)}">{img}</span>'


def logo_html(team: str) -> str:
    return f'<span class="face" style="--c:#fff"><img src="{escape(logo(team))}" alt="" loading="lazy" style="object-fit:contain;padding:.125rem"></span>'


def person_html(player_id, team: str, text: str) -> str:
    return f'<div class="p">{face_html(player_id, team)}{escape(text)}</div>'


def signed(points: float) -> tuple[str, str]:
    """(text, class) of a change in percentage points."""
    n = round(points * 100)
    return f"{n:+d}" if n else "0", "up" if n > 0 else "down" if n < 0 else ""


def effect_html(before: float, after: float, sentence: str, weeks: list[dict], cats: list[tuple[str, float]]) -> str:
    """weeks: label, title, before, after, playoff. cats: name and change in chance."""
    text, tone = signed(round(after, 2) - round(before, 2))  # matches the two rounded numbers next to it
    big = f"{before:.0%} → {after:.0%}<span>{text}% win chance</span>" if weeks else f"{before:.0%}<span>win chance</span>"
    bars = "".join(
        f'<div class="{"po" if w["playoff"] else ""}" title="{escape(w["title"])}">'
        f'<i style="height:{w["after"] * 70:.0f}%"><u style="bottom:{100 * w["before"] / max(w["after"], 0.01):.0f}%"></u></i>'
        f'{escape(w["label"])}</div>' for w in weeks)
    nine = "".join(f'<div>{escape(c)}<b class="{signed(d)[1]}">{signed(d)[0]}</b></div>' for c, d in cats)
    return (f'<div class="fx"><div class="big {tone}">{big}</div>'
            f'<p>{escape(sentence)}</p><div class="wks">{bars}</div><div class="nine">{nine}</div></div>')


def suggestion_html(give: list[dict], get: list[dict], gain: float, foot: str) -> str:
    """Players are dicts with id, name, team."""
    def side(ps):
        return "<div>" + "".join(person_html(p["id"], p["team"], p["name"]) for p in ps) + "</div>"
    text, tone = signed(gain)
    return (f'<div class="sg fx"><div class="swp">{side(give)}<b>⇄</b>{side(get)}</div>'
            f'<div class="foot"><b class="{tone}">{text}% win chance</b><span>{escape(foot)}</span></div></div>')


def rounds_html(rows: list[dict]) -> str:
    """Playoff rounds as cards. rows: label, dates, weeks, games (None to leave out)."""
    return '<div class="rnd">' + "".join(
        f'<div><strong>{escape(r["label"])}</strong><span>{escape(r["dates"])}</span><span>{escape(r["weeks"])}</span>'
        + (f'<b>{r["games"]} games</b>' if r["games"] is not None else "") + "</div>" for r in rows) + "</div>"


def table_html(columns: list[tuple[str, str]], rows: list[dict], chosen: str, high_first: bool = True, first: str = "Team", label: str = "League table") -> str:
    """columns: key and heading (a second line is shown small). rows: place, star (player id), team (his NBA team), name, sub, me, logo (an NBA team, instead of a player), and
    cells: key -> (value, small line, "hi" / "lo" / ""). `chosen` is the column the table is ranked by,
    `high_first` the direction of the arrow in its heading."""
    arrow = " ▼" if high_first else " ▲"
    head = "".join(f'<th scope="col" class="{"on" if k == chosen else ""}">{escape(label.partition(NL)[0])}{arrow if k == chosen else ""}'
                   + (f"<small>{escape(label.partition(NL)[2])}</small>" if NL in label else "") + "</th>" for k, label in columns)
    body = ""
    for r in rows:
        cells = ""
        for k, _ in columns:
            value, small, tone = r["cells"][k]
            cells += (f'<td class="{tone}{" on" if k == chosen else ""}"><span>{escape(value)}'
                      + (f"<small>{escape(small)}</small>" if small else "") + "</span></td>")
        body += (f'<tr class="{"me" if r["me"] else ""}"><th scope="row" class="who"><div><b>{r["place"]}</b>'
                 f'{logo_html(r["logo"]) if r.get("logo") else face_html(r["star"], r["team"])}<div><strong>{escape(r["name"])}</strong>'
                 f'<small>{escape(r["sub"])}</small></div></div></th>{cells}</tr>')
    return (f'<div class="lt" tabindex="0" role="region" aria-label="{escape(label)}"><table><thead><tr><th scope="col" class="who">{escape(first)}</th>'
            f'{head}</tr></thead><tbody>{body}</tbody></table></div>')


def category_cards_html(rows: list[dict]) -> str:
    """rows: name, record, place, results (list of W / L / T), color."""
    return '<div class="cats">' + "".join(
        f'<div style="--c:{r["color"]}"><div class="h"><span>{escape(r["name"])}</span><span>{escape(r["place"])}</span></div>'
        f'<div class="r">{escape(r["record"])}</div><div class="dots">'
        + "".join(f'<i class="{x.lower()}" title="Week {w}">{x}</i>' for w, x in r["results"]) + "</div></div>" for r in rows) + "</div>"


def weeks_html(rows: list[dict]) -> str:
    """rows: star, team, name, sub, score, cats (list of (name, W / L / T, tooltip))."""
    return '<div class="wkl">' + "".join(
        f'<div>{face_html(r["star"], r["team"])}<div><strong>{escape(r["name"])}</strong><small>{escape(r["sub"])}</small></div>'
        f'<div class="sc">{escape(r["score"])}</div><div class="pills">'
        + "".join(f'<i class="{x.lower()}" title="{escape(tip)}">{escape(c)}</i>' for c, x, tip in r["cats"])
        + "</div></div>" for r in rows) + "</div>"


def nba_code(team_id) -> str:
    return PRO_TEAMS.get(int(team_id), "FA")
