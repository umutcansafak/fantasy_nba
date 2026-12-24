"""Our own league written the way Yahoo sends one, read back, and compared: `python -m tests.yahoo_test`.

No Yahoo account is needed, so this checks our reading of the format, not Yahoo's servers.
"""
from datetime import timedelta
from xml.sax.saxutils import escape

import pandas as pd

from fantasy import store
from fantasy.collect import yahoo_league
from fantasy.nba_schedule import period_dates
from fantasy.projection import Simulator, compare, opponent_of
from fantasy.yahoo_client import CATEGORY_IDS, SLOTS, _parse, match_players, parse_league

HEAD = '<?xml version="1.0" encoding="UTF-8"?><fantasy_content xmlns="http://fantasysports.yahooapis.com/fantasy/v2/base.rng">'
STATS = {"FG%": 5, "FT%": 8, "3PTM": 10, "PTS": 12, "REB": 15, "AST": 16, "ST": 17, "BLK": 18, "TO": 19, "FGM/A": 9004003, "FTM/A": 9007006}


def xml(body):
    return _parse(f"{HEAD}{body}</fantasy_content>")


def as_yahoo(snap) -> dict:
    meta, slots = snap["meta"], {v: k for k, v in reversed(SLOTS.items())}
    dates, names = period_dates(snap["pro_schedule"]), snap["players"].set_index("player_id")
    head = f"<league><name>{escape(meta['league_name'])}</name><scoring_type>head</scoring_type><current_week>{meta['current_matchup_period']}</current_week><end_week>21</end_week>"
    positions = "".join(f"<roster_position><position>{slots[s]}</position><count>{n}</count></roster_position>" for s, n in meta["lineup_slot_counts"].items() if n)
    stats = "".join(f"<stat><stat_id>{i}</stat_id><enabled>1</enabled><display_name>{n}</display_name>{'<is_only_display_stat>1</is_only_display_stat>' if '/' in n else ''}</stat>" for n, i in STATS.items())
    settings = (f"{head}<settings><playoff_start_week>{meta['regular_matchups'] + 1}</playoff_start_week><num_playoff_teams>{meta['playoff_teams']}</num_playoff_teams>"
                f"<roster_positions>{positions}</roster_positions><stat_categories><stats>{stats}</stats></stat_categories></settings></league>")
    standings, rosters = "", ""
    for t in snap["teams"].sort_values("playoff_seed").itertuples(index=False):
        own = "<is_owned_by_current_login>1</is_owned_by_current_login>" if t.team_id == meta["team_id"] else ""
        standings += (f"<team><team_id>{t.team_id}</team_id><name>{escape(t.name)}</name>{own}<team_standings><rank>{t.playoff_seed}</rank>"
                      f"<outcome_totals><wins>{t.wins}</wins><losses>{t.losses}</losses><ties>{t.ties}</ties></outcome_totals></team_standings></team>")
        mine = snap["rosters"][snap["rosters"]["team_id"] == t.team_id]
        rosters += f"<team><team_id>{t.team_id}</team_id><roster><players>" + "".join(
            f"<player><name><full>{escape(names.at[p, 'name'])}</full></name><editorial_team_abbr>{names.at[p, 'pro_team'].title()}</editorial_team_abbr>"
            f"<selected_position><position>{slots[s]}</position></selected_position></player>" for p, s in zip(mine["player_id"], mine["lineup_slot"])) + "</players></roster></team>"
    weeks, m = [], snap["matchups"]
    for w, g in m[m["matchup_period"] <= meta["regular_matchups"]].groupby("matchup_period"):
        body, days, seen = "", meta["matchup_periods"][w], set()
        for team, opp in g[["team_id", "opponent_id"]].drop_duplicates().astype(int).itertuples(index=False):
            if team in seen:
                continue
            seen |= {team, opp}
            sides = [g[g["team_id"] == t].dropna(subset=["stat_id"]).set_index("stat_id")["score"] for t in (team, opp)]
            status = "preevent" if sides[0].empty else "midevent" if g["winner"].iloc[0] == "UNDECIDED" else "postevent"
            first = g[g["team_id"] == team].iloc[0]
            won = [team] * int(first["cat_wins"] or 0) + [opp] * int(first["cat_losses"] or 0) if status != "preevent" else []
            best = f"<winner_team_key>x.t.{team if len(won) and won.count(team) > won.count(opp) else opp}</winner_team_key>" if won.count(team) != won.count(opp) else ""
            teams = ""
            for t, s in zip((team, opp), sides):
                def value(n):
                    if s.empty:
                        return "-/-" if "/" in n else ""
                    pair = {"FGM/A": ("13", "14"), "FTM/A": ("15", "16")}.get(n)
                    return f"{s[pair[0]]:.0f}/{s[pair[1]]:.0f}" if pair else str(s[CATEGORY_IDS[n]])
                teams += f"<team><team_key>x.t.{t}</team_key><team_id>{t}</team_id><team_stats><stats>" + "".join(
                    f"<stat><stat_id>{i}</stat_id><value>{value(n)}</value></stat>" for n, i in STATS.items()) + "</stats></team_stats></team>"
            body += (f"<matchup><week>{w}</week><week_start>{dates[days[0]]}</week_start><week_end>{dates[days[-1]]}</week_end><status>{status}</status>{best}"
                     f"<stat_winners>{''.join(f'<stat_winner><winner_team_key>x.t.{t}</winner_team_key></stat_winner>' for t in won)}</stat_winners><teams>{teams}</teams></matchup>")
        weeks.append(xml(f"<league><scoreboard><matchups>{body}</matchups></scoreboard></league>"))
    return {"settings": xml(settings), "standings": xml(f"{head}<standings><teams>{standings}</teams></standings></league>"),
            "rosters": xml(f"<league><teams>{rosters}</teams></league>"), "weeks": weeks}


def main():
    snap = store.load_snapshot()
    meta = snap["meta"]
    today = pd.Timestamp(meta["collected_at"]).date()
    got = yahoo_league(as_yahoo(snap), snap["players"], snap["pro_schedule"], today)
    m = got["meta"]
    for k in ("team_id", "regular_matchups", "playoff_teams", "current_matchup_period", "current_scoring_period", "league_name"):
        assert m[k] == meta[k], (k, m[k], meta[k])
    assert set(m["category_ids"]) == set(meta["category_ids"])
    assert m["lineup_slot_counts"] == {s: n for s, n in meta["lineup_slot_counts"].items() if n}
    for w, days in m["matchup_periods"].items():
        assert days == [int(d) for d in meta["matchup_periods"][w]], w

    def rows(r):
        return set(r[["team_id", "player_id", "lineup_slot"]].astype(int).itertuples(index=False, name=None))
    assert rows(got["rosters"]) == rows(snap["rosters"])
    keys = ["matchup_period", "team_id", "stat_id"]
    ours = snap["matchups"].dropna(subset=["stat_id"]).assign(stat_id=lambda d: d["stat_id"].astype(str))
    theirs = got["matchups"].dropna(subset=["stat_id"])
    both = theirs.merge(ours, on=keys, suffixes=("", "_espn"))
    assert len(both) == len(theirs) > 0
    assert (both["score"] - both["score_espn"]).abs().max() < 1e-6
    assert (both["opponent_id"] == both["opponent_id_espn"]).all() and (both["winner"] == "UNDECIDED").eq(both["winner_espn"] == "UNDECIDED").all()

    # the forecast works on it as on ESPN's
    sim = Simulator({**snap, **{k: got[k] for k in ("teams", "rosters", "matchups")}, "meta": {**meta, **m}}, n_sims=500)
    opp, week = opponent_of(sim.snap, m["team_id"], m["current_matchup_period"] + 1), m["current_matchup_period"] + 1
    a, b = (sim.project_team(t, sim.roster_of(t), sim.periods_for(week), i) for i, t in enumerate((m["team_id"], opp)))
    assert len(compare(a, b, sim.cat_ids)[0]) == 9

    pool = pd.DataFrame([(1, "Luka Dončić", "LAL"), (2, "Jaren Jackson Jr.", "MEM"), (3, "Jalen Williams", "OKC"), (4, "Jalen Williams", "NYK")],
                        columns=["player_id", "name", "pro_team"])
    found, missing = match_players([("Luka Doncic", "LAL"), ("Jaren Jackson", "Mem"), ("Jalen Williams", "NY"), ("Nobody Here", "BOS")], pool)
    assert list(found.values()) == [1, 2, 4] and missing == [("Nobody Here", "BOS")]
    points = as_yahoo(snap)
    points["settings"].find(".//scoring_type").text = "headpoint"
    try:
        parse_league(points, snap["players"])
        raise AssertionError("a points league must be refused")
    except RuntimeError:
        pass
    print("OK")


if __name__ == "__main__":
    main()
