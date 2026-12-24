"""Everything the GitHub Pages site shows, worked out once a day and written as small JSON files.

The pages in `fantasy/web` load only the file they need: one per team and week for the matchup, one per week of NBA
games, and so on. Text and markup come from the same functions as the Streamlit dashboard, so the numbers are the same.
"""
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from . import injuries, past_week, periods, store, ui
from .absence import Absences
from .config import BENCH_SLOTS, CATEGORIES, DEFAULT_CATEGORY_WEIGHTS, PRO_TEAMS, RAW_STATS, SLOT_NAMES, TEAM_NAMES
from .fit import FitModel
from .forecast import SPREAD, record, results, season_forecast
from .home_view import advice, board_rows, headline, plain, situation
from .live import STATUS_BINS, STATUS_LABELS, live_matchup
from .nba_players import stats_table, team_stars, week_players
from .outlook import PLAYOFF_WEIGHT, SPREAD as WEEK_SPREAD, SeasonOutlook
from .players import DISPLAY_ORDER, free_agent_contributions, ordered_categories, roster_contributions, team_overview
from .playoffs import playoff_weeks, span, team_games
from .projection import Simulator, actual_totals, compare, next_matchup_period, opponent_of
from .past_week import daily_rosters
from .recommend import WeekPlan
from .season import category_record, rank_teams, season_table, week_results, week_table, weekly_scores
from .title_odds import title_odds
from .trades import DTD_AVAILABILITY, OUT_AVAILABILITY, STATS, candidates, perceived_values

MIN_GAMES = 5       # games before a player gets a per-game rank
FREE_AGENTS = "fa"
WEEKLY_ADDS = 6  # add/drops a team may make per matchup


def num(v, digits=2):
    """A JSON number; None for a missing one."""
    return None if v is None or pd.isna(v) else round(float(v), digits)


def nth(n) -> str:
    n = int(n)
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def chance(p) -> str:
    return "<1%" if 0 < p < 0.005 else ">99%" if 0.995 < p < 1 else f"{p:.0%}"


def show(cat, v) -> str:
    return "–" if v is None or pd.isna(v) else f"{v:.1%}" if cat.endswith("%") else f"{v:,.0f}"


BOX = ["MIN", "PTS", "REB", "AST", "STL", "BLK", "3PM", "FGM", "FGA", "FTM", "FTA", "TO"]  # a box score, as the pages read it


class Site:
    def __init__(self, snap: dict, out: Path, n_sims: int = 5000):
        self.snap, self.out, self.meta = snap, out, snap["meta"]
        self.sim = Simulator(snap, n_sims=n_sims)
        self.teams = {int(t): n for t, n in snap["teams"].set_index("team_id")["name"].items()}
        self.cats = ordered_categories(self.meta["category_ids"])
        everyone = snap.get("nba_players", snap["players"])
        self.everyone = everyone
        self.info = pd.concat([snap["players"], everyone]).drop_duplicates("player_id").set_index("player_id")
        self.owner = snap["rosters"].set_index("player_id")["team_id"].to_dict()
        self.faces = {t: (p, self.info.at[p, "pro_team"]) for t, p in team_stars(snap["players"], snap["rosters"], self.cats).items()}
        self.weeks = {int(w): [int(d) for d in ds] for w, ds in self.meta["matchup_periods"].items() if ds}
        cur = self.meta.get("current_matchup_period")
        # stay on the live week until its last day is played, then move to the next one
        self.now = cur if cur in self.weeks and self.sim.periods_for(cur) else next_matchup_period(self.meta)
        try:
            listed = injuries.fetch()
        except (requests.RequestException, ValueError, KeyError):  # ESPN is down or changed its format
            listed = None
        self.has_list = listed is not None
        x = injuries.add_health(self.info.reset_index(), listed).set_index("player_id")
        self.health = x[["health", "injury", "news"]]
        logs = snap.get("nba_game_logs", snap["game_logs"])
        self.logs = logs[logs["season"] == self.meta["season"]]
        # who met whom, and the score: only known for leagues with the NBA's own schedule and box scores
        self.sides, self.points = {}, {}
        if {"nba_games", "nba_game_logs"} <= set(snap):
            self.sides = {g: (h, a) for g, h, a in snap["nba_games"][["game_id", "home", "away"]].itertuples(index=False)}
            self.points = self.logs.groupby(["game_id", "team"])["PTS"].sum().to_dict()

    def box_line(self, r: dict) -> list:
        """One player's game: opponent, at home, own score, their score, then the raw numbers in BOX's order."""
        home, away = self.sides.get(r.get("game_id"), (None, None))
        about = ["", 0, None, None]
        if home is not None and r.get("team") in (home, away):
            own, other = r["team"], away if r["team"] == home else home
            about = [PRO_TEAMS[other], int(own == home), *(num(self.points.get((r["game_id"], t)), 0) for t in (own, other))]
        return [*about, *(int(r[c]) for c in BOX)]

    def write(self, name: str, data):
        path = self.out / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=int), encoding="utf-8")

    def face(self, team) -> list:
        p, nba = self.faces.get(int(team), (None, "FA"))
        return [None if p is None else int(p), nba]

    # ------------------------------------------------------------ shared

    def core(self):
        """Teams, players and weeks: loaded by every page."""
        dates = self.sim.dates
        people = {}
        for p, r in self.info.iterrows():
            h = self.health.loc[p]
            people[int(p)] = [r["name"], r["pro_team"], int(self.owner.get(p, 0)), h["health"], h["injury"]]
        me = self.meta.get("team_id")
        self.write("core", {
            "league": self.meta.get("league_name") or "Fantasy NBA", "me": me if me in self.teams else next(iter(self.teams)),
            "updated": pd.Timestamp(self.meta["collected_at"]).strftime("%a %b %d, %H:%M ET"), "season": self.meta["season"],
            "teams": [[t, n, *self.face(t)] for t, n in self.teams.items()], "cats": self.cats,
            "players": people, "now": self.now,
            "nba": {code: [TEAM_NAMES.get(i, code), ui.team_color(code)] for i, code in PRO_TEAMS.items()},
            "health": {k: [v, "#1a0f05" if k in injuries.DARK_TEXT else "#fff"] for k, v in injuries.COLORS.items()},
            "weeks": {w: [f"{dates[min(d)]:%b} {dates[min(d)].day}", f"{dates[max(d)]:%b} {dates[max(d)].day}"] for w, d in self.weeks.items()},
            "weights": {c: DEFAULT_CATEGORY_WEIGHTS.get(c, 1.0) for c in self.cats}})

    # ------------------------------------------------------------ matchup

    def star(self, team):
        p = self.face(team)[0]
        return None if p is None else ui.photo(p, 500)

    def tiles(self, team) -> list[dict]:
        """Every week of the season for a team: the result, the live score, or who comes next."""
        played = week_results(self.snap, team)
        played = played.set_index("matchup_period") if not played.empty else played
        out = []
        for w, days in self.weeks.items():
            rival = opponent_of(self.snap, team, w)
            player, nba = self.faces.get(rival, (None, "FA"))
            state, text = "next", "Next" if w == self.now + 1 else f"{self.sim.dates[min(days)]:%b %d}"
            if w in played.index:
                x = played.loc[w]
                text = f"{x['W']}–{x['L']}" + (f"–{x['T']}" if x["T"] else "")
                if not self.sim.periods_for(w):
                    state = "won" if x["W"] > x["L"] else "lost" if x["W"] < x["L"] else "tied"
                    text = f"{state[0].upper()} {text}"
            if w == self.now:
                state = "now"
            out.append({"week": w, "state": state, "result": text, "opponent": self.teams.get(rival, "Playoffs"),
                        "photo": ui.photo(player, 130) if player is not None else None, "color": ui.team_color(nba)})
        return out

    def nine(self, rows, forecast=False) -> dict:
        """Category -> mine, theirs, who leads, my chance to win it in percent (None once the week is over), the likely final numbers."""
        by = {"REB" if (c := r["label"].removesuffix(" (fewer wins)")) == "Rebounds" else c: r for r in rows}
        return {c: [r["left"], r["right"], r["lead"], round(100 * r["share"]) if forecast else None,
                    r.get("left_note", ""), r.get("right_note", "")] for c in self.cats if (r := by.get(c))}

    def finished_week(self, team, opp, week) -> dict | None:
        found = past_week.result(self.snap, team, opp, week)
        if found is None:
            return None
        (won, lost, tied), rows = found
        ends = ("Won", "Lost") if won > lost else ("Lost", "Won") if won < lost else ("Tied", "Tied")
        first, last = (self.sim.dates[f(self.weeks[week])] for f in (min, max))
        return {"final": True, "opp": opp, "board": ui.scoreboard_html(
                    {"name": self.teams[team], "img": self.star(team)}, {"name": self.teams[opp], "img": self.star(opp)},
                    f"{won} – {lost}", f"Week {week}, final" + (f", {tied} tied" if tied else ""), (won + tied / 2) / len(rows), foot=ends),
                "title": "You won this week" if won > lost else "You lost this week" if won < lost else "This week ended in a tie",
                "text": f"{self.teams[team]} {won}, {self.teams[opp]} {lost} in categories" + (f", with {tied} tied" if tied else "")
                        + f". {first:%B} {first.day} to {last:%B} {last.day}.",
                "cats": self.nine(rows), "side": []}

    def coming_week(self, team, opp, week, projected) -> dict:
        me, them = projected[0][team], projected[1][opp]
        live = live_matchup(self.sim, self.snap, team) if week == self.meta.get("current_matchup_period") else None
        if live is not None:
            board, p_win, days_left = live["cats"], live["p_win"], live["days_left"]
            score = live["score_now"] if live["started"] else None
            games = live["starts_left"]
        else:
            table, overall = compare(me, them, self.sim.cat_ids)
            board = table.rename(columns={"me_mean": "me_final", "opp_mean": "opp_final"}).assign(
                pct=table["category"].str.endswith("%"),
                status=pd.cut(table["p_win"], STATUS_BINS, labels=STATUS_LABELS).astype(str))
            p_win, score, days_left, games = overall["p_win_matchup"], None, 0, (overall["me_starts"], overall["opp_starts"])
        ahead = f"{days_left} day{'s' * (days_left != 1)} left" if score else "not started"
        today = f" Today: {live['starts_today'][0]} for you, {live['starts_today'][1]} for them." if live is not None else ""
        return {"final": False, "opp": opp, "board": ui.scoreboard_html(
                    {"name": self.teams[team], "sub": f"{games[0]} games left", "img": self.star(team)},
                    {"name": self.teams[opp], "sub": f"{games[1]} games left", "img": self.star(opp)},
                    f"{score[0]} – {score[1]}" if score else "vs",
                    f"Week {week}, {ahead}" + (f", {score[2]} tied" if score and score[2] else ""), p_win, now=score),
                "title": headline(p_win, started=score is not None), "text": situation(self.teams[opp], p_win, score, days_left),
                "cats": self.nine(board_rows(board, show_now=score is not None), forecast=True),
                "side": [*advice(board), ("Games left to play", f"{games[0]} for you, {games[1]} for them.{today}")]}

    def matchups(self):
        tiles = {t: self.tiles(t) for t in self.teams}
        self.write("matchup/weeks", tiles)
        for week in self.weeks:
            left = self.sim.periods_for(week)
            if left:
                projected = [{t: self.sim.project_team(t, self.sim.roster_of(t), left, seat) for t in self.teams} for seat in (0, 1)]
            for t in self.teams:
                opp = opponent_of(self.snap, t, week)
                if opp not in self.teams:
                    continue
                found = self.coming_week(t, opp, week, projected) if left else self.finished_week(t, opp, week)
                if found:
                    self.write(f"matchup/{t}-{week}", found)

    # ------------------------------------------------------------ players

    def players(self):
        season, logs = self.meta["season"], self.logs

        def view(df, totals, min_games=1):
            t = stats_table(df, self.cats, totals=totals, min_games=min_games)
            return [[int(r["player_id"]), None if pd.isna(r["rank"]) else int(r["rank"]), int(r["GP"]), num(r["MIN"], 1),
                     *[num(r[c], 1) for c in self.cats]] for r in t.to_dict("records")]
        weeks = {w: view(week_players(self.everyone, logs, season, days), True)
                 for w, days in self.weeks.items() if logs["scoring_period"].isin(days).any()}
        last = logs["scoring_period"].max()
        self.write("players", {"game": view(self.everyone, False, MIN_GAMES), "total": view(self.everyone, True), "weeks": weeks,
                               "open": [w for w in weeks if max(self.weeks[w]) > last], "min_games": MIN_GAMES,
                               "news": {int(p): n for p, n in self.health["news"].items() if n}})
        when = self.snap["pro_schedule"].groupby("scoring_period")["date"].first()

        def game(r):
            day = when[r["scoring_period"]]
            return [f"{day:%B}", f"{day:%a} {day.day}", *self.box_line(r)]
        for p, g in logs[logs["MIN"] > 0].sort_values("scoring_period", ascending=False).groupby("player_id"):
            self.write(f"player/{int(p)}", [game(r) for r in g.to_dict("records")])

    # ------------------------------------------------------------ fantasy teams

    def squads(self):
        """What a team's window and the Matchup page show: today's lineups with the numbers of the last days and two seasons,
        and one file per week with who was on each team on each day and what he did."""
        today, dates = self.meta.get("current_scoring_period") or 0, self.sim.dates
        roster = self.snap["rosters"]
        end = max(int(self.logs["scoring_period"].max()) if len(self.logs) else 0, today - 1)  # the last day with results

        def totals(p, kind):
            r = self.info.loc[p]
            gp = r.get(f"{kind}_gp")
            return [int(gp), *(int(round(gp * r[f"{kind}_{c}"])) for c in BOX)] if gp and gp > 0 else None
        spans = {}
        for n in (7, 15, 30):
            g = self.logs[self.logs["scoring_period"].between(end - n + 1, end) & (self.logs["MIN"] > 0)].groupby("player_id")
            spans[n] = {p: [int(k), *map(int, row)] for p, k, row in zip(g.size().index, g.size(), g[BOX].sum().to_numpy())}
        ids = [int(p) for p in roster["player_id"] if p in self.info.index]
        lineup = {t: [[int(p), int(s)] for p, s in zip(r["player_id"], r["lineup_slot"])] for t, r in roster.groupby("team_id")}
        self.write("squads", {"today": today, "slots": SLOT_NAMES, "bench": sorted(BENCH_SLOTS), "teams": lineup, "numbers": {
            p: {**{n: spans[n].get(p) for n in spans}, "season": totals(p, "season"), "prev": totals(p, "prev")} for p in ids}})

        games = self.snap.get("nba_games")
        if games is not None:
            start = games["start"].dt.tz_localize("America/New_York", ambiguous=True, nonexistent="shift_forward")
            meets = [(int(d), PRO_TEAMS[a], PRO_TEAMS[b], home, int(at.timestamp())) for d, h, v, at in zip(games["period"], games["home"], games["away"], start)
                     for a, b, home in ((h, v, 1), (v, h, 0))]
        else:
            s = self.snap["pro_schedule"]
            meets = [(int(d), a, b, None, None) for d, a, b in zip(s["scoring_period"], s["pro_team"], s["opponent"])]
        by_day = dict(tuple(self.logs[self.logs["MIN"] > 0].groupby("scoring_period")))
        for week, days in self.weeks.items():
            past = tuple(d for d in days if d < today)
            daily = past_week.daily_lineups(past, self.meta["season"], self.snap["day"]) if past else {}
            who = {d: {} for d in past}
            for d, players in daily.items():
                for p, (team, slot) in players.items():
                    who[d].setdefault(int(team), []).append([int(p), int(slot)])
            did = {}
            for d in days:
                owned = daily.get(d) or self.owner
                for r in by_day[d].to_dict("records") if d in by_day else ():
                    if r["player_id"] in owned:
                        did.setdefault(int(r["player_id"]), {})[d] = self.box_line(r)
            plan = {}
            for d, team, other, home, at in meets:
                if d in days:
                    plan.setdefault(team, {})[d] = [other, home, at]
            self.write(f"squads/{week}", {"days": [[d, f"{dates[d]:%a}", dates[d].day, f"{dates[d]:%b}"] for d in sorted(days)],
                                          "rosters": who, "games": did, "plan": plan})

    @staticmethod
    def category(row, cat, digits=1):
        """A category from raw stats; percentages are makes / attempts, in percent."""
        if cat.endswith("%"):
            made, att = row[f"{cat[:2]}M"], row[f"{cat[:2]}A"]
            return num(100 * made / att, 1) if att else None
        return num(row[cat], digits)

    # ------------------------------------------------------------ betting

    def betting(self):
        snap = self.snap
        if not {"nba_games", "nba_game_logs", "nba_players"} <= set(snap):
            return
        status = self.listed_today()
        games, players = season_forecast(snap, status)
        box = results(snap)
        games = games.merge(snap["nba_games"][["game_id", "start"]], on="game_id")
        games = games.merge(record(games, box)[["game_id", "home_real", "away_real", "right"]], on="game_id", how="left")
        done = games.dropna(subset=["home_real"])
        upcoming = games.loc[games["home_real"].isna(), "period"]
        today = int(upcoming.min()) if len(upcoming) else int(games["period"].max())
        weeks = {w: ds for w, ds in self.weeks.items() if games["period"].isin(ds).any()}
        self.quarters = periods.quarter_scores(done["start"])
        self.met = {}  # pair of teams -> their games, last season's and this one's, oldest first
        for x in sorted(periods.season_scores(self.meta["season"] - 1)) + list(
                done.sort_values("start")[["start", "away", "home", "away_real", "home_real"]].itertuples(index=False, name=None)):
            self.met.setdefault(frozenset(map(int, x[1:3])), []).append(x)
        cards = []
        real_box = snap["nba_game_logs"]
        real_box = {g: d for g, d in real_box[real_box["season"] == self.meta["season"]].groupby("game_id")}
        by_game = dict(tuple(players.groupby("game_id")))
        for week, days in weeks.items():
            detail = {}
            for g in games[games["period"].isin(days)].sort_values(["start", "game_id"]).to_dict("records"):
                gid, played = int(g["game_id"]), pd.notna(g["home_real"])
                a, h = round(g["away_PTS"]), round(g["home_PTS"])
                if a == h:  # a basketball game can't end level
                    a, h = (a, h + 1) if g["home_win"] >= 0.5 else (a + 1, h)
                cards.append([gid, week, int(g["period"]), PRO_TEAMS[g["away"]], PRO_TEAMS[g["home"]], a, h, num(g["home_win"], 4),
                              int(g["away_real"]) if played else None, int(g["home_real"]) if played else None])
                detail[gid] = self.game(g, by_game[g["game_id"]], real_box.get(g["game_id"]) if played else None, box, status, (a, h))
            self.write(f"betting/{week}", detail)
        dates = games.groupby("period")["start"].min()
        self.write("betting", {
            "games": cards, "today": today, "weeks": list(weeks), "record": [int(done["right"].sum()), len(done)],
            "days": {int(p): [f"{d:%A, %B} {d.day}", f"{d:%a} {d.day}"] for p, d in dates.items()}, "spread": SPREAD,
            "colors": {f"{a}-{b}": ui.two_colors(a, b) for a, b in {(c[3], c[4]) for c in cards}}})

    def listed_today(self) -> dict:
        """The injury history, with today's statuses taken from the newer public list that the pages show."""
        if not self.status:
            return self.status
        day = max(self.status)
        now = self.status[day].copy()
        code = {"Out": "OUT", "Out for season": "OUT", "Suspended": "OUT", "Doubtful": "OUT", "Questionable": "DAY_TO_DAY",
                "Day to day": "DAY_TO_DAY", "Probable": "ACTIVE"}
        listed = self.health["health"].map(code).dropna()
        listed = listed[listed.index.isin(now.index)]
        if self.has_list:  # no longer on the list: cleared to play since the snapshot
            now.loc[(now["injury_status"] == "DAY_TO_DAY") & ~now.index.isin(listed.index), "injury_status"] = "ACTIVE"
        now.loc[listed.index, "injury_status"] = listed
        return {**self.status, day: now}

    def injured(self, g, players, real, status) -> list[list] | None:
        """[player_id, NBA team, status, injury, chance to play in %] for both teams; who missed it, for a finished game."""
        sides = [int(g["away"]), int(g["home"])]
        if real is not None:
            then = status.get(int(g["period"]))
            if then is None:  # no list was saved that day
                return None
            then = then[then["team"].isin(sides) & (then["injury_status"] == "OUT") & ~then.index.isin(real["player_id"])]
            return [[int(p), PRO_TEAMS[int(t)], "Out", "", 0] for p, t in then["team"].items() if p in self.info.index]
        chance = players.set_index("player_id")["chance"]
        x = self.health[self.health["health"] != "Healthy"].join(self.info["pro_team"])
        x = x[x["pro_team"].isin([PRO_TEAMS[t] for t in sides])]
        return [[int(p), r["pro_team"], r["health"], r["injury"], round(100 * chance.get(p, 0))] for p, r in x.iterrows()]

    def game(self, g, players, real, box, status, score) -> dict:
        home, away = int(g["home"]), int(g["away"])
        players = players[players["player_id"].isin(self.info.index)]

        def side(t):
            top = players[(players["team"] == t) & (players["chance"] >= 0.5)].nlargest(1, "PTS")
            if not len(top):
                return {"name": TEAM_NAMES[t]}
            p = top.iloc[0]
            return {"name": TEAM_NAMES[t], "img": ui.photo(p["player_id"], 500), "sub": f"{self.info.at[p['player_id'], 'name']}, {p['PTS']:.0f} points"}
        colors = ui.two_colors(PRO_TEAMS[away], PRO_TEAMS[home])
        fav = home if g["home_win"] >= 0.5 else away
        p_fav, gap = max(g["home_win"], 1 - g["home_win"]), abs(g["margin"])
        size = "in a close game" if round(gap) < 3 else f"by about {gap:.0f} points"
        text = (f"{g['start']:%A, %B} {g['start'].day}. The <b>{TEAM_NAMES[fav]}</b> should win {size}. "
                f"They would win about {100 * p_fav:.0f} of 100 games like this one.")
        if real is not None:
            text += (f"<br><b>Final: {TEAM_NAMES[away]} {g['away_real']:.0f}, {TEAM_NAMES[home]} {g['home_real']:.0f}.</b> The forecast had the "
                     f"{'right' if g['right'] else 'wrong'} winner.")
        rows, wins = [], {home: 0, away: 0}
        for c in DISPLAY_ORDER:
            a, h = (self.category({s: g[f"{x}_{s}"] for s in RAW_STATS}, c, 3) for x in ("away", "home"))
            better = home if (h < a if c == "TO" else h > a) else away
            wins[better] += 1
            # stretch the difference so that a 10% edge is visible, without ever filling the bar
            edge = (a - h) / max((a + h) / 2, 1e-9) * (-1 if c == "TO" else 1)
            unit = "%" if c.endswith("%") else ""
            row = {"label": plain(c) + (" (fewer wins)" if c == "TO" else ""), "left": f"{a:.1f}{unit}", "right": f"{h:.1f}{unit}",
                   "share": 0.5 + min(max(edge, -0.4), 0.4), "lead": "left" if better == away else "right"}
            if real is not None:
                for x, t in (("left", away), ("right", home)):
                    v = self.category(box.loc[(g["game_id"], t)], c)
                    row[f"{x}_note"] = "" if v is None else f"real {v:.1f}%" if unit else f"real {v:.0f}"
            rows.append(row)
        lead = max(wins, key=wins.get)
        why = []
        for key, what in (("strength", "Results so far this season"), ("lineup", "Who can play today, compared with usual"),
                          ("home", "Home court"), ("b2b", "Second game in two days"), ("busy", "Games in the last six days")):
            v = g[f"why_{key}"]
            if abs(v) >= 0.3:
                why.append(f"{what}: <b>{PRO_TEAMS[home if v > 0 else away]} +{abs(v):.1f}</b> points")
        for x, t in (("away", away), ("home", home)):
            rest, recent = int(g[f"{x}_rest"]), int(g[f"{x}_recent"])
            why.append(f"{TEAM_NAMES[t]}: " + ("played yesterday" if rest == 0 else f"{rest} day{'s' * (rest != 1)} of rest")
                       + f", {recent} game{'s' * (recent != 1)} in the last six days")
        lines = players[players["MIN"] * players["chance"] >= 3].sort_values("MIN", ascending=False)
        out = {"board": ui.scoreboard_html(side(away), side(home), f"{score[0]} – {score[1]}", "forecast score", 1 - g["home_win"], colors),
               "text": text, "lead": f"The {TEAM_NAMES[lead]} should be better in {wins[lead]} of 9.", "cats": ui.versus_html(rows, colors),
               "met": [[f"{d:%B} {d.day}, {d.year}", PRO_TEAMS[int(x)], int(sx), PRO_TEAMS[int(y)], int(sy)]
                       for d, x, y, sx, sy in [m for m in self.met.get(frozenset((home, away)), []) if m[0] < g["start"]][:-5:-1]],
               "why": why, "injured": self.injured(g, players, real, status),
               "bets": {"parts": {k: [num(x) for x in v] for k, v in periods.expected(g["margin"], g["total"]).items()},
                        **{k: {i: num(p, 3) for i, p in v.items()} if isinstance(v, dict) else [num(p, 3) for p in v]
                           for k, v in {**periods.together(g["margin"]), **periods.quarters_ranked(g["total"])}.items()}},
               "players": [[int(r["player_id"]), PRO_TEAMS[int(r["team"])], round(100 * r["chance"]), num(r["MIN"], 1),
                            *[self.category(r, c, 2) for c in DISPLAY_ORDER]] for r in lines.to_dict("records")]}
        if real is not None:
            out["quarters"] = self.quarters.get(int(g["game_id"]))
            out["real"] = [[int(r["player_id"]), PRO_TEAMS[int(r["team"])], None, int(r["MIN"]), *[self.category(r, c, 0) for c in DISPLAY_ORDER]]
                           for r in real.sort_values("MIN", ascending=False).to_dict("records") if r["player_id"] in self.info.index]
        return out

    # ------------------------------------------------------------ season

    def season(self):
        table = season_table(self.snap)
        if table.empty:
            return
        info = self.snap["teams"].set_index("team_id")
        by_team = {t: week_results(self.snap, t) for t in self.teams}
        odds = title_odds(self.quick, self.snap, gone=self.health.index[self.health["health"] == "Out for season"])

        def rows(t):
            place = t["beats"].rank(method="min", ascending=False).astype(int)
            return [[int(r["team_id"]), num(r["beats"], 1), int(place[i]),
                     *[[show(c, r[c]), int(r[f"rank_{c}"])] for c in self.cats]] for i, r in t.iterrows()]
        played = sorted(int(w) for w in weekly_scores(self.snap)["matchup_period"].unique())
        weeks = {}
        for w in played:
            sub = {}
            for t, res in by_team.items():
                r = res[res["matchup_period"] == w]
                if len(r):
                    r = r.iloc[0]
                    sub[t] = f"{r['W']}–{r['L']}" + (f"–{r['T']}" if r["T"] else "") + f" v {r['opponent']}"
            weeks[w] = {"rows": rows(week_table(self.snap, w)), "sub": sub}
        for w in self.outlook.weeks:
            sub = {t: f"v {self.teams[self.outlook.opponent[w, t]]}" if self.outlook.opponent.get((w, t)) in self.teams
                   else "opponent not known yet" for t in self.teams}
            weeks[w] = {"rows": rows(rank_teams(self.outlook.forecast(w), self.snap)), "sub": sub, "coming": True}
        by_name = {v: k for k, v in self.teams.items()}
        teams = {}
        for t, res in by_team.items():
            done = res[res["final"]]
            rec = category_record(res, self.cats).set_index("category")
            mine = table[table["team_id"] == t].iloc[0]
            won, lost = int((done["W"] > done["L"]).sum()), int((done["W"] < done["L"]).sum())
            tied = len(done) - won - lost

            def shade(c):
                share = (rec.at[c, "W"] + rec.at[c, "T"] / 2) / max(rec.loc[c, ["W", "L", "T"]].sum(), 1)
                return "#1d4ed8" if share >= 0.6 else "#b83c0a" if share <= 0.4 else "#475569"
            star, nba = self.face(t)
            teams[t] = {
                "profile": "" if star is None else ui.profile_html(star, self.teams[t], nba, "Won, lost and tied so far this season.", [
                    ("Weeks", f"{won}–{lost}" + (f"–{tied}" if tied else "")),
                    ("Categories", f"{rec['W'].sum()}–{rec['L'].sum()}–{rec['T'].sum()}"), *([("Title chance", chance(odds.table.at[t, "title"]))] if odds and t in odds.table.index else [])]),
                "cats": ui.category_cards_html([
                    {"name": c, "place": nth(mine[f"rank_{c}"]), "color": shade(c),
                     "record": f"{rec.at[c, 'W']}–{rec.at[c, 'L']}" + (f"–{rec.at[c, 'T']}" if rec.at[c, "T"] else ""),
                     "results": [(int(r["matchup_period"]), r[f"res_{c}"]) for _, r in done.iterrows()]}
                    for c in sorted(self.cats, key=lambda c: (-(rec.at[c, "W"] + rec.at[c, "T"] / 2), mine[f"rank_{c}"]))]),
                "weeks": ui.weeks_html([
                    {"star": self.face(by_name.get(r["opponent"], -1))[0], "team": self.face(by_name.get(r["opponent"], -1))[1],
                     "name": r["opponent"], "score": f"{r['W']}–{r['L']}" + (f"–{r['T']}" if r["T"] else ""),
                     "sub": f"Week {r['matchup_period']}, " + ("still playing" if not r["final"] else "won" if r["W"] > r["L"]
                                                               else "lost" if r["W"] < r["L"] else "tied"),
                     "cats": [(c, r[f"res_{c}"], f"{plain(c)}: {show(c, r[f'me_{c}'])} to {show(c, r[f'opp_{c}'])}") for c in self.cats]}
                    for _, r in res.iloc[::-1].iterrows()])}
        self.write("season", {
            "odds": None if odds is None else {int(t): [num(r[k], 4) for k in ("title", "final", "playoffs", "round")]
                                               for t, r in odds.table.iterrows()},
            "versus": None if odds is None else {int(t): [[int(o), num(odds.versus[t, o][0], 3), [num(odds.versus[t, o][1][c], 3) for c in self.cats]]
                                                 for o in odds.table.index if o != t] for t in odds.table.index},
            "playoff_teams": odds and odds.playoff_teams,
            "season": rows(table), "weeks": weeks, "now": played[-1], "teams": teams,
            "record": {int(t): "–".join(str(int(info.at[t, k])) for k in ("wins", "losses", "ties")) for t in self.teams},
            "live": next((int(w) for r in by_team.values() for w in r.loc[~r["final"], "matchup_period"]), None)})

    # ------------------------------------------------------------ impact

    def impact(self):
        week = self.now
        over = team_overview(self.quick)

        def rows(d):
            return [[int(r["player_id"]), int(r["gp"]), num(r["played_games"], 0), num(r["exp_games"], 1), [num(r[c]) for c in self.cats],
                     [num(r[f"raw_{c}"], 3) for c in self.cats], [num(r[f"wk_{c}"]) for c in self.cats]] for r in d.to_dict("records")]
        contrib = {t: roster_contributions(self.quick, t, week) for t in self.teams}
        contrib[FREE_AGENTS] = free_agent_contributions(self.quick, week).head(150)
        self.write("impact", {"week": week, "teams": [[int(r["team_id"]), *[num(r[c]) for c in self.cats]] for r in over.to_dict("records")],
                              "players": {t: rows(d) for t, d in contrib.items()}})
        model = FitModel(self.quick)
        ids = list(dict.fromkeys(int(p) for d in contrib.values() for p in d["player_id"] if int(p) in model.mean))
        ids = list(dict.fromkeys([*ids, *(p for t in self.teams for p in model.roster[t] if p in model.mean)]))
        base, order = model._base(), self.shuffle
        cats = [model.cats[i] for i in order]
        self.write("fit", {
            "cats": [[[STATS.index(x) for x in c["ratio"]] + [int(c["ratio"][0] != "FGM")] if "ratio" in c else STATS.index(c["name"]),
                      bool(c.get("lower_is_better"))] for c in cats],
            # what a player adds in an average week if he starts every game: 11 means, 11 variances, 2 covariances
            "players": {p: np.round(np.concatenate(model.contrib(p, 1.0)), 4).tolist() for p in ids},
            "factor": {t: round(float(model.start_factor[t]), 5) for t in self.teams},
            "roster": {t: [p for p in model.roster[t] if p in model.mean] for t in self.teams},
            "base": {t: [np.round(x[order], 6).tolist() for x in base[t]] for t in self.teams}})

    @property
    def shuffle(self) -> list[int]:
        """Positions of the displayed categories in the league's own order."""
        names = [CATEGORIES[c]["name"] for c in self.sim.cat_ids]
        return [names.index(c) for c in self.cats]

    # ------------------------------------------------------------ playoffs

    def playoffs(self):
        weeks = playoff_weeks(self.snap)
        if weeks.empty or "nba_players" not in self.snap:
            return
        games = team_games(self.snap, weeks)
        model = Absences(self.snap, self.status)
        ranks = stats_table(self.everyone, self.cats).set_index("player_id")["rank"].dropna().astype(int)
        rate = model.rate[["PTS", "REB", "AST", "STL", "BLK", "3PM", "TO", "FGA", "FTA"]]
        teams = {}
        for t in model.teams:
            code = self.info.at[t.players[0], "pro_team"]
            teams[code] = {
                "ids": [int(p) for p in t.players], "pos": t.pos.tolist(), "base": np.round(t.base, 3).tolist(),
                "size": int(round((t.y > 0).sum(1).mean() + (t.other > 0).mean())), "rate": np.round(rate.loc[t.players].to_numpy(), 5).tolist(),
                "on": t.on.astype(int).tolist(), "gone": t.gone.astype(int).tolist(), "rest": np.round(t.rest, 2).tolist()}
        self.write("playoffs", {
            "weeks": [[w.week, span(w.first, w.last)] for w in weeks.itertuples()],
            "rounds": [[r["label"].iloc[0], span(r["first"].iloc[0], r["last"].iloc[-1]), [int(w) for w in r["week"]]] for _, r in weeks.groupby("round")],
            "from": f"{weeks['first'].iloc[0]:%B} {weeks['first'].iloc[0].day}", "to": f"{weeks['last'].iloc[-1]:%B} {weeks['last'].iloc[-1].day}",
            "games": {t: [int(r["total"]), *[int(r[f"Week {w}"]) for w in weeks["week"]]] for t, r in games.iterrows()},
            "usual": [num(games[c].mean()) for c in ("total", *[f"Week {w}" for w in weeks["week"]])], "spread": num(games["total"].std()),
            "players": [int(p) for p in self.info.index if self.info.at[p, "pro_team"] != "FA"
                        and (p in self.owner or p in set(self.everyone["player_id"]))],
            "rank": {int(p): int(r) for p, r in ranks.items()}, "minutes": teams})

    # ------------------------------------------------------------ trades

    def trades(self, ideas: dict):
        m = self.outlook
        if not m.weeks:
            self.write("trades", {"weeks": []})
            return
        free, pool = m.free_agent(), self.quick.players
        ids = [p for r in m.roster.values() for p in r if p in pool.index] + ([free] if free is not None else [])
        worth, last = perceived_values(self.quick, m.slot), m.sim.dates[max(m.days[m.weeks[-1]])]
        players = {}
        for p in ids:
            r, (state, back) = pool.loc[p], m.status[p]
            back_day = next((d for d in sorted(m.sim.dates) if back and m.sim.dates[d] >= back), 9999) if back else None
            plays = (OUT_AVAILABILITY if back is None else [back_day]) if state in ("OUT", "SUSPENSION", "INJURY_RESERVE") \
                else DTD_AVAILABILITY if state == "DAY_TO_DAY" else 1
            line = f"{r['season_PTS']:.0f} pts, {r['season_REB']:.0f} reb, {r['season_AST']:.0f} ast" if (r["season_gp"] or 0) > 0 else "No games yet"
            players[p] = {"m": np.round(m.mean[p], 4).tolist(), "v": np.round(m.var[p], 4).tolist(), "c": np.round(m.cov[p], 4).tolist(),
                          "t": int(r["pro_team_id"]), "s": [int(s) for s in r["eligible_slots"]], "val": num(self.quick.values.get(p, 0.0), 5),
                          "p": plays, "use": num(m._worth(p), 5), "look": num(worth.get(p, 0), 5), "line": line, "games": m.games_left(p)}
        self.write("trades", {
            "weeks": m.weeks, "days": {w: [[d, sorted(int(t) for t in m.playing.get(d, ()))] for d in m.days[w]] for w in m.weeks}, "regular": m.regular,
            "opponent": {t: [m.opponent.get((w, t)) if w <= m.regular and m.opponent.get((w, t)) in m.teams else None for w in m.weeks] for t in m.teams},
            "roster": {t: [p for p in r if p in pool.index] for t, r in m.roster.items()}, "size": {t: len(r) for t, r in m.roster.items()},
            "shift": {t: np.round(m._past_shift[t], 5).tolist() for t in m.teams}, "slots": list(self.quick.slots), "free": free,
            "cats": [[c["name"], list(map(STATS.index, c["ratio"])) if "ratio" in c else STATS.index(c["name"]), int(bool(c.get("lower_is_better")))]
                     for c in m.cats], "show": self.cats, "spread": WEEK_SPREAD, "double": PLAYOFF_WEIGHT, "players": players,
            "end": f"{last:%B} {last.day}"})
        for t, rows in ideas.items():
            self.write(f"ideas/{t}", rows)

    def build(self):
        self.status = store.injury_history(store.DATA_DIR, self.meta["season"])
        self.quick = Simulator(self.snap, n_sims=1000)
        self.outlook = SeasonOutlook(self.quick)
        self.sim.lean = self.outlook.lean()  # past weeks count in the Matchup forecasts too
        # the slow part runs next to the rest, one task per team on every processor
        with ProcessPoolExecutor(max_workers=os.cpu_count(), initializer=start_worker, initargs=(self.snap,)) as pool:
            ideas = {t: [pool.submit(trade_ideas, t, hurt) for hurt in (False, True)] for t in self.teams} if self.outlook.weeks else {}
            hurt = {int(p) for p in self.health.index[self.health["health"].isin(["Out", "Out for season", "Suspended"])]}
            moves = {(t, w): pool.submit(add_drops, t, w, hurt, self.sim.n_sims) for w in (self.now, self.now + 1) if w in self.weeks and self.sim.periods_for(w)
                     for t in self.teams if opponent_of(self.snap, t, w) in self.teams}
            for step in (self.core, self.matchups, self.squads, self.players, self.betting, self.season, self.impact, self.playoffs):
                step()
            for (t, w), f in moves.items():
                self.write(f"moves/{t}-{w}", f.result())
            self.trades({t: [f.result() for f in both] for t, both in ideas.items()})


# ---------------------------------------------------------------- work done in other processes
_WORK = {}


def start_worker(snap):
    _WORK.update(snap=snap)


def _model():
    if "model" not in _WORK:
        _WORK["sim"] = Simulator(_WORK["snap"], n_sims=1000)
        _WORK["model"] = SeasonOutlook(_WORK["sim"])
    return _WORK["sim"], _WORK["model"]


def add_drops(team: int, week: int, hurt: set[int], n_sims: int) -> dict:
    """A day-by-day plan for the add/drops I have left this week against this opponent. All chances in percent."""
    snap = _WORK["snap"]
    if "weekly" not in _WORK:
        lean = _model()[1].lean()
        _WORK["weekly"], _WORK["search"] = Simulator(snap, n_sims=n_sims), Simulator(snap, n_sims=1500, seed=8)
        _WORK["weekly"].lean = _WORK["search"].lean = lean
    opp, meta = opponent_of(snap, team, week), snap["meta"]
    live = week == meta.get("current_matchup_period")
    so_far = tuple(actual_totals(snap, t, week) if live else {} for t in (team, opp))
    days = _WORK["weekly"].periods_for(week)
    used = 0
    if live:
        past = [int(d) for d in meta["matchup_periods"][week] if d <= days[0]]
        who = daily_rosters(tuple(past), meta["season"], snap["day"])
        used = sum(t == team and who[a].get(p) != team for a, b in zip(past, past[1:]) for p, t in who[b].items())
    left = max(WEEKLY_ADDS - used, 0)
    moves, waivers = WeekPlan(_WORK["search"], team, opp, days, so_far).search(hurt, left)
    # found with one set of simulated games, judged with another: the gain isn't the luck of the search
    real = WeekPlan(_WORK["weekly"], team, opp, days, so_far)
    steps = [real.outcome(moves[:k]) for k in range(len(moves) + 1)]
    pct = [[round(100 * x) for x in each] for _, each in steps]
    rows = []
    for k, (day, add, drop) in enumerate(moves):
        until = min((d for d, _, x in moves if x == add), default=days[-1] + 1)
        date = real.sim.dates[day]
        rows.append([f"{date:%a} {date.day}", add, drop, sum(d < until for d in real.games(add, day)), int(add in waivers),
                     {c: b - a for c, a, b in zip(real.names, pct[k], pct[k + 1]) if abs(b - a) >= 2}])
    score = live_matchup(real.sim, snap, team) if live and any(sum(t.values()) for t in so_far) else None
    behind = None if score is None else score["cats"].loc[score["cats"]["leader"] == "opp", "category"].tolist()
    return {"behind": behind, "now": round(100 * steps[0][0]), "then": round(100 * steps[-1][0]), "limit": WEEKLY_ADDS, "left": left,
            "cats": {c: [a, b] for c, a, b in zip(real.names, pct[0], pct[-1])}, "moves": rows,
            "theirs": {r["category"]: [r["W"], r["L"], r["T"]] for r in category_record(week_results(snap, opp), real.names).to_dict("records")}}


def trade_ideas(team: int, include_injured: bool) -> list:
    """The best swaps from the league-wide search, also for each category on its own, scored on the team's real remaining weeks:
    partner, give, get, my gain, their gain, fairness, change in each category."""
    sim, model = _model()
    cats, out = ordered_categories(sim.cat_ids), []
    for t in candidates(model, team, include_injured, each=1):
        e = model.trade(team, t.partner, t.give, t.get)
        gain = round(e.me[1].chance, 2) - round(e.me[0].chance, 2)
        if gain >= 0.005:
            out.append([int(t.partner), [int(p) for p in t.give], [int(p) for p in t.get], num(gain), num(e.their_gain, 4), num(e.fairness, 1),
                        [num(e.me[1].cats[c] - e.me[0].cats[c], 3) for c in cats]])
    return out
