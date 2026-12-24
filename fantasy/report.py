"""Builds the GitHub Pages site: `python -m fantasy.report [--out site]`.

The seven main pages come from `pages_site.py`; this adds the league view, the trade lab and `daily.json`.
"""
import argparse
import html
from datetime import datetime
from pathlib import Path

from . import daily, lab_page, league_page, leagues, pages_site, store
from .config import ROOT
from .projection import Simulator, next_matchup_period

esc = html.escape

# look of the league view and the trade lab
CSS = """
:root{--bg:#fcfcfb;--card:#ffffff;--ink:#0b0b0b;--ink2:#52514e;--muted:#6f6e69;--line:#e6e5e0;
--me:#2a78d6;--opp:#eb6834;--pw:#2a78d6;--pl:#e34948;--ps:#8a8984;--win:#1f7a3d;--loss:#b3261e;--swing:#8a5a00;color-scheme:light}
@media (prefers-color-scheme:dark){:root{--bg:#121211;--card:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;
--muted:#9b9a92;--line:#2f2f2c;--me:#3987e5;--opp:#d95926;--pw:#3987e5;--pl:#e66767;--win:#6cc287;--loss:#f08b84;--swing:#e3b04b;color-scheme:dark}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1120px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:28px;margin:0 0 4px}h2{font-size:21px;margin:40px 0 2px}h3{font-size:16px;margin:28px 0 8px}
.vs{color:var(--muted);font-weight:400}.muted{color:var(--muted)}
.kpis{display:flex;flex-wrap:wrap;gap:12px;margin:16px 0}
.kpis div{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 16px;min-width:150px;flex:1}
.kpis span{display:block;color:var(--ink2);font-size:13px}.kpis b{font-size:28px}.kpis small{font-size:15px;color:var(--muted)}
.focus{margin:8px 0}.legend{font-size:13px;color:var(--ink2)}
.sw{display:inline-block;width:10px;height:10px;border-radius:50%;margin:0 5px 0 10px;vertical-align:-1px}
.sw.me{background:var(--me)}.sw.opp{background:var(--opp)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}
.card{margin:0;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px 4px}
.card figcaption{display:flex;gap:8px;align-items:center;font-size:14px}
.pill{font-size:12px;padding:1px 8px;border-radius:99px;border:1px solid currentColor}
.likely-win{color:var(--win)}.likely-loss{color:var(--loss)}.swing{color:var(--swing)}
svg{width:100%;height:auto;display:block;overflow:visible}
.grid line,.chart line{stroke:var(--line);stroke-width:1}
.tick{fill:var(--muted);font-size:11px}.lab{fill:var(--ink2);font-size:12px}.val{fill:var(--ink);font-size:11px;font-weight:600}
.me .band{fill:var(--me);opacity:.32}.opp .band{fill:var(--opp);opacity:.32}
.me .dot,.me .bar{fill:var(--me)}.opp .dot,.opp .bar{fill:var(--opp)}
.dot{stroke:var(--card);stroke-width:2}.hit{fill:transparent}
g:hover .band{opacity:.5}
.chart{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px}
details{margin:12px 0}summary{cursor:pointer;color:var(--ink2)}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px;margin-top:8px}
th,td{text-align:left;padding:6px 10px;border-bottom:1px solid var(--line);white-space:nowrap}
th{color:var(--ink2);font-weight:600}td:nth-child(n+3){font-variant-numeric:tabular-nums}
footer{margin-top:48px;color:var(--muted);font-size:13px}
.status{list-style:none;padding:0;margin:8px 0 16px}.status li{margin:2px 0}
.split{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:16px;align-items:start}
.zone{fill:var(--ps);opacity:.14}.dot.pw{fill:var(--pw)}.dot.pl{fill:var(--pl)}.dot.ps{fill:var(--ps)}
.kpis div small.muted{display:block;font-size:12px}
[hidden]{display:none!important}
.heat td.z{text-align:center;font-variant-numeric:tabular-nums;min-width:52px}.heat th{text-align:center}.heat th:first-child{text-align:left}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden;margin:4px 0 8px}
.seg button{background:var(--card);color:var(--ink2);border:0;padding:6px 12px;font:inherit;font-size:13px;cursor:pointer}
.seg button.on{background:var(--ink);color:var(--bg)}
nav.top{display:flex;flex-wrap:wrap;gap:8px 16px;margin-bottom:16px;font-size:14px}nav.top a{color:var(--ink2)}nav.top a.on{color:var(--ink);font-weight:600}
"""


def report_weeks(meta) -> list[tuple[int, str]]:
    """The live week (+ next week's preview), or just the coming week once the live one is over."""
    cur, nxt = meta.get("current_matchup_period"), next_matchup_period(meta)
    if cur and nxt == cur:
        return [(cur, "This week")] + ([(cur + 1, "Next week")] if cur + 1 in meta["matchup_periods"] else [])
    return [(nxt, "Next week")]


def nav(active: str) -> str:
    links = [(name, label) for name, label, _ in pages_site.PAGES] + [("league", "League view"), ("lab", "Trade lab")]
    return '<nav class="top">' + "".join(
        f'<a href="{key}.html"{" class=on" if key == active else ""}>{label}</a>' for key, label in links) + "</nav>"


def build(out: Path, n_sims: int = 5000) -> Path:
    snap = store.load_snapshot()
    meta, me_id = snap["meta"], snap["meta"].get("team_id")
    if me_id is None or snap["rosters"].empty or snap["matchups"].empty:
        raise SystemExit("The site needs a real league: set LEAGUE_ID and TEAM_ID, then run `python -m fantasy.collect`.")
    pages_site.build(snap, out, n_sims)
    sim = Simulator(snap, n_sims=n_sims)
    name = esc(meta.get("league_name") or "Fantasy NBA")
    updated = datetime.fromisoformat(meta["collected_at"]).strftime("%a %b %d, %Y %H:%M ET")
    weeks = [w for w in (league_page.week_data(sim, snap, mp, title) for mp, title in report_weeks(meta)) if w]
    (out / "league.html").write_text(league_page.render(name, updated, me_id, snap["teams"], weeks, CSS, nav("league")), encoding="utf-8")
    (out / "lab.html").write_text(lab_page.render(name, updated, lab_page.build_data(sim, snap, me_id), CSS, nav("lab")), encoding="utf-8")
    daily.write(sim, snap, me_id, store.DATA_DIR, out)
    return out / "index.html"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=ROOT / "site")
    ap.add_argument("--sims", type=int, default=5000)
    ap.add_argument("--only", action="store_true", help="leave out the leagues in leagues.json")
    args = ap.parse_args()
    print(build(args.out, args.sims))
    if not args.only:
        leagues.build(args.out, args.sims)


if __name__ == "__main__":
    main()
