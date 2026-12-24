# Fantasy NBA matchup simulator

Pulls your ESPN H2H 9-cat league every day and, for any week, simulates both
lineups 5,000 times from players' real box scores, giving a projected range and
a P(win) for each category, plus which free agents would swing it.

## How the data is fetched
ESPN has no official API, but the fantasy site is a JS app reading JSON from
`lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/2027/...`.
`fantasy/espn_client.py` calls those endpoints directly:

| Data | Endpoint / view | Auth |
|---|---|---|
| Teams, rosters, lineup slots, matchup schedule & weekly category scores | `leagues/{id}?view=mTeam,mRoster,mMatchup,mSettings` | league cookies |
| Player pool (rostered + free agents), injuries, season / last-15 / projected splits, last 40 per-game box scores | `leagues/{id}?view=kona_player_info` | league cookies |
| NBA schedule (games per team per day) | `seasons/2027?view=proTeamSchedules_wl` | public |

## Setup
1. `python3 -m venv .venv && .venv/bin/pip install --only-binary=:all: -r requirements.txt`
2. `cp .env.example .env` and fill in:
   - `LEAGUE_ID`: from `fantasy.espn.com/basketball/league?leagueId=...`
   - `TEAM_ID`: from your team page URL (`teamId=...`)
   - `ESPN_S2`, `SWID`: Chrome DevTools → Application → Cookies → `https://fantasy.espn.com`
     (needed for private leagues; they last for months; refresh them if you get 401s)
3. `.venv/bin/python -m fantasy.collect`, which writes `data/snapshots/<today>/` and `data/game_logs.parquet`
4. `.venv/bin/streamlit run app.py`

Try it without a league: `python -m fantasy.collect --public` stores the public
player pool, and the app then shows a demo league of two drafted teams.

## Daily collection (GitHub Actions)
Push this folder to GitHub. The league (286070) is public, so no secrets are
needed; if it ever goes private, add `ESPN_S2` and `SWID` as repo secrets. `.github/workflows/collect.yml` runs every day at
00:30 UTC (GitHub starts it 7-10 hours late, so it actually runs mid-morning UTC, after the night's games) and commits the new snapshot; `git pull` before opening the dashboard.
Run it once by hand from the Actions tab (“Run workflow”).

## The site (GitHub Pages)
After collecting, the same workflow runs `python -m fantasy.report` and publishes https://umutcansafak.github.io/fantasy_nba/.
Nothing has to run on anyone's computer. Seven pages: Matchup (every week of the season), Players, Betting, Trades, Season,
Impact and Playoffs. "My team" at the top works for all teams and is remembered in the browser.
- `fantasy/site_data.py` works everything out once and writes small JSON files, so each page loads only what it shows.
- `fantasy/web/` has the pages' JavaScript and CSS (no build step); `fantasy/pages_site.py` puts the site together with the
  look shared with the dashboard (`fantasy/ui.py`).
- Two calculations run in the browser, because the choices are too many to work out beforehand: what a trade does
  (`web/trade_model.js`, same as `fantasy/outlook.py`) and who gains when players are hurt (`web/playoffs.js`, same as
  `fantasy/absence.py`). Change them together.
- `umutcan.html` is a second view of the same data: one page with the title race, this week, what to do and the playoff threats.
  Its code and style (`web/umutcan.js`, `web/umutcan.css`) are separate, so either design can change without the other. Only the
  data files are shared: run `python -m tests.umutcan_view_test` after changing `site_data.py` or `daily.py`.
- Health labels are as of the daily update. `league.html` and `lab.html` are linked at the bottom of every page.

To look at it locally: `python -m fantasy.report --out site`, then `python -m http.server -d site`.

## This week (`fantasy/live.py`, `fantasy/home_view.py`)
The dashboard opens on the live matchup against your scheduled opponent, in plain language: one sentence on
how the week is going, then the nine categories from your best chance to your worst with a line under the
fifth, since five categories win the week. Next to it: which categories to work on, which are going well and
which to leave. Categories are Safe (≥90% to win), Ahead, Close (35–65%), Behind or Almost lost (≤10%). Another week or
opponent shows the same view as a projection. It stays on the live week until its last day is played.
A row of week tiles (`fantasy/week_strip.py`) opens any week; a finished week shows its real result and what each player did
(`fantasy/past_week.py`).
Snapshot, number of simulations and the remaining-days switch are under "More settings".

## My players (`fantasy/players.py`)
A table (heatmap on the Pages report) of every rostered player's z-score per category from this season's actual
per-game averages only (no ESPN projection), against this season's top 200 scorers
(blue helps, red hurts; TO flipped; FG%/FT% weighted by attempts), per game or for the
week: games already played that week (from the game logs) + season averages × expected starts left. On both the dashboard and the Pages report.

## Player contributions (`pages/2_Player_contributions.py`)
The same scores as a photo table, sortable by any category, for any team's roster or the free-agent pool (with a
minimum-games filter), plus a teams-at-a-glance view of each roster's summed
z-scores per category.
- **Category weights** (at the top of the page, shared by both contribution views): my totals (my roster, free agents, fit)
  are the weighted sum; other teams' rosters and the teams overview stay standard 9-cat;
  TO starts at 0 (punted, `DEFAULT_CATEGORY_WEIGHTS` in `fantasy/config.py`). Trades, pickups and
  matchup projections are unaffected.
- **If they played for another team** (`fantasy/fit.py`): each player of any team or the free-agent list swapped in
  for one player of any team; cells are the change in that team's weekly win rate per category vs the
  rest of the league (rest of season, this season's stats), and the weighted sum is extra categories
  won per week. Gains shrink in categories the team already wins. On the site one player can come in for up to three, and the
  open places go to the best free players (`web/fit_model.js`).

## Player and team windows (Pages, `web/player_card.js`, `web/squad.js`)
A tap on a player or a fantasy team on any page opens a window over it. A player: every game this season, averages and fantasy weeks
(`data/player/<id>.json`). A team: its players by day, week, last 7/15/30 days, this season and last season (`data/squads.json`,
`data/squads/<week>.json`). Matchup shows both teams with the same code. Past lineups come from that day's snapshot, so a change made
after the daily collection is missing and starters' totals can differ from ESPN's score.

## Players (`pages/4_Players.py`, `fantasy/nba_players.py`)
Every NBA player who has played this season (about 500) in the nine categories: per game, one fantasy week's
totals, or season totals. Ranked over all categories, sortable, with a search that suggests names as you type and filters for NBA team and fantasy team / free agents. The daily
collection stores them in `nba_players.parquet` and their games in `nba_game_logs.parquet`; simulations still use the 450 most owned.
Health labels (probable, questionable, doubtful, out) are read live from ESPN's injury list (`fantasy/injuries.py`).

## Playoffs (`pages/6_Playoffs.py`, `fantasy/playoffs.py`)
How many NBA games each player has in every week of the fantasy playoffs, for any team, all players or the free agents. The rounds and
weeks are read from the league's ESPN settings, so another league shows its own playoffs.
Below it: the same for every NBA team, and who gains when one to three players of a team are hurt (`fantasy/absence.py`): the minutes go to
teammates by usual minutes and position, corrected by what happened in the games they missed. On this season's games, forecast only from
earlier ones, it is off by 4.2 minutes per teammate, against 5.1 for the season average.

## Betting (`pages/5_Betting.py`, `fantasy/forecast.py`)
A forecast of every NBA game of the season by fantasy week: winner, chance, score, fair odds, and for each game all
nine categories, every player's line and over/under chances. It works bottom up: who plays (injury status that
morning, recent use), minutes (form, back-to-backs, rest, layoffs, absent teammates), per-minute production, what the
opponent gives up, and team ratings from all scores so far. Effect sizes were measured on the 2025-26 season. Past
games are forecast only from what was known before them, and the page shows the resulting track record. Needs
`nba_games.parquet`, `nba_game_logs.parquet` and `nba_players.parquet` from the daily collection.

The Bets box of a game (Pages, `web/bets.js`) has total points, each team with its players, quarters, first half and winner.
Quarters come from `fantasy/periods.py`. Extra weight for earlier meetings, a team's own home edge and its habits by quarter were
tested on 2025-26 and 2026-27 and left out: none helped clearly in both seasons. The last meetings are shown instead.

## Trade lab (Pages `lab.html`, `fantasy/lab_page.py`)
Build a hypothetical version of my roster: type part of a name or team and pick from the suggestions (accents ignored), press Remove on my own
players (equal numbers in and out). The page shows expected categories per week (TO punted), each
category's weekly total, win % vs the league and league rank before → after, and the resulting roster's heatmap: each player's impact on this roster (win % with him minus without him, removed players shown with what they add now) or his team-independent per-game z-scores.
Same model as the fit view, generalised to n-for-n and computed in the browser from exported
per-player weekly moments; only my team changes. The scenario lives in the URL hash
(`lab.html#add=<ids>&drop=<ids>`), so it can be bookmarked.

## Title odds (`fantasy/title_odds.py`, on the Season page)
The season table ranks teams by their chance to become champion, not by their average place in the categories: winning five
categories wins a playoff round, however far the other four are lost. The remaining weeks, the seeding (all categories won, as ESPN
does it) and the bracket are played out 20,000 times with today's rosters; a tied round goes to the better seed (an assumption, the
league has no tie rule). Also shown: the chance to win a round, and each category, against every team.
- Replaying weeks 2-9 of 2026-27 gave the lasting drift of a team away from its forecast (`DRIFT`) and how categories move
  together (`TOGETHER`). Even so, favourites four or more weeks ahead won less often than forecast (57% against 68%, 90 matchups).
- Hurt players come back gradually, slower the longer they have been out (`OUT_RETURNS`). Only the title odds use this.
- Single weeks are ranked by how many of the other teams a team's numbers would have beaten.

## Season so far (`fantasy/season.py`, `pages/3_Season.py`, Pages `season.html`)
From ESPN's recorded weekly totals: every team's season totals ranked by category (FG%/FT% from total makes /
attempts; in Streamlit one scrollable league table, ranked by any category,
for the season or any single week; coming weeks show a forecast from `fantasy/outlook.py`), my matchup and category W-L-T over completed
weeks, each week's per-category result, and my rank per week (Streamlit also has weekly totals vs
the league median). The live week counts in totals and ranks but not in the record.

## Morning brief data (`fantasy/daily.py` → Pages `daily.json`)
A machine-readable summary for a scheduled Claude task: yesterday's box scores for my roster and my
opponent's day, the live matchup (score, projection, per-category status), today's lineup and
lineup problems, injury and roster changes since the previous snapshot, and the best free agents
for this week's matchup with their rest-of-season fit (TO punted on my side).

## How the projection works (`fantasy/projection.py`)
- Week = the league's matchup period (scoring period = one day). On Sunday the default is next week.
- Each day, players whose NBA team plays are ranked by a 9-cat z-score value
  and placed into active slots (`fantasy/lineup.py`); extras sit.
- OUT/suspended players are skipped until their expected return date; day-to-day players play with probability 0.7.
- Each start is sampled from the player's recent games (this season weighted 3× over last season's last 20).
  Those last-season games are the season's final stretch, so for players with 50+ games last season each
  stat is rescaled to their full-season per-game average (variation kept, level corrected).
  Players with fewer than 5 games get Poisson games around their projection.
- FG%/FT% are total makes / total attempts; TO is lower-is-better; ties count as half.

`python -m tests.smoke_test [data_root]` runs lineup unit checks and an end-to-end simulation.

## Trades (`pages/1_Trades.py`, `fantasy/outlook.py`, `fantasy/trade_board.py`, `fantasy/trades.py`)
Streamlit-only (not on the shared Pages site). Pick two teams and tap or drag players into the trade; the page shows my
chance to win each remaining week before and after it, and the change per category.
- Every week from the next one to the end of our playoffs is played out against the real opponent: games per day, daily
  lineup slots, injuries. Playoff opponents aren't known, so those weeks use the average opponent and count double.
- The roster forecast is pulled toward what each team really scored in the played weeks (`PAST_WEIGHT`, `SPREAD`, fitted
  on 48 past matchups).
- Uneven trades: the side with too many players drops its least useful one, the other adds the best free agent.
- Suggestions: every 1-for-1, 2-for-2 and 3-for-3 swap is searched, and the best per partner are scored with the same season
  forecast. Fairness (0-100) = ½ gain balance + ½ "looks even" by standard 9-cat player value.

