"""Yahoo Fantasy leagues, turned into the same tables as an ESPN league.

Only the league itself comes from Yahoo (settings, teams, rosters, matchups; read only). Players' numbers, the NBA
schedule and injuries still come from ESPN, so Yahoo's players are matched to ESPN's by name.

Yahoo must approve an app before it can read fantasy data: https://sports.yahoo.com/developer/access/
Once: put YAHOO_CLIENT_ID and YAHOO_CLIENT_SECRET in .env, then `python -m fantasy.yahoo_client login`.
`python -m fantasy.yahoo_client leagues` lists the account's NBA leagues, and
`python -m fantasy.collect --yahoo <league key>` collects one of them.
"""
import argparse
import getpass
import os
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date
from urllib.parse import urlencode

import pandas as pd
import requests
from dotenv import set_key

from .config import ROOT, STAT_IDS

AUTHORIZE = "https://api.login.yahoo.com/oauth2/request_auth"
TOKEN = "https://api.login.yahoo.com/oauth2/get_token"
API = "https://fantasysports.yahooapis.com/fantasy/v2"
NO_BROWSER = "oob"  # Yahoo shows the code on its page instead of sending it to a website

# Yahoo's display name of a category -> our category id
CATEGORY_IDS = {"FG%": "19", "FT%": "20", "3PTM": "17", "PTS": "0", "REB": "6", "AST": "3", "ST": "2", "BLK": "1", "TO": "11"}
MADE_OF = {"FGM/A": ("FGM", "FGA"), "FTM/A": ("FTM", "FTA")}
SLOTS = {"PG": 0, "SG": 1, "SF": 2, "PF": 3, "C": 4, "G": 5, "F": 6, "Util": 11, "BN": 12, "IL": 13, "IL+": 13}
TEAM_CODES = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "SA": "SAS", "PHO": "PHX", "UTAH": "UTA", "WSH": "WAS"}


class YahooError(RuntimeError):
    pass


def _token(**grant) -> dict:
    client, secret = os.getenv("YAHOO_CLIENT_ID"), os.getenv("YAHOO_CLIENT_SECRET")
    if not client or not secret:
        raise YahooError("YAHOO_CLIENT_ID and YAHOO_CLIENT_SECRET are not set. Yahoo gives them once it approves the app.")
    r = requests.post(TOKEN, auth=(client, secret), data={"redirect_uri": NO_BROWSER, **grant}, timeout=60)
    if r.status_code != 200:
        raise YahooError(f"Yahoo refused the sign-in ({r.status_code}). Run `python -m fantasy.yahoo_client login` again.")
    return r.json()


def _parse(text: str) -> ET.Element:
    """XML without its namespace, so elements can be found by their plain names."""
    return ET.fromstring(re.sub(r'\sxmlns="[^"]+"', "", text))


class YahooClient:
    def __init__(self):
        refresh = os.getenv("YAHOO_REFRESH_TOKEN")
        if not refresh:
            raise YahooError("YAHOO_REFRESH_TOKEN is not set. Run `python -m fantasy.yahoo_client login` first.")
        token = _token(grant_type="refresh_token", refresh_token=refresh)
        if token.get("refresh_token", refresh) != refresh:
            if (ROOT / ".env").exists():
                set_key(ROOT / ".env", "YAHOO_REFRESH_TOKEN", token["refresh_token"])
            print("WARNING: Yahoo replaced the refresh token; where it is kept as a secret, update it.")
        self.session = requests.Session()
        self.session.headers["Authorization"] = f"Bearer {token['access_token']}"

    def get(self, path: str) -> ET.Element:
        r = self.session.get(f"{API}/{path}", timeout=60)
        if r.status_code in (401, 403):
            raise YahooError(f"Yahoo returned {r.status_code}: the app isn't approved for fantasy data, or this account can't see the league.")
        r.raise_for_status()
        return _parse(r.text)

    def leagues(self) -> list[dict]:
        root = self.get("users;use_login=1/games;game_keys=nba/leagues")
        return [{k: x.findtext(k) for k in ("league_key", "name", "num_teams", "scoring_type")} for x in root.iter("league")]

    def league(self, key: str) -> dict:
        """The answers `parse_league` needs."""
        settings = self.get(f"league/{key}/settings")
        last = int(settings.findtext(".//league/end_week"))
        return {"settings": settings, "standings": self.get(f"league/{key}/standings"),
                "rosters": self.get(f"league/{key}/teams/roster/players"),
                "weeks": [self.get(f"league/{key}/scoreboard;week={w}") for w in range(1, last + 1)]}


def plain(name: str) -> str:
    """A name without accents, dots and Jr./III, for matching the two sites."""
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", re.sub(r"\s(jr|sr|ii|iii|iv|v)\.?$", "", name.strip()))


def match_players(names: list[tuple[str, str]], players: pd.DataFrame) -> tuple[dict, list]:
    """((name, NBA team) -> ESPN player id, those not found). The team decides between two players with one name."""
    by_name = {}
    for r in players.itertuples(index=False):
        by_name.setdefault(plain(r.name), []).append((r.pro_team, int(r.player_id)))
    found, missing = {}, []
    for name, team in names:
        same = by_name.get(plain(name), [])
        here = [p for t, p in same if t == TEAM_CODES.get(team.upper(), team.upper())]
        pick = here if len(here) == 1 else [p for _, p in same]
        if len(pick) == 1:
            found[name, team] = pick[0]
        else:
            missing.append((name, team))
    return found, missing


def _int(node, path, default=0):
    text = node.findtext(path)
    return int(text) if text and text.lstrip("-").isdigit() else default


def _scores(team: ET.Element, shown: dict[str, str]) -> dict[str, float]:
    """Our stat id -> the team's total of the week, from Yahoo's stat id -> display name."""
    out = {}
    for s in team.findall("./team_stats/stats/stat"):
        name, value = shown.get(s.findtext("stat_id")), (s.findtext("value") or "").strip()
        try:
            if name in MADE_OF:
                out.update({STAT_IDS[k]: float(v) for k, v in zip(MADE_OF[name], value.split("/"), strict=True)})
            elif name in CATEGORY_IDS:
                out[CATEGORY_IDS[name]] = float(value)
        except ValueError:
            pass  # nothing played yet: "-", "-/-" or empty
    return out


def parse_league(data: dict, players: pd.DataFrame) -> dict:
    """The same tables and settings as `espn_client.parse_league`. `players`: ESPN's players, with player_id, name, pro_team."""
    league = data["settings"].find(".//league")
    settings = league.find("settings")
    if league.findtext("scoring_type") != "head":
        raise YahooError(f"{league.findtext('name')} doesn't play head-to-head categories, which is all this site can show.")
    stats = settings.findall("./stat_categories/stats/stat")
    shown = {s.findtext("stat_id"): s.findtext("display_name") for s in stats}
    counted = [s.findtext("display_name") for s in stats if s.findtext("is_only_display_stat") != "1" and s.findtext("enabled") != "0"]
    unknown = [c for c in counted if c not in CATEGORY_IDS]
    if unknown:
        print(f"WARNING: categories this site doesn't know are left out: {', '.join(unknown)}")
    slots = {}
    for p in settings.findall("./roster_positions/roster_position"):
        name = p.findtext("position")
        if name not in SLOTS:
            raise YahooError(f"Unknown lineup position {name}")
        slots[SLOTS[name]] = slots.get(SLOTS[name], 0) + int(p.findtext("count"))

    teams, mine = [], None
    for place, t in enumerate(data["standings"].iter("team"), 1):
        tid = int(t.findtext("team_id"))
        if t.findtext("is_owned_by_current_login") == "1":
            mine = tid
        name, record = t.findtext("name"), "./team_standings/outcome_totals/"
        teams.append({"team_id": tid, "abbrev": name[:4].upper(), "name": name,
                      "owner": ", ".join(m.findtext("nickname") or "" for m in t.findall("./managers/manager")),
                      "wins": _int(t, record + "wins"), "losses": _int(t, record + "losses"), "ties": _int(t, record + "ties"),
                      "playoff_seed": _int(t, "./team_standings/rank", place)})

    entries = [(int(t.findtext("team_id")), p.findtext("./name/full"), p.findtext("editorial_team_abbr") or "",
                SLOTS.get(p.findtext("./selected_position/position"), 12))
               for t in data["rosters"].iter("team") for p in t.findall("./roster/players/player")]
    found, missing = match_players([(n, nba) for _, n, nba, _ in entries], players)
    if missing:
        print(f"WARNING: not found among ESPN's players: {', '.join(n for n, _ in missing)}")
    rosters = [{"team_id": t, "player_id": found[n, nba], "lineup_slot": slot} for t, n, nba, slot in entries if (n, nba) in found]

    matchups, dates = [], {}
    for root in data["weeks"]:
        for m in root.iter("matchup"):
            week, sides = int(m.findtext("week")), m.findall("./teams/team")
            dates[week] = tuple(date.fromisoformat(m.findtext(k)) for k in ("week_start", "week_end"))
            if len(sides) != 2:
                continue
            keys = [t.findtext("team_key") for t in sides]
            won = [w.findtext("winner_team_key") for w in m.findall("./stat_winners/stat_winner")]
            over, best = m.findtext("status") == "postevent", m.findtext("winner_team_key")
            winner = "UNDECIDED" if not over else "HOME" if best == keys[0] else "AWAY" if best == keys[1] else "TIE"
            for i, t in enumerate(sides):
                base = {"matchup_period": week, "team_id": int(t.findtext("team_id")), "opponent_id": int(sides[1 - i].findtext("team_id")),
                        "winner": winner, "cat_wins": won.count(keys[i]), "cat_losses": won.count(keys[1 - i]),
                        "cat_ties": len(won) - won.count(keys[0]) - won.count(keys[1])}
                scores = _scores(t, shown) if m.findtext("status") != "preevent" else {}
                matchups += [{**base, "stat_id": s, "score": v} for s, v in scores.items()] or [{**base, "stat_id": None, "score": None}]

    playoffs = _int(settings, "playoff_start_week")
    return {
        "teams": pd.DataFrame(teams), "matchups": pd.DataFrame(matchups),
        "rosters": pd.DataFrame(rosters, columns=["team_id", "player_id", "lineup_slot"]),
        "meta": {"league_name": league.findtext("name"), "category_ids": [CATEGORY_IDS[c] for c in counted if c in CATEGORY_IDS],
                 "lineup_slot_counts": slots, "matchup_dates": dates, "team_id": mine,
                 "regular_matchups": playoffs - 1 if playoffs else _int(league, "end_week"),
                 "playoff_teams": _int(settings, "num_playoff_teams"), "current_matchup_period": _int(league, "current_week", 1)},
    }


def login():
    """Connect a Yahoo account once; the site then reads its leagues without asking again."""
    client = os.getenv("YAHOO_CLIENT_ID")
    if not client:
        raise YahooError("Put YAHOO_CLIENT_ID and YAHOO_CLIENT_SECRET in .env first.")
    print("Open this page, sign in to Yahoo and allow the app:\n")
    print(f"{AUTHORIZE}?{urlencode({'client_id': client, 'redirect_uri': NO_BROWSER, 'response_type': 'code'})}\n")
    token = _token(grant_type="authorization_code", code=getpass.getpass("Paste the code Yahoo shows (it stays hidden): ").strip())
    set_key(ROOT / ".env", "YAHOO_REFRESH_TOKEN", token["refresh_token"])
    print("Connected. The key is saved in .env, which git ignores.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Connect a Yahoo account and list its NBA leagues.")
    ap.add_argument("what", choices=["login", "leagues"])
    try:
        if ap.parse_args().what == "login":
            login()
        else:
            for x in YahooClient().leagues():
                print(f"{x['league_key']:<16} {x['name']} ({x['num_teams']} teams, {x['scoring_type']})")
    except YahooError as e:
        raise SystemExit(str(e))
