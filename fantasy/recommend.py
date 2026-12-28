"""Free-agent pickups ranked by how much they change the projected matchup."""
import numpy as np
import pandas as pd

from .config import CATEGORIES, RAW_STATS
from .lineup import fill_lineup
from .nba_schedule import games_by_team_period
from .projection import Simulator, compare


def weakest_player(sim: Simulator, roster: pd.DataFrame) -> int:
    """Lowest-value player not parked on IR: the default drop candidate."""
    healthy = roster[roster["lineup_slot"] != 13]
    vals = healthy["player_id"].map(lambda p: sim.values.get(p, -99.0))
    return int(healthy["player_id"].iloc[vals.to_numpy().argmin()])


def free_agent_candidates(sim: Simulator, periods: list[int], n: int = 25) -> pd.DataFrame:
    """Shortlist available players by value x games this week (cheap pre-filter)."""
    fa = sim.players[(sim.players["on_team_id"] == 0) &
                     (~sim.players["injury_status"].isin(["OUT", "SUSPENSION", "INJURY_RESERVE"]))].copy()
    games = games_by_team_period(sim.pro, periods).sum(axis=1)
    fa["games"] = fa["pro_team_id"].map(games).fillna(0).astype(int)
    fa["value"] = fa["player_id"].map(sim.values).fillna(-99)
    fa["score"] = fa["value"].clip(lower=-3) + 3
    fa["score"] *= fa["games"]
    return fa[fa["games"] > 0].sort_values("score", ascending=False).head(n)


def recommend(sim: Simulator, team_id: int, opp_id: int, periods: list[int],
              drop_id: int | None = None, n: int = 25) -> tuple[pd.DataFrame, int]:
    roster = sim.roster_of(team_id)
    drop_id = drop_id or weakest_player(sim, roster)
    me = sim.project_team(team_id, roster, periods, 0)
    opp = sim.project_team(opp_id, sim.roster_of(opp_id), periods, 1)
    base, base_overall = compare(me, opp, sim.cat_ids)
    rows = []
    for _, fa in free_agent_candidates(sim, periods, n).iterrows():
        new_roster = pd.concat([roster[roster["player_id"] != drop_id],
                                pd.DataFrame({"player_id": [fa["player_id"]], "lineup_slot": [12]})])
        # same seed as the baseline so the delta reflects the swap, not sampling noise
        table, overall = compare(sim.project_team(team_id, new_roster, periods, 0), opp, sim.cat_ids)
        delta = (table.set_index("category")["p_win"] - base.set_index("category")["p_win"])
        rows.append({
            "player_id": fa["player_id"], "name": fa["name"], "team": fa["pro_team"],
            "status": fa["status"], "games": fa["games"], "pct_owned": fa["pct_owned"],
            "d_expected_cats": overall["expected_cats_won"] - base_overall["expected_cats_won"],
            "d_p_win_matchup": overall["p_win_matchup"] - base_overall["p_win_matchup"],
            **{f"d_{k}": v for k, v in delta.items()},
        })
    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values("d_expected_cats", ascending=False, ignore_index=True)
    return out, drop_id


LOST = 0.15  # below this chance a category is given up: no move is made for it


class WeekPlan:
    """Which add/drops to make on which day of one matchup, on top of what both teams already have.

    Greedy: one move at a time, always the (day, free agent, drop) that raises my chances most given the moves already
    in the plan. Only my two least valuable players and players the plan itself added can be dropped.
    """
    def __init__(self, sim: Simulator, me: int, opp: int, periods: list[int], so_far: tuple[dict, dict] = ({}, {})):
        self.sim, self.me, self.periods = sim, me, periods
        self.cats = [CATEGORIES[i] for i in sim.cat_ids]
        self.names = [c["name"] for c in self.cats]
        self.so_far = [np.array([t.get(s, 0.0) for s in RAW_STATS]) for t in so_far]
        self.playing = {d: set(g["pro_team_id"]) for d, g in sim.pro[sim.pro["scoring_period"].isin(periods)].groupby("scoring_period")}
        self.roster = sim.roster_of(me)
        self.active = [int(p) for p in self.roster[self.roster["lineup_slot"] != 13]["player_id"] if p in sim.players.index]
        self._draws, self._cand = {}, {}
        self.theirs = self.values(sim.project_team(opp, sim.roster_of(opp), periods, 1).samples[RAW_STATS].to_numpy() + self.so_far[1])

    def values(self, total):
        col = {s: total[:, k] for k, s in enumerate(RAW_STATS)}
        out = []
        for c in self.cats:
            if "ratio" in c:
                made, att = (col[s] for s in c["ratio"])
                out.append(np.divide(made, att, out=np.zeros_like(made), where=att > 0))
            else:
                out.append(-col[c["name"]] if c.get("lower_is_better") else col[c["name"]])
        return np.array(out)

    def chances(self, total):
        """(chance to win the week, chance per category) from my simulated totals for the days left."""
        mine = np.maximum(total + len(self.periods) * self.sim.lean.get(self.me, 0.0), 0.0) + self.so_far[0]
        sign = np.sign(self.values(mine) - self.theirs)
        return float((np.sign(sign.sum(axis=0)).mean() + 1) / 2), (sign.mean(axis=1) + 1) / 2

    def plays(self, pid, day):
        """(player, worth, slots) and his chance to play that day, or None."""
        if (pid, day) not in self._cand:
            sim, p = self.sim, None
            if sim.players.at[pid, "pro_team_id"] in self.playing.get(day, ()) and (q := sim._availability(pid, 12, day)) > 0:
                p = (pid, float(sim.values.get(pid, 0.0)) * q, list(sim.players.at[pid, "eligible_slots"])), q
            self._cand[pid, day] = p
        return self._cand[pid, day]

    def starters(self, players, day):
        return fill_lineup([c[0] for p in players if (c := self.plays(p, day))], self.sim.slots)

    def games(self, pid, day=0):
        return [d for d in self.periods if d >= day and self.plays(pid, d)]

    def by_day(self, pid, day):
        """The player's simulated numbers of one day, for the search."""
        if (pid, day) not in self._draws:
            self._draws[pid, day] = self.sim.draws(pid, np.array([self.plays(pid, day)[1]]), 100 + day)
        return self._draws[pid, day]

    def rosters(self, moves):
        """Who is on my team on each day once the moves are made."""
        out = {}
        for d in self.periods:
            team = list(self.active)
            for day, add, drop in sorted(moves):
                if day <= d:
                    team = [p for p in team if p != drop] + [add]
            out[d] = team
        return out

    def outcome(self, moves):
        """Chances with these moves, from the same draws as the forecast of the week itself."""
        starts = {}
        for d, team in self.rosters(moves).items():
            for p in self.starters(team, d):
                starts.setdefault(p, []).append(self.plays(p, d)[1])
        return self.chances(sum((self.sim.draws(p, np.array(q), 0) for p, q in starts.items()), np.zeros((self.sim.n_sims, len(RAW_STATS)))))

    def candidates(self, hurt, n=25):
        pool = free_agent_candidates(self.sim, self.periods, 10_000)
        pool = pool[~pool["player_id"].isin(hurt)].set_index("player_id")
        rates = self.sim.rates.reindex(pool.index)[RAW_STATS].fillna(0.0)
        adds = list(pool.index[:n])
        for c in self.cats:
            if c.get("lower_is_better"):
                continue
            if "ratio" in c:  # the most makes above what an average shooter would hit
                made, att = c["ratio"]
                worth = rates[made] - rates[att] * rates[made].sum() / max(rates[att].sum(), 1)
            else:
                worth = rates[c["name"]]
            adds += [p for p in worth.nlargest(4).index if p not in adds]
        return [int(a) for a in adds], {int(p) for p in pool.index[pool["status"] == "WAIVERS"]}

    def search(self, hurt, count: int):
        """Up to `count` moves as (day, add, drop), in the order of the days."""
        adds, waivers = self.candidates(hurt)
        spare = sorted(self.active, key=lambda p: self.sim.values.get(p, -99.0))[:2]
        first = self.periods[0]
        moves = []

        def score(total):
            week, each = self.chances(total)
            return week + 0.02 * each[open_].sum()  # equal weeks: the one that helps in more categories still in play
        lineup = {d: self.starters(t, d) for d, t in self.rosters([]).items()}
        total = sum((self.by_day(p, d) for d, ps in lineup.items() for p in ps), np.zeros((self.sim.n_sims, len(RAW_STATS))))
        open_ = self.chances(total)[1] >= LOST
        now = score(total)
        for _ in range(count):
            teams, best = self.rosters(moves), None
            used, gone = {a for _, a, _ in moves}, {x: d for d, _, x in moves}
            for add in adds:
                if add in used:
                    continue
                for day in self.games(add):
                    if add in waivers and day < first + 2:  # a claim takes a day or two
                        continue
                    for drop in [p for p in [*spare, *used] if p in teams[day] and gone.get(p, 0) <= day and p not in gone]:
                        new, change = {}, 0.0
                        for d in self.periods:
                            if d >= day:
                                new[d] = self.starters([p for p in teams[d] if p != drop] + [add], d)
                                for p in new[d] - lineup[d]:
                                    change = change + self.by_day(p, d)
                                for p in lineup[d] - new[d]:
                                    change = change - self.by_day(p, d)
                        got = score(total + change)
                        if best is None or got > best[0]:
                            best = got, (day, add, drop), new, change
            if best is None or best[0] - now < 0.004:
                break
            now, move, new, change = best
            moves.append(move)
            lineup.update(new)
            total = total + change
        return sorted(moves), waivers
