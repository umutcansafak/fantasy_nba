"""Matchup dashboard: `streamlit run app.py`."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fantasy import past_week, store, ui
from fantasy.config import CATEGORIES
from fantasy.app_data import DATA_ROOT, load, simulator, snapshot_version, team_faces
from fantasy.projection import (actual_totals, compare, next_matchup_period, opponent_of,
                                with_actuals)
from fantasy.league_page import week_data
from fantasy.home_view import STATUS_WORDS, advice, board_rows, headline, needed, plain, situation, tidy
from fantasy.nba_players import stats_table
from fantasy.live import STATUS_BINS, STATUS_LABELS, live_matchup
from fantasy.contrib_view import show_contributions
from fantasy.players import roster_contributions
from fantasy.recommend import recommend, weakest_player
from fantasy.season import week_results
from fantasy.week_strip import week_strip

# Categorical slots 1-2 of the validated reference palette (me = blue, opponent = orange).
ME, OPP, OTHER = "#3b82f6", "#f97316", "#8a8984"
ui.page("Fantasy NBA matchup", "Matchup")


def fmt(cat_name, v):
    return f"{v:.1%}" if cat_name.endswith("%") else f"{v:,.0f}"


def category_chart(row, me_name, opp_name):
    """10th-90th percentile band + mean marker for each side, on one shared axis."""
    name = row["category"]
    fig = go.Figure()
    for label, color, prefix in ((opp_name, OPP, "opp"), (me_name, ME, "me")):
        lo, hi, mean = row[f"{prefix}_lo"], row[f"{prefix}_hi"], row[f"{prefix}_mean"]
        hover = f"<b>{label}</b><br>expected {fmt(name, mean)}<br>80% range {fmt(name, lo)}–{fmt(name, hi)}<extra></extra>"
        fig.add_trace(go.Scatter(x=[lo, hi], y=[label, label], mode="lines", line=dict(color=color, width=8),
                                 opacity=0.35, hovertemplate=hover, showlegend=False))
        fig.add_trace(go.Scatter(x=[mean], y=[label], mode="markers+text", text=[fmt(name, mean)],
                                 textposition="top center", marker=dict(color=color, size=12),
                                 hovertemplate=hover, showlegend=False))
    span = max(row["me_hi"], row["opp_hi"]) - min(row["me_lo"], row["opp_lo"])
    pad = span * 0.15 or 1
    fig.update_xaxes(range=[min(row["me_lo"], row["opp_lo"]) - pad, max(row["me_hi"], row["opp_hi"]) + pad],
                     tickformat=".1%" if name.endswith("%") else ",.0f", showgrid=True, nticks=5)
    fig.update_yaxes(showgrid=False, range=[-0.5, 1.8])  # headroom for the value labels
    better = "fewer is better" if row["lower_is_better"] else ""
    fig.update_layout(
        title=dict(text=f"<b>{plain(name)}</b>: {row['p_win']:.0%} chance"
                        + (f"  <span style='font-size:11px'>({better})</span>" if better else ""), font=dict(size=14)),
        height=190, margin=dict(l=10, r=10, t=40, b=20), hovermode="closest",
    )
    return fig


@st.cache_data(show_spinner="Simulating every team…", max_entries=6)
def league_week(day, version, demo, n_sims, mp):
    sim = simulator(day, version, demo, n_sims)
    return week_data(sim, sim.snap, mp, f"Week {mp}")


def league_chart(cat, team_names, visible, me_id, opp_id):
    """All teams ranked by expected total; hidden teams keep their true rank."""
    ranked = sorted(cat["rows"], key=lambda r: r["mean"], reverse=not cat["lower"])
    rank = {r["id"]: i + 1 for i, r in enumerate(ranked)}
    rows = [r for r in ranked if r["id"] in visible]
    fmt_v = (lambda v: f"{v:.1%}") if cat["pct"] else (lambda v: f"{v:,.0f}")
    fig = go.Figure()
    labels = []
    for r in rows:
        color = ME if r["id"] == me_id else OPP if r["id"] == opp_id else OTHER
        label = f"#{rank[r['id']]}  {team_names[r['id']]}"
        labels.append(label)
        hover = (f"<b>{label}</b><br>expected {fmt_v(r['mean'])}<br>"
                 f"80% range {fmt_v(r['lo'])}–{fmt_v(r['hi'])}<extra></extra>")
        fig.add_trace(go.Scatter(x=[r["lo"], r["hi"]], y=[label, label], mode="lines", opacity=0.35,
                                 line=dict(color=color, width=9), hovertemplate=hover, showlegend=False))
        fig.add_trace(go.Scatter(x=[r["mean"]], y=[label], mode="markers+text", text=[fmt_v(r["mean"])],
                                 textposition="middle right", marker=dict(color=color, size=11),
                                 hovertemplate=hover, showlegend=False,
                                 textfont=dict(size=12, weight=700 if r["id"] == me_id else 400)))
    fig.update_yaxes(categoryorder="array", categoryarray=labels[::-1], showgrid=False)
    fig.update_xaxes(tickformat=".1%" if cat["pct"] else ",.0f", showgrid=True, nticks=6)
    fig.update_layout(height=70 + 34 * max(len(rows), 1), margin=dict(l=10, r=40, t=10, b=30), hovermode="closest")
    return fig


@st.cache_data(show_spinner="Simulating the rest of this week…", max_entries=6)
def live_week(day, version, demo, n_sims, me_id):
    sim = simulator(day, version, demo, n_sims)
    return live_matchup(sim, sim.snap, me_id)


def games_chart(me_daily, opp_daily, dates, me_name, opp_name):
    fig = go.Figure()
    for label, color, daily in ((me_name, ME, me_daily), (opp_name, OPP, opp_daily)):
        y = [int(daily.get(p, 0)) for p in dates]
        fig.add_trace(go.Bar(x=[dates[p].strftime("%a %b %d") for p in dates], y=y, name=label,
                             marker=dict(color=color, line=dict(width=0)), text=y, textposition="outside",
                             hovertemplate=f"<b>{label}</b><br>%{{x}}: %{{y}} starters<extra></extra>"))
    fig.update_layout(barmode="group", bargap=0.35, bargroupgap=0.08, height=300,
                      margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h", y=1.12),
                      yaxis=dict(title="players starting", rangemode="tozero"))
    return fig


# ------------------------------------------------------------ team, week, settings

days = store.list_snapshots(DATA_ROOT)
if not days:
    st.error("No data yet. Run `python -m fantasy.collect` (or `--public` to try it without a league).")
    st.stop()

# picking a team, week or opponent is one tap away; everything technical sits below it
with st.popover("Change team or week", icon=":material/tune:"):
    pick = st.container()
    with st.expander("More settings"):
        day = st.selectbox("Data from", days[::-1], help="The day the numbers were collected (US Eastern time)")
        n_sims = st.select_slider("Times to play out the week", [1000, 2000, 5000, 10000], value=5000,
                                  help="More runs give steadier chances but take longer.")
        remaining = st.toggle("Only days not yet played", value=True,
                              help="For the current week: totals ESPN already recorded + simulated games from today on.")
    version = snapshot_version(day)
    snap = load(day, version)
    demo = snap["rosters"].empty
    sim = simulator(day, version, demo, n_sims)
    s = sim.snap
    teams = s["teams"].set_index("team_id")["name"].to_dict()
    my_default = s["meta"].get("team_id") or next(iter(teams))

with pick:
    if demo:
        st.info("No league in this snapshot (public pool). Showing a demo league of two drafted teams.")
    me_id = st.selectbox("My team", list(teams), index=list(teams).index(my_default), format_func=teams.get)
    periods_map = s["meta"]["matchup_periods"]
    current = s["meta"].get("current_matchup_period")
    # stay on the live week until its last day is played, then move to the next one
    start = current if current in periods_map and sim.periods_for(current, remaining_only=True) else next_matchup_period(s["meta"])
    mps = sorted(periods_map)
    if st.session_state.get("week") not in mps:
        st.session_state["week"] = start
    mp = st.selectbox("Week", mps, key="week",
                      format_func=lambda m: f"Week {m}: {sim.dates[min(periods_map[m])]:%b %d} – {sim.dates[max(periods_map[m])]:%b %d}")
    others = [t for t in teams if t != me_id]
    scheduled = opponent_of(s, me_id, mp)
    opp_id = st.selectbox("Opponent", others, index=others.index(scheduled) if scheduled in others else 0, key=f"opponent-{me_id}-{mp}",
                          format_func=lambda t: teams[t] + ("  (scheduled)" if t == scheduled else ""))



def week_tiles():
    """Every week of the season for my team: the result, the live score, or who comes next."""
    played = week_results(s, me_id)
    played = played.set_index("matchup_period") if not played.empty else played
    faces = team_faces(day, version)
    tiles = []
    for w in mps:
        rival = opponent_of(s, me_id, w)
        player, nba = faces.get(rival, (None, "FA"))
        state, text = "next", "Next" if w == start + 1 else f"{sim.dates[min(periods_map[w])]:%b %d}"
        if w in played.index:
            x = played.loc[w]
            text = f"{x['W']}–{x['L']}" + (f"–{x['T']}" if x["T"] else "")
            if not sim.periods_for(w, remaining_only=True):
                state = "won" if x["W"] > x["L"] else "lost" if x["W"] < x["L"] else "tied"
                text = f"{state[0].upper()} {text}"
        if w == start:
            state = "now"
        tiles.append({"week": int(w), "state": state, "result": text, "opponent": teams.get(rival, "Playoffs"),
                      "photo": ui.photo(player, 130) if player is not None else None, "color": ui.team_color(nba)})
    return tiles


if not demo:
    week_strip(week_tiles(), int(mp), "week")

ranking = stats_table(s["players"], ["PTS", "REB", "AST", "STL", "BLK", "3PM", "FG%", "FT%", "TO"]).set_index("player_id")
health = sim.players["injury_status"]


def star(team_id):
    """Photo of the team's best player who isn't out."""
    ids = [p for p in sim.roster_of(team_id)["player_id"] if p in ranking.index]
    fit = [p for p in ids if health.get(p) != "OUT"] or ids
    return ui.photo(ranking.loc[fit, "rank"].idxmin(), 500) if fit else None


# a finished week has a real result, so there is nothing to simulate
if not demo and not sim.periods_for(mp, remaining_only=True) and past_week.show(
        sim, s, me_id, opp_id, mp, sorted(periods_map[mp]), opp_id == scheduled, {t: star(t) for t in (me_id, opp_id)}):
    st.stop()

periods = sim.periods_for(mp, remaining_only=remaining)
if not periods:
    st.warning("There's no result stored for this week. Pick another one.")
    st.stop()

me = sim.project_team(me_id, sim.roster_of(me_id), periods, 0)
opp = sim.project_team(opp_id, sim.roster_of(opp_id), periods, 1)
live = remaining and mp == current
if live:
    me = with_actuals(me, actual_totals(s, me_id, mp), sim.cat_ids)
    opp = with_actuals(opp, actual_totals(s, opp_id, mp), sim.cat_ids)
table, overall = compare(me, opp, sim.cat_ids)
me_name, opp_name = teams[me_id], teams[opp_id]

# ------------------------------------------------------------ the week in short

lv = live_week(day, version, demo, n_sims, me_id) if live and opp_id == scheduled else None
if lv is not None:
    board, p_win = lv["cats"], lv["p_win"]
    score, days_left = (lv["score_now"] if lv["started"] else None), lv["days_left"]
    my_games, opp_games = lv["starts_left"]
else:  # a future week, or a what-if opponent: projection only
    board = table.rename(columns={"me_mean": "me_final", "opp_mean": "opp_final"}).assign(
        pct=table["category"].str.endswith("%"),
        status=pd.cut(table["p_win"], STATUS_BINS, labels=STATUS_LABELS).astype(str))
    p_win, score, days_left = overall["p_win_matchup"], None, 0
    my_games, opp_games = overall["me_starts"], overall["opp_starts"]

ahead = f"{days_left} day{'s' * (days_left != 1)} left" if score else "not started"
st.html(ui.scoreboard_html(
    {"name": me_name, "sub": f"{my_games} games left", "img": star(me_id)},
    {"name": opp_name, "sub": f"{opp_games} games left", "img": star(opp_id)},
    f"{score[0]} – {score[1]}" if score else "vs", f"Week {mp}, {ahead}" + (f", {score[2]} tied" if score and score[2] else ""),
    p_win, now=score))
st.title(headline(p_win, started=score is not None))
st.markdown(situation(opp_name, p_win, score, days_left))

c_board, c_todo = st.columns([5, 2], gap="large")
with c_board:
    st.html(ui.versus_html(board_rows(board, show_now=score is not None), cut_after=needed(board),
                           cut_text=f"Win {needed(board)} to take the week"))
with c_todo:
    for title, text in advice(board):
        st.markdown(f"**{title}**  \n{text}")
    today = (f" Today: {lv['starts_today'][0]} for you, {lv['starts_today'][1]} for them." if lv is not None else "")
    st.markdown(f"**Games left to play**  \n{my_games} for you, {opp_games} for them.{today}")
with st.expander("How to read this"):
    st.markdown(
        f"- **Your chance**: we play out the rest of the week {n_sims:,} times using each player's real games. "
        "60% means you won that category in 60 of every 100 tries.\n"
        "- **Likely**: where that category should end up, the average of those tries.\n"
        "- **The ball**: it moves toward the right basket as you get closer to winning the week.\n"
        "- **The line**: categories are sorted from your best chance to your worst. You need the ones above the line "
        "to win the week.\n"
        "- **Games left to play**: how many player games each side can still use, after daily lineup limits.\n"
        f"- Numbers were collected on {day} and update once a day, so games in progress are not counted yet.")

tab_games, tab_cats, tab_fa, tab_players, tab_league = st.tabs(
    ["Rosters", "Category details", "Find a pickup", "My players", "Whole league"])

# --------------------------------------------------------------- categories

with tab_cats:
    st.caption("The dot is the most likely total and the bar shows the usual range (80% of the tries). "
               "The closest categories come first.")
    ordered = table.assign(closeness=(table["p_win"] - 0.5).abs()).sort_values("closeness")
    cols = st.columns(3)
    for i, (_, row) in enumerate(ordered.iterrows()):
        cols[i % 3].plotly_chart(category_chart(row, me_name, opp_name), width="stretch",
                                 config={"displayModeBar": False}, key=f"cat-{row['category']}")

    with st.expander("Show as a table"):
        view = table[["category", "me_lo", "me_mean", "me_hi", "opp_lo", "opp_mean", "opp_hi", "p_win", "verdict"]].copy()
        for c in ["me_lo", "me_mean", "me_hi", "opp_lo", "opp_mean", "opp_hi"]:
            view[c] = [fmt(n, v) for n, v in zip(view["category"], view[c])]
        view["p_win"] = view["p_win"].map("{:.0%}".format)
        view["category"] = view["category"].map(plain)
        view["verdict"] = board.set_index("category")["status"].reindex(table["category"]).map(STATUS_WORDS).to_numpy()
        st.dataframe(view.rename(columns={"category": "Category", "me_lo": "You, low", "me_mean": "You, likely",
                                          "me_hi": "You, high", "opp_lo": "Them, low", "opp_mean": "Them, likely",
                                          "opp_hi": "Them, high", "p_win": "Your chance", "verdict": "Status"}),
                     hide_index=True, width="stretch")

# -------------------------------------------------------------- my players

with tab_players:
    show_contributions(sim, roster_contributions(sim, me_id, mp), weekly_note="your roster", key="contrib")

# ------------------------------------------------------------------ league

with tab_league:
    lw = league_week(day, version, demo, n_sims, mp)
    if lw is None:
        st.info("No days left to simulate in this week.")
    else:
        st.caption(f"Every team's projected totals for week {mp} ({lw['note']}), independent of opponent. "
                   "Bands are the middle 80% of simulated weeks; ranks compare expected totals.")
        ids = list(teams)
        visible = st.pills("Teams shown (click to toggle)", ids, selection_mode="multi", default=ids,
                           format_func=lambda t: teams[t] + (" (you)" if t == me_id else " (opponent)" if t == opp_id else ""),
                           key="league_teams")
        visible = set(visible or [])
        cats = lw["cats"]
        def my_rank(c):
            ranked = sorted(c["rows"], key=lambda r: r["mean"], reverse=not c["lower"])
            return next(i + 1 for i, r in enumerate(ranked) if r["id"] == me_id)
        sub = st.tabs([f"{c['name']} · #{my_rank(c)}" for c in cats])
        for t, c in zip(sub, cats):
            with t:
                st.markdown(f"**{c['name']}**: you rank **#{my_rank(c)} of {len(c['rows'])}**"
                            + (" · lower is better" if c["lower"] else ""))
                if not visible:
                    st.info("All teams are hidden.")
                else:
                    st.plotly_chart(league_chart(c, teams, visible, me_id, opp_id), width="stretch",
                                    config={"displayModeBar": False}, key=f"league-{c['name']}")

# ------------------------------------------------------------ games/lineups

with tab_games:
    dates = {p: sim.dates[p] for p in periods}
    st.plotly_chart(games_chart(me.daily, opp.daily, dates, me_name, opp_name), width="stretch",
                    config={"displayModeBar": False})
    st.caption("Players each side can start per day. Below: how many of the remaining days each player can start, after daily lineup limits.")
    c1, c2 = st.columns(2, gap="large")
    for col, proj, label in ((c1, me, me_name), (c2, opp, opp_name)):
        roster = sim.roster_of(proj.team_id).merge(proj.starts[["player_id", "nba_games", "starts"]],
                                                   on="player_id", how="left").fillna({"nba_games": 0, "starts": 0})
        roster = roster[roster["player_id"].isin(sim.players.index)].sort_values(["starts", "nba_games"], ascending=False)
        rows = []
        for r in roster.itertuples():
            pl = sim.players.loc[r.player_id]
            line = ""
            if r.player_id in ranking.index:
                x = ranking.loc[r.player_id]
                line = f"{x['PTS']:.1f} pts, {x['REB']:.1f} reb, {x['AST']:.1f} ast"
            rows.append({"id": r.player_id, "name": pl["name"], "team": pl["pro_team"], "sub": line,
                         "health": "" if pl["injury_status"] == "ACTIVE" else tidy(pl["injury_status"]),
                         "value": f"{r.starts:.0f}", "unit": "start" if round(r.starts) == 1 else "starts"})
        col.subheader(label)
        col.html(ui.player_rows_html(rows))

# ------------------------------------------------------------- free agents

with tab_fa:
    roster = sim.roster_of(me_id)
    names = sim.players["name"].to_dict()
    default_drop = weakest_player(sim, roster)
    choices = roster["player_id"].tolist()
    drop = st.selectbox("Player you would drop", choices, index=choices.index(default_drop),
                        format_func=lambda p: names.get(p, str(p)) + ("  (lowest value)" if p == default_drop else ""))
    n_fa = st.slider("How many free players to try", 10, 50, 25, step=5)
    if st.button("Find pickups", type="primary"):
        with st.spinner("Trying each player on your team…"):
            recs, _ = recommend(sim, me_id, opp_id, periods, drop_id=drop, n=n_fa)
        if recs.empty:
            st.info("No free players have games left in this week.")
        else:
            cat_cols = [f"d_{CATEGORIES[c]['name']}" for c in sim.cat_ids]
            shown = recs[["name", "team", "status", "games", "pct_owned", "d_p_win_matchup", "d_expected_cats", *cat_cols]].copy()
            shown[["d_p_win_matchup", *cat_cols]] *= 100  # percentage points
            shown["status"] = shown["status"].map(tidy)
            st.dataframe(
                shown, hide_index=True, width="stretch",
                column_config={
                    "name": "Player", "team": "NBA team", "status": "Availability", "games": "Games left",
                    "pct_owned": st.column_config.NumberColumn("Owned in ESPN leagues", format="%.0f%%"),
                    "d_p_win_matchup": st.column_config.NumberColumn("Chance to win the week", format="%+.1f"),
                    "d_expected_cats": st.column_config.NumberColumn("Categories won", format="%+.2f"),
                    **{c: st.column_config.NumberColumn(plain(c[2:]), format="%+.0f") for c in cat_cols},
                })
            st.caption(f"What changes this week if you drop {names.get(drop, 'that player')} for each player, best first. "
                       "Chances are in percentage points: +5 takes you from 40% to 45%. Turnovers go up when "
                       "your chance of having fewer goes up.")
