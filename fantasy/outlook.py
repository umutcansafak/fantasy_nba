"""What a trade does to the rest of my season: every remaining week, against its real opponent.

For each remaining week both rosters are put into daily lineups on the real NBA schedule, which gives expected
starts per player, and from those a normal distribution per category (as in trades.py). A team's forecast is
then pulled part of the way toward what it really scored per day in the weeks already played, because managers
stream, rest and sit players in ways a roster alone doesn't show. The chance to win the week follows from the
nine category chances. Playoff opponents aren't known yet, so those weeks average over the league.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import CATEGORIES, RAW_STATS, STAT_IDS
from .lineup import fill_lineup
from .trades import DTD_AVAILABILITY, OUT_AVAILABILITY, STATS, Trade, TradeModel, _phi, fairness, perceived_values

# Fitted by replaying weeks 2-9 of 2026-27 (48 matchups) from the snapshots taken before each week: against
# rosters alone, the error on who wins the week fell from 0.68 to 0.60 (log loss, a coin flip is 0.69).
PAST_WEIGHT = 0.6
PAST_WEEKS = 3       # played weeks after which the past gets half of that weight
SPREAD = 1.4         # real weeks vary more than the players' own game-to-game spread
PLAYOFF_WEIGHT = 2.0


@dataclass
class Outlook:
    """One team's remaining weeks."""
    weeks: pd.DataFrame      # week, opponent_id (None = playoffs), playoff, days, p_win, expected_cats
    cats: dict               # category -> average chance to win it in a week

    @property
    def chance(self) -> float:
        """Average chance to win a week; playoff weeks count double."""
        w = np.where(self.weeks["playoff"], PLAYOFF_WEIGHT, 1.0)
        return float(np.average(self.weeks["p_win"], weights=w))

    def wins(self) -> float:
        return float(self.weeks.loc[~self.weeks["playoff"], "p_win"].sum())


@dataclass
class TradeEffect:
    me: tuple                # (Outlook before, Outlook after)
    them: tuple
    fairness: float          # 0-100, as in trades.fairness
    moves: list              # (team_id, "drops" or "adds", player_id) needed to keep the roster size

    @property
    def gain(self) -> float:
        return self.me[1].chance - self.me[0].chance

    @property
    def their_gain(self) -> float:
        return self.them[1].chance - self.them[0].chance


def week_chance(p: np.ndarray) -> np.ndarray:
    """P(more categories won than lost) from per-category chances on the last axis."""
    dist = np.zeros(p.shape[:-1] + (p.shape[-1] + 1,))
    dist[..., 0] = 1.0
    for i in range(p.shape[-1]):
        q = p[..., i, None]
        dist = dist * (1 - q) + np.concatenate([np.zeros_like(q), dist[..., :-1]], -1) * q
    n = p.shape[-1]
    k = np.arange(n + 1)
    return (dist * np.where(2 * k > n, 1.0, np.where(2 * k == n, 0.5, 0.0))).sum(-1)


class SeasonOutlook(TradeModel):
    def __init__(self, sim, weeks: list[int] | None = None):
        super().__init__(sim)
        meta = self.snap["meta"]
        periods = {int(k): [int(d) for d in v] for k, v in meta["matchup_periods"].items()}
        now = sim.first_open_period()
        self.regular = meta.get("regular_matchups") or sum(1 for d in periods.values() if len(d) <= 7)
        # a trade needs a day or two to go through, so it counts from the first week that hasn't started
        self.weeks = weeks or [w for w in sorted(periods) if min(periods[w]) > now]
        self.days = {w: periods[w] for w in self.weeks}
        all_days = [d for w in self.weeks for d in self.days[w]]
        pro = sim.pro[sim.pro["scoring_period"].isin(all_days)]
        self.playing = pro.groupby("scoring_period")["pro_team_id"].agg(set).to_dict()
        m = self.snap["matchups"].drop_duplicates(["matchup_period", "team_id"])
        self.opponent = {(int(w), int(t)): int(o) for w, t, o in
                         zip(m["matchup_period"], m["team_id"], m["opponent_id"]) if pd.notna(o)}
        self.past = self._past_rates(periods)
        self.base = {t: self.team_weeks(self.roster[t]) for t in self.teams}
        self._past_shift = {t: self._shift(t) for t in self.teams}

    # ------------------------------------------------------------ inputs

    def _past_rates(self, periods):
        """team -> (raw totals per day over finished weeks, number of finished weeks)."""
        m = self.snap["matchups"].dropna(subset=["stat_id"])
        m = m[m["winner"] != "UNDECIDED"]
        names = {v: k for k, v in STAT_IDS.items()}
        m = m.assign(stat=m["stat_id"].astype(str).map(names))
        m = m[m["stat"].isin(STATS)]
        out = {}
        for t, g in m.groupby("team_id"):
            days = sum(len(periods[int(w)]) for w in g["matchup_period"].unique())
            tot = g.groupby("stat")["score"].sum()
            if set(STATS) <= set(tot.index):
                out[int(t)] = (tot[STATS].to_numpy(float) / days, g["matchup_period"].nunique())
        return out

    def _plays(self, pid: int, day: int) -> float:
        p = self.status[pid]
        if p[0] in ("OUT", "SUSPENSION", "INJURY_RESERVE"):
            if p[1] is not None:
                return 1.0 if self.sim.dates[day] >= p[1] else 0.0
            return OUT_AVAILABILITY
        return DTD_AVAILABILITY if p[0] == "DAY_TO_DAY" else 1.0

    @property
    def status(self):
        if not hasattr(self, "_status"):
            pl = self.sim.players
            ret = pl["expected_return"] if "expected_return" in pl else pd.Series(None, index=pl.index)
            self._status = {int(i): (s, pd.Timestamp(r).date() if r is not None and pd.notna(r) else None)
                            for i, s, r in zip(pl.index, pl["injury_status"], ret)}
        return self._status

    def games_left(self, pid: int) -> int:
        """NBA games of the player's team from the next fantasy week to the end of our playoffs."""
        team = self.sim.players.at[pid, "pro_team_id"]
        return sum(team in t for t in self.playing.values())

    def expected_starts(self, roster) -> dict[int, np.ndarray]:
        """player -> expected starts per remaining week, after daily lineup limits."""
        pl, vals = self.sim.players, self.sim.values
        roster = [int(p) for p in roster if p in pl.index]
        info = [(p, float(vals.get(p, 0.0)), pl.at[p, "pro_team_id"], list(pl.at[p, "eligible_slots"])) for p in roster]
        out = {p: np.zeros(len(self.weeks)) for p in roster}
        for i, w in enumerate(self.weeks):
            for d in self.days[w]:
                teams = self.playing.get(d, ())
                cands, prob = [], {}
                for p, v, team, slots in info:
                    if team in teams and (q := self._plays(p, d)) > 0:
                        prob[p] = q
                        cands.append((p, v * q, slots))
                for p in fill_lineup(cands, self.sim.slots):
                    out[p][i] += prob[p]
        return out

    # ----------------------------------------------------------- scoring

    def team_weeks(self, roster):
        """(mean, var, cov) of the raw totals for every remaining week: arrays (weeks, stats)."""
        starts = self.expected_starts(roster)
        n = len(self.weeks)
        mean, var, cov = np.zeros((n, len(STATS))), np.zeros((n, len(STATS))), np.zeros((n, 2))
        for p, g in starts.items():
            mean += g[:, None] * self.mean[p]
            var += g[:, None] * self.var[p]
            cov += g[:, None] * self.cov[p]
        return mean, var, cov

    def _shift(self, team):
        """Raw totals per day to add so the forecast leans toward the team's own played weeks."""
        rate, n = self.past.get(team, (None, 0))
        if not n:
            return np.zeros(len(STATS))
        model = self.base[team][0].sum(0) / max(sum(len(d) for d in self.days.values()), 1)
        return PAST_WEIGHT * n / (n + PAST_WEEKS) * (rate - model)

    def lean(self) -> dict[int, np.ndarray]:
        """The same pull toward each team's played weeks, per day and in the order of RAW_STATS, for Simulator.lean."""
        return {t: np.array([dict(zip(STATS, s)).get(c, 0.0) for c in RAW_STATS]) for t, s in self._past_shift.items()}

    def _dist(self, team, moments):
        """Category means and spreads per week. The past is a property of the manager, so a trade keeps it."""
        mean, var, cov = moments
        n_days = np.array([len(self.days[w]) for w in self.weeks])[:, None]
        mu, sd = self.cat_dists(np.maximum(mean + n_days * self._past_shift[team], 0.0), var, cov)
        return mu, sd * SPREAD

    def _chances(self, a, b):
        z = (a[0] - b[0]) / np.sqrt(a[1] ** 2 + b[1] ** 2)
        lower = np.array([bool(c.get("lower_is_better")) for c in self.cats])
        return np.where(lower, 1 - _phi(z), _phi(z))

    def outlook(self, team: int, changed: dict | None = None) -> Outlook:
        """`changed`: team -> new weekly moments, for the teams in a trade."""
        moments = self.base | (changed or {})
        dists = {t: self._dist(t, moments[t]) for t in self.teams}
        rows, cat_p, weights = [], [], []
        for i, w in enumerate(self.weeks):
            opp = self.opponent.get((w, team)) if w <= self.regular else None
            opp = opp if opp in self.teams else None  # a team without a roster counts as unknown
            against = [opp] if opp is not None else [t for t in self.teams if t != team]
            p = np.stack([self._chances((dists[team][0][i], dists[team][1][i]), (dists[o][0][i], dists[o][1][i]))
                          for o in against])
            playoff = w > self.regular
            rows.append({"week": w, "opponent_id": opp, "playoff": playoff, "days": len(self.days[w]),
                         "p_win": float(week_chance(p).mean()), "expected_cats": float(p.mean(0).sum())})
            cat_p.append(p.mean(0))
            weights.append(PLAYOFF_WEIGHT if playoff else 1.0)
        avg = np.average(np.stack(cat_p), axis=0, weights=weights)
        return Outlook(pd.DataFrame(rows), dict(zip([c["name"] for c in self.cats], avg)))

    def forecast(self, week: int) -> pd.DataFrame:
        """Expected category totals of every team in a coming week: team_id, one column per category."""
        i = self.weeks.index(week)
        return pd.DataFrame([{"team_id": t, **dict(zip([c["name"] for c in self.cats], self._dist(t, self.base[t])[0][i]))}
                             for t in self.teams])

    # ------------------------------------------------------------ trades

    def _worth(self, pid: int) -> float:
        """Rest-of-season value of a bench spot: per-game value times games he should play."""
        return (float(self.sim.values.get(pid, -9.0)) + 5.0) * self.weekly_games.get(pid, 0.0)

    def free_agent(self) -> int | None:
        """The most useful healthy player nobody owns."""
        if not hasattr(self, "_free"):
            pl = self.sim.players
            free = [int(p) for p in pl.index[pl["injury_status"] == "ACTIVE"] if int(p) not in self.slot]
            self._free = max(free, key=self._worth, default=None)
        return self._free

    def _fit_roster(self, team, out, into, moves):
        """New roster at the old size: drop the least useful players, or fill one open spot from free agency."""
        old = self.roster[team]
        new = [p for p in old if p not in out] + list(into)
        while len(new) > len(old):
            worst = min((p for p in new if p not in into), key=self._worth)
            new.remove(worst)
            moves.append((team, "drops", worst))
        if len(new) < len(old) and self.free_agent() is not None:
            new.append(self.free_agent())
            moves.append((team, "adds", self.free_agent()))
        return new

    def trade(self, me: int, partner: int, give, get) -> TradeEffect:
        give, get, moves = [int(p) for p in give], [int(p) for p in get], []
        changed = {me: self.team_weeks(self._fit_roster(me, give, get, moves)),
                   partner: self.team_weeks(self._fit_roster(partner, get, give, moves))}
        mine, theirs = ((self.outlook(t), self.outlook(t, changed)) for t in (me, partner))
        # the two sides' gains in categories per week, and how equal the players look
        gains = [float(b.weeks["expected_cats"].mean() - a.weeks["expected_cats"].mean()) for a, b in (mine, theirs)]
        worth = perceived_values(self.sim, self.slot)
        score = fairness(Trade(partner, tuple(give), tuple(get), *gains, {}, {}), worth)[0] if give and get else 0.0
        return TradeEffect(mine, theirs, score, moves)
