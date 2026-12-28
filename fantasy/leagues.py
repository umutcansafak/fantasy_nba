"""More ESPN leagues on the same site, each with its own seven pages under its own address.

`leagues.json` in the project's folder lists them: [{"league": "123456", "team": 4}]. The daily run collects each one into
data/leagues/espn-<number> and builds it into <site>/espn-<number>/. The main league stays the one in LEAGUE_ID.
A league that can't be read is skipped with a warning, so it never stops the main one.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

from . import store
from .config import ROOT

LIST = ROOT / "leagues.json"
FOLDER = ROOT / "data" / "leagues"


def extra() -> list[dict]:
    """[{id, league, team}] from leagues.json."""
    if not LIST.exists():
        return []
    return [{"id": f"espn-{int(x['league'])}", "league": str(int(x["league"])), "team": int(x["team"])} for x in json.loads(LIST.read_text(encoding="utf-8"))]


def _run(module: str, league: dict, *args) -> bool:
    env = {**os.environ, "LEAGUE_ID": league["league"], "TEAM_ID": str(league["team"]), "DATA_DIR": str(FOLDER / league["id"])}
    done = subprocess.run([sys.executable, "-m", module, "--only", *args], env=env, cwd=ROOT).returncode == 0
    if not done:
        print(f"WARNING: league {league['league']} from leagues.json was skipped ({module})")
    return done


def collect():
    for x in extra():
        _run("fantasy.collect", x)


def build(out: Path, n_sims: int):
    for x in published():
        _run("fantasy.report", x, "--out", str((out / x["id"]).resolve()), "--sims", str(n_sims))


def published() -> list[dict]:
    """The extra leagues that have been collected, so their pages exist."""
    return [x for x in extra() if store.list_snapshots(FOLDER / x["id"])]


def place(n: int) -> str:
    return f"{n}{'th' if 10 < n % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def row(snap: dict) -> str:
    """What `web/leagues.js` needs: which league this page belongs to, and every league with pages, the main one first."""
    here = store.DATA_DIR.name if store.DATA_DIR.parent == FOLDER else ""

    def entry(key, s):
        return {"id": key, "name": s["meta"].get("league_name") or "Fantasy NBA", "me": str(s["meta"]["team_id"]),
                "number": s["meta"].get("league_id") or "",
                "teams": {str(t.team_id): f"{t.name}, {place(int(t.playoff_seed))}" for t in s["teams"].itertuples(index=False)}}
    everyone = [entry("", store.load_snapshot(root=ROOT / "data") if here else snap)]
    everyone += [entry(x["id"], snap if x["id"] == here else store.load_snapshot(root=FOLDER / x["id"])) for x in published()]
    return json.dumps({"here": here, "season": snap["meta"]["season"], "leagues": everyone}, ensure_ascii=False).replace("<", "\\u003c")
