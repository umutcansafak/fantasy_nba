"""Daily collector: `python -m fantasy.collect` (add --public to test without a league)."""
import argparse
from datetime import datetime

import pandas as pd

from .config import DATA_DIR, DEFAULT_CATEGORY_IDS, load_settings
from .espn_client import (ET, EspnClient, parse_game_logs, parse_games, parse_league, parse_players,
                          parse_pro_schedule)
from .nba_players import played_this_season
from .nba_schedule import DEFAULT_SLOT_COUNTS, period_dates, period_for, resolve_matchup_periods
from . import leagues, store, yahoo_client


# ESPN lists about 1,100 players; those past the fantasy pool are kept for the Players and Betting pages.
ALL_PLAYERS = 1500


def yahoo_league(data: dict, everyone: pd.DataFrame, pro: pd.DataFrame, today) -> dict:
    """A Yahoo league as `parse_league` gives an ESPN one, with its weeks in ESPN's scoring periods (days)."""
    league = yahoo_client.parse_league(data, everyone)
    meta, days = league["meta"], period_dates(pro)
    weeks = {w: [p for p, d in sorted(days.items()) if a <= d <= b] for w, (a, b) in sorted(meta.pop("matchup_dates").items())}
    meta.update(matchup_periods=weeks, current_scoring_period=period_for(today, pro), first_scoring_period=1, final_scoring_period=max(days))
    return league


def collect(public: bool = False, root=DATA_DIR, pool_size: int = 450, yahoo: str | None = None) -> dict:
    public = public or bool(yahoo)  # a Yahoo league uses ESPN's public players
    settings = load_settings()
    client = EspnClient(settings)
    today = datetime.now(ET).date()

    raw_schedule = client.pro_schedule()
    pro = parse_pro_schedule(raw_schedule)
    everyone = None
    if yahoo:
        everyone = client.player_pool(period_for(today, pro), limit=max(ALL_PLAYERS, pool_size), public=True)
        league = yahoo_league(yahoo_client.YahooClient().league(yahoo), parse_players(everyone, settings.season)[0], pro, today)
    elif public:
        league = {
            "teams": pd.DataFrame(columns=["team_id", "abbrev", "name", "owner", "wins", "losses", "ties"]),
            "rosters": pd.DataFrame(columns=["team_id", "player_id", "lineup_slot"]),
            "matchups": pd.DataFrame(),
            "meta": {"league_name": "Public player pool (no league)",
                     "category_ids": DEFAULT_CATEGORY_IDS,
                     "lineup_slot_counts": DEFAULT_SLOT_COUNTS,
                     "matchup_weeks": None,
                     "current_scoring_period": period_for(today, pro)},
        }
    else:
        league = parse_league(client.league())

    meta = league["meta"]
    if not yahoo:
        meta["matchup_periods"] = resolve_matchup_periods(pro, meta.pop("matchup_weeks"))
    live = meta.get("current_matchup_days")
    if live and not set(live) <= set(meta["matchup_periods"].get(meta["current_matchup_period"], [])):
        print(f"WARNING: ESPN's live matchup covers days {live}, which doesn't match the computed "
              f"week {meta['current_matchup_period']}; week boundaries may be off.")
    meta.update(league_id=yahoo or settings.league_id, season=settings.season, team_id=meta.get("team_id") or settings.team_id, collected_at=datetime.now(ET).isoformat(),
                public=public and not yahoo)
    period = meta["current_scoring_period"] or 1
    everyone = everyone or client.player_pool(period, limit=max(ALL_PLAYERS, pool_size), public=public)
    pool = everyone[:pool_size]  # sorted by ownership; simulations and game logs use only these
    # deep-bench rostered players can fall outside the top-N by ownership
    missing = set(league["rosters"]["player_id"]) - {e["player"]["id"] for e in pool}
    if missing:
        pool = pool + ([e for e in everyone if e["player"]["id"] in missing] if yahoo else
                       client.player_pool(period, limit=len(missing), ids=sorted(missing)))
    players, logs = parse_players(pool, settings.season)
    nba_players = parse_players(everyone, settings.season)[0]
    if yahoo:  # who has whom is Yahoo's, not ESPN's
        owner = dict(zip(league["rosters"]["player_id"], league["rosters"]["team_id"]))
        for t in (players, nba_players):
            t["on_team_id"] = t["player_id"].map(owner).fillna(0).astype(int)
            t["status"] = ["ONTEAM" if o else "FREEAGENT" for o in t["on_team_id"]]
    nba_players = played_this_season(nba_players)

    tables = {"teams": league["teams"], "rosters": league["rosters"], "players": players,
              "matchups": league["matchups"], "pro_schedule": pro, "nba_players": nba_players}
    day = today.isoformat()
    store.save_snapshot(day, tables, meta, root)
    all_logs = store.merge_game_logs(logs, root)
    store.merge_game_logs(parse_game_logs(everyone, settings.season), root, "nba_game_logs")
    parse_games(raw_schedule).to_parquet(root / "nba_games.parquet", index=False)
    return {"day": day, "teams": len(league["teams"]), "rostered": len(league["rosters"]),
            "players": len(players), "nba_players": len(nba_players), "free_agents": int((players["on_team_id"] == 0).sum()),
            "game_logs_today": len(logs), "game_logs_total": len(all_logs)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--public", action="store_true", help="skip the league; fetch the public player pool only")
    ap.add_argument("--pool-size", type=int, default=450)
    ap.add_argument("--yahoo", metavar="LEAGUE_KEY", help="collect this Yahoo league into data/leagues/<key> (see yahoo_client.py)")
    ap.add_argument("--only", action="store_true", help="leave out the leagues in leagues.json")
    args = ap.parse_args()
    root = DATA_DIR / "leagues" / f"yahoo-{args.yahoo}" if args.yahoo else DATA_DIR
    try:
        summary = collect(public=args.public, root=root, pool_size=args.pool_size, yahoo=args.yahoo)
    except yahoo_client.YahooError as e:
        raise SystemExit(str(e))
    for k, v in summary.items():
        print(f"{k:>16}: {v}")
    if not (args.only or args.public or args.yahoo):
        leagues.collect()


if __name__ == "__main__":
    main()
