"""A finished week on the matchup page: the real score, the nine categories, and what the players did."""
import json

import pandas as pd
import streamlit as st

from . import store, ui
from .app_data import DATA_ROOT
from .config import CATEGORIES, RAW_STATS
from .home_view import matchup_name, value
from .players import ordered_categories
from .season import weekly_scores


def result(snap: dict, me: int, opp: int, week: int) -> tuple[tuple[int, int, int], list[dict]] | None:
    """((won, lost, tied), rows for `ui.versus_html`, my wins first) from ESPN's totals for the week."""
    w = weekly_scores(snap)
    w = w[w["matchup_period"] == week].set_index("team_id") if not w.empty else w
    if me not in w.index or opp not in w.index:
        return None
    ids = snap["meta"]["category_ids"]
    fewer = {CATEGORIES[i]["name"] for i in ids if CATEGORIES[i].get("lower_is_better")}
    rows = []
    for c in ordered_categories(ids):
        a, b = w.at[me, c], w.at[opp, c]
        tied = pd.isna(a) or pd.isna(b) or a == b
        won = not tied and (a < b) == (c in fewer)
        share = 0.5 if pd.isna(a) or pd.isna(b) or a + b == 0 else a / (a + b)
        rows.append({"label": matchup_name(c) + (" (fewer wins)" if c in fewer else ""), "share": 1 - share if c in fewer else share,
                     "left": value(a, c.endswith("%")), "right": value(b, c.endswith("%")),
                     "note": "tied" if tied else "you won" if won else "they won",
                     "lead": None if tied else "left" if won else "right"})
    count = tuple(sum(r["lead"] == side for r in rows) for side in ("left", "right", None))
    return count, sorted(rows, key=lambda r: ["left", None, "right"].index(r["lead"]))


@st.cache_data(show_spinner=False, max_entries=30)
def daily_lineups(days: tuple[int, ...], season: int, until: str) -> dict[int, dict[int, tuple[int, int]]]:
    """Scoring period -> player -> (fantasy team, lineup slot), from the snapshot of that day (or the closest one stored)."""
    stored = {}
    for day in store.list_snapshots(DATA_ROOT):
        meta = json.loads((store.snapshot_dir(day, DATA_ROOT) / "meta.json").read_text())
        if day <= until and meta.get("season") == season and meta.get("current_scoring_period"):
            stored[int(meta["current_scoring_period"])] = day
    out, seen = {}, {}
    for d in days:
        day = stored[min(stored, key=lambda p: (abs(p - d), p))] if stored else None
        if day and day not in seen:
            r = pd.read_parquet(store.snapshot_dir(day, DATA_ROOT) / "rosters.parquet", columns=["player_id", "team_id", "lineup_slot"])
            seen[day] = dict(zip(r["player_id"], zip(r["team_id"], r["lineup_slot"])))
        out[d] = seen.get(day, {})
    return out


def daily_rosters(days: tuple[int, ...], season: int, until: str) -> dict[int, dict[int, int]]:
    """Scoring period -> player -> fantasy team."""
    return {d: {p: team for p, (team, _) in players.items()} for d, players in daily_lineups(days, season, until).items()}


def player_weeks(snap: dict, days: list[int]) -> pd.DataFrame:
    """Per fantasy team and player: games and summed stats on the days he was on that team, bench included."""
    season = snap["meta"]["season"]
    logs = snap.get("nba_game_logs", snap["game_logs"])
    logs = logs[(logs["season"] == season) & logs["scoring_period"].isin(days)]
    rosters = daily_rosters(tuple(days), season, snap["day"])
    logs = logs.assign(team_id=[rosters[d].get(p) for d, p in zip(logs["scoring_period"], logs["player_id"])]).dropna(subset=["team_id"])
    g = logs.groupby(["team_id", "player_id"])
    return g[RAW_STATS].sum().assign(games=g.size()).reset_index()


def show(sim, snap: dict, me: int, opp: int, week: int, days: list[int], scheduled: bool, stars: dict) -> bool:
    """Draws the whole page for a finished week. False when there is no result stored for it."""
    found = result(snap, me, opp, week)
    if found is None:
        return False
    (won, lost, tied), rows = found
    names = snap["teams"].set_index("team_id")["name"].to_dict()
    first, last = sim.dates[min(days)], sim.dates[max(days)]
    ends = ("Won", "Lost") if won > lost else ("Lost", "Won") if won < lost else ("Tied", "Tied")
    st.html(ui.scoreboard_html(
        {"name": names[me], "sub": "", "img": stars[me]}, {"name": names[opp], "sub": "", "img": stars[opp]},
        f"{won} – {lost}", f"Week {week}, final" + (f", {tied} tied" if tied else ""),
        (won + tied / 2) / len(rows), foot=ends))
    draw = f", with {tied} tied" if tied else ""
    if scheduled:
        st.title("You won this week" if won > lost else "You lost this week" if won < lost else "This week ended in a tie")
        st.markdown(f"{names[me]} {won}, {names[opp]} {lost} in categories{draw}. {first:%B} {first.day} to {last:%B} {last.day}.")
    else:
        st.title("You would have won" if won > lost else "You would have lost" if won < lost else "It would have been a tie")
        st.markdown(f"You didn't play {names[opp]} in week {week}. On that week's totals it would have been {won}–{lost}{draw}.")
    st.html(ui.versus_html(rows))

    st.header("What the players did")
    st.caption("Totals for the week while the player was on the team. Bench games are included, so they can add up to "
               "more than the team's score.")
    done = player_weeks(snap, days)
    info = pd.concat([snap["players"], snap["nba_players"]] if "nba_players" in snap else [snap["players"]])
    info = info.drop_duplicates("player_id").set_index("player_id")
    for col, team in zip(st.columns(2, gap="large"), (me, opp)):
        col.subheader(names[team])
        col.html(ui.player_rows_html([
            {"id": int(r.player_id), "name": info.at[r.player_id, "name"], "team": info.at[r.player_id, "pro_team"],
             "sub": f"{r.PTS:.0f} pts, {r.REB:.0f} reb, {r.AST:.0f} ast, {r.STL:.0f} stl, {r.BLK:.0f} blk", "health": "",
             "value": str(r.games), "unit": "game" if r.games == 1 else "games"}
            for r in done[done["team_id"] == team].sort_values("PTS", ascending=False).itertuples() if r.player_id in info.index]))
    return True
