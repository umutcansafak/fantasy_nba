"""End-to-end check without a league: `python -m tests.smoke_test [data_root]`.

Snake-drafts two fake 13-man teams from a public-pool snapshot (collect --public)
and projects a matchup week between them.
"""
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from fantasy.outlook import SeasonOutlook
from fantasy.season import rank_teams
from fantasy.title_odds import bracket, returns, title_odds
from fantasy import periods, store
from fantasy.config import RAW_STATS
from fantasy.demo import demo_league
from fantasy.home_view import advice, board_rows, chance, headline, situation
from fantasy.forecast import chance_over, likely_range, record, results, season_forecast
from fantasy.lineup import fill_lineup
from fantasy.nba_players import stats_table, week_players
from fantasy.ui import TEAM_COLORS, scoreboard_html, two_colors, versus_html
from fantasy.projection import Simulator, compare, next_matchup_period


def test_lineup():
    # PG-only player and a G-eligible player competing for PG + G slots: both must start.
    slots = [0, 5]
    picked = fill_lineup([(1, 9.0, [0, 5]), (2, 5.0, [0]), (3, 1.0, [1])], slots)
    assert picked == {1, 2}, picked
    # More candidates than slots: lowest value sits.
    picked = fill_lineup([(1, 3.0, [11]), (2, 2.0, [11]), (3, 1.0, [11])], [11, 11])
    assert picked == {1, 2}, picked


def luminance(color):
    channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def test_home_view():
    p = [0.97, 0.6, 0.5, 0.45, 0.4, 0.3, 0.2, 0.1, 0.03]
    cats = pd.DataFrame({
        "category": ["PTS", "BLK", "TO", "3PM", "FG%", "AST", "STL", "FT%", "REB"], "p_win": p,
        "status": ["Locked"] + ["Swing"] * 4 + ["Leaning loss"] * 2 + ["Lost"] * 2,
        "pct": [False] * 4 + [True] + [False] * 2 + [True, False],
        "lower_is_better": [False, False, True] + [False] * 6,
        "me_now": [1.0] * 8 + [None], "opp_now": [2.0] * 9, "leader": ["opp"] * 9, "me_final": [1.0] * 9, "opp_final": [2.0] * 9})
    rows = board_rows(cats.sample(frac=1, random_state=0), show_now=True)
    html = versus_html(rows, cut_after=5, cut_text="Win 5 to take the week")
    # sorted best to worst, with the line under the fifth of nine
    assert html.index("PTS") < html.index("FG%") < html.index("Win 5 to take the week") < html.index("AST") < html.index("Rebounds")
    assert "left_note" in rows[0] and "left_note" not in board_rows(cats, show_now=False)[0]
    evil = {"name": "<b>Them</b>", "sub": "", "img": None}  # team names are user-written
    assert "<b>Them" not in scoreboard_html(evil, evil, "3-6", "", 0.4)
    level = scoreboard_html(evil, evil, "4-4", "", 0.21, now=(4, 4, 1))  # the ball follows the score, the text keeps the odds
    assert "--ball:50.0%" in level and "21% chance to win" in level
    for a in TEAM_COLORS:  # white text stays readable on every team's half, and the halves differ
        for b in TEAM_COLORS:
            if a != b:
                x, y = two_colors(a, b)
                assert x != y and all(1.05 / (luminance(c) + 0.05) >= 4.5 for c in (x, y)), (a, b)
    assert [t for t, _ in advice(cats)] == ["Work on these", "Going your way", "Leave these"]
    assert advice(cats)[0][1].startswith("BLK, TO, 3PM and FG%.")
    # only three good or close ones: the next best two are still needed to reach five
    behind = cats.assign(status=["Locked", "Swing", "Swing"] + ["Leaning loss"] * 6)
    assert advice(behind)[0][1].startswith("BLK, TO, 3PM and FG%.")
    assert (chance(0.0), chance(0.5), chance(1.0)) == ("<1%", "50%", ">99%")
    assert len({headline(x) for x in (0.95, 0.7, 0.5, 0.2, 0.05)}) == 5
    assert situation("Them", 0.26, (3, 6, 0), 5).startswith("Them leads you 6–3 in categories.")
    assert situation("Them", 0.012, (1, 8, 0), 1).endswith("Today is the last day. From here you would win about 1 time out of 100.")
    assert "behind" not in headline(0.2, started=False)


def test_stats_table(snap):
    cats = ["PTS", "REB", "AST", "STL", "BLK", "3PM", "FG%", "FT%", "TO"]
    players = snap.get("nba_players", snap["players"])
    avg, tot = (stats_table(players, cats, totals=t).set_index("player_id") for t in (False, True))
    assert avg.index.is_unique and set(avg.index) == set(tot.index) and (avg["GP"] > 0).all()
    assert ((avg["PTS"] * avg["GP"]).round() - tot["PTS"]).abs().max() <= 1
    assert avg["FG%"].dropna().between(0, 100).all() and avg["FG%"].equals(tot["FG%"].reindex(avg.index))
    logs = snap.get("nba_game_logs", snap["game_logs"])
    season, days = snap["meta"]["season"], [1, 2, 3, 4, 5, 6]
    week = stats_table(week_players(players, logs, season, days), cats, totals=True).set_index("player_id")
    raw = logs[(logs["season"] == season) & logs["scoring_period"].isin(days)].groupby("player_id")
    assert (week["PTS"] == raw["PTS"].sum().reindex(week.index)).all()
    assert (week["GP"] == raw.size().reindex(week.index)).all()


def test_forecast(snap, root):
    """Forecasts exist for every game, add up, are calibrated enough to beat a coin, and never look ahead."""
    if not {"nba_games", "nba_game_logs", "nba_players"} <= set(snap):
        return
    status = store.injury_history(root, snap["meta"]["season"])
    games, players = season_forecast(snap, status)
    assert len(games) == len(snap["nba_games"]) and games["home_win"].between(0, 1).all()
    assert ((games["home_PTS"] - games["away_PTS"]) - games["margin"]).abs().max() < 1e-6
    team = (players[RAW_STATS].mul(players["chance"], axis=0)).groupby([players["game_id"], players["team"]]).sum()
    home = team.loc[list(zip(games["game_id"], games["home"]))]
    assert (home["PTS"].to_numpy() - games["home_PTS"].to_numpy()).max() < 1e-6
    assert (home["MIN"].to_numpy() <= 240.01).all() and players["chance"].between(0, 1).all()
    done = record(games, results(snap))
    assert len(done) < 200 or done["right"].mean() > 0.55
    # hiding everything from day 30 on must not change the forecasts up to day 30
    logs = snap["nba_game_logs"]
    past = {**snap, "nba_game_logs": logs[logs["scoring_period"] < 30]}
    early, _ = season_forecast(past, {d: s for d, s in status.items() if d <= 30}, range(1, 31))
    full = games[games["period"] <= 30]
    assert np.allclose(early["margin"], full["margin"]) and np.allclose(early["total"], full["total"])
    assert abs(chance_over("PTS", 20, 19.5) - 0.48) < 0.05 and chance_over("AST", 5, 2.5) > chance_over("AST", 5, 7.5)
    low, high = likely_range("PTS", 20)
    assert low < 20 < high


def test_periods():
    """Quarters add up to the half, chances add up to one, and an even game favours nobody."""
    p = periods.expected(6, 230)
    assert abs(p["h1"][0] - p["q1"][0] - p["q2"][0]) < 1e-9 and abs(sum(p[f"q{i}"][0] for i in range(1, 5)) - 6) < 1e-9
    even, strong = periods.together(0), periods.together(10)
    assert abs(sum(strong["double"].values()) - 1) < 1e-9 and strong["double"]["HH"] > strong["double"]["AA"]
    assert abs(even["double"]["HH"] - even["double"]["AA"]) < 0.01 and strong["sweep"][0] > strong["sweep"][1]
    assert all(abs(sum(v) - 1) < 1e-9 for v in periods.quarters_ranked(230).values())


def test_outlook(sim):
    """A trade keeps roster sizes, giving nothing changes nothing, and a free star helps."""
    model = SeasonOutlook(sim)
    if not model.weeks:
        return
    me, other = list(model.roster)[:2]
    nothing = model.trade(me, other, [], [])
    assert abs(nothing.gain) < 1e-9 and not nothing.moves
    star = max(model.roster[other], key=model._worth)
    gift = model.trade(me, other, [], [star])
    assert gift.gain > 0 > gift.their_gain, (gift.gain, gift.their_gain)
    assert [(t, what) for t, what, _ in gift.moves] == [(me, "drops"), (other, "adds")]
    assert model.outlook(me).weeks["p_win"].between(0, 1).all()


def test_title_odds(snap):
    assert bracket(8) == [0, 7, 3, 4, 1, 6, 2, 5]
    assert returns("OUT", 0, 60) > returns("OUT", 20, 60) and returns("OUT", 0, 1) < returns("OUT", 0, 60) < 1
    if snap["rosters"].empty or snap["matchups"].empty:
        return
    sim = Simulator(snap, n_sims=300)
    odds = title_odds(sim, snap, n_sims=4000)
    if odds is None:
        return
    t = odds.table
    assert abs(t["title"].sum() - 1) < 1e-9 and abs(t["final"].sum() - 2) < 1e-9
    assert abs(t["playoffs"].sum() - odds.playoff_teams) < 1e-9
    assert (t["title"] <= t["final"]).all() and (t["final"] <= t["playoffs"]).all()
    a, b = t.index[:2]
    assert abs(odds.versus[a, b][0] + odds.versus[b, a][0] - 1) < 1e-6
    # five categories by a hair beat four by a mile
    two = pd.DataFrame({"team_id": t.index[:2], **{c: [2.0, 1.0] for c in ("PTS", "REB", "AST", "STL", "BLK")},
                        **{c: [0.0, 99.0] for c in ("3PM", "FG%", "FT%")}, "TO": [99.0, 0.0]})
    assert rank_teams(two, snap).iloc[0]["team_id"] == t.index[0]


def main(root):
    test_lineup()
    test_home_view()
    test_periods()
    snap = store.load_snapshot(root=root)
    test_stats_table(snap)
    test_forecast(snap, root)
    test_title_odds(snap)
    snap = demo_league(snap)
    t0 = time.time()
    sim = Simulator(snap, n_sims=5000)
    mp = next_matchup_period(snap["meta"]) + 1  # a full future week
    periods = sim.periods_for(mp)
    a = sim.project_team(1, sim.roster_of(1), periods, 0)
    b = sim.project_team(2, sim.roster_of(2), periods, 1)
    table, overall = compare(a, b, snap["meta"]["category_ids"])
    print(f"matchup period {mp}: scoring periods {periods[0]}-{periods[-1]}  ({time.time() - t0:.1f}s)")
    pd.set_option("display.width", 160)
    print(table.round(3).to_string(index=False))
    print(overall)
    print(a.starts.sort_values("starts", ascending=False).to_string(index=False))
    assert len(table) == 9
    test_outlook(Simulator(snap, n_sims=1000))
    assert table["p_win"].between(0, 1).all()
    assert (table["me_lo"] <= table["me_hi"]).all()
    assert a.starts["starts"].sum() <= len(sim.slots) * len(periods)
    print("OK")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else store.DATA_DIR)
