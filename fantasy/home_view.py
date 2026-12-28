"""Plain-language top of the dashboard: one sentence on the week, and the nine categories around the win line.

Pure functions returning text and rows (no Streamlit), so they can be tested without running the app.
"""
import pandas as pd

CATEGORY_NAMES = {"PTS": "Points", "REB": "Rebounds", "AST": "Assists", "STL": "Steals", "BLK": "Blocks",
                  "3PM": "Threes made", "FG%": "Field goal %", "FT%": "Free throw %", "TO": "Turnovers"}
# live.STATUS_LABELS in everyday words
STATUS_WORDS = {"Locked": "Safe", "Leaning win": "Ahead", "Swing": "Close", "Leaning loss": "Behind",
                "Lost": "Almost lost"}


def plain(cat: str) -> str:
    return CATEGORY_NAMES.get(cat, cat)


def matchup_name(cat: str) -> str:
    """Names in the matchup: ESPN's short ones, with rebounds written out."""
    return "Rebounds" if cat == "REB" else cat


def join(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}" if words else ""


def headline(p_win: float, started: bool = True) -> str:
    if not started:  # nothing played yet, so nobody is ahead or behind
        return ("You're favored to win this matchup" if p_win >= 0.65
                else "This matchup could go either way" if p_win > 0.35 else "They're favored to win this matchup")
    if p_win >= 0.90:
        return "You're very close to winning this week"
    if p_win >= 0.65:
        return "You're on course to win this week"
    if p_win > 0.35:
        return "This week could go either way"
    if p_win > 0.10:
        return "The odds are against you, but it's not over"
    return "This week is very hard to win from here"


def times(p: float) -> str:
    n = round(p * 100)
    return "fewer than 1 time" if n < 1 else "more than 99 times" if n > 99 else f"about {n} time{'s' if n != 1 else ''}"


def situation(opponent: str, p_win: float, score: tuple[int, int, int] | None = None, days_left: int = 0) -> str:
    """The score and the odds, as sentences. Without a score: an upcoming week or a what-if opponent."""
    if score is None:
        return f"Playing {opponent}, you would win {times(p_win)} out of 100."
    w, l, t = score
    tied = f", with {t} tied" if t else ""
    lead = (f"You lead {opponent} {w}–{l} in categories{tied}." if w > l
            else f"{opponent} leads you {l}–{w} in categories{tied}." if l > w
            else f"You and {opponent} are level at {w}–{l}{tied}.")
    left = "Today is the last day." if days_left == 1 else f"{days_left} days are left, counting today."
    return f"{lead} {left} From here you would win {times(p_win)} out of 100."


def advice(cats: pd.DataFrame) -> list[tuple[str, str]]:
    """(heading, sentence) per group that has any: what to work on, what is going well, what to leave.

    Work on = the undecided categories among the ones needed to win the week, plus any other close one.
    """
    d = cats.sort_values("p_win", ascending=False, kind="stable").reset_index(drop=True)
    good = d["status"].isin(["Locked", "Leaning win"])
    work = ~good & ((d.index < needed(d)) | (d["status"] == "Swing"))
    out = []
    for mask, title, text in (
            (work, "Work on these", "{}. Your best route to {} categories. Look for pickups and lineup changes that help here."),
            (good, "Going your way", "{}."),
            (~good & ~work, "Leave these", "{}. Winning them is less likely, so don't use a pickup on them alone.")):
        if mask.any():
            out.append((title, text.format(join([matchup_name(c) for c in d[mask]["category"]]), needed(d))))
    return out


def needed(cats: pd.DataFrame) -> int:
    """Categories that win the week outright (5 of 9)."""
    return len(cats) // 2 + 1


def chance(p: float) -> str:
    """A simulated 0 or 1 is not a certainty, so never show 0% or 100%."""
    return "<1%" if p < 0.01 else ">99%" if p > 0.99 else f"{p:.0%}"


def tidy(code: str) -> str:
    """ESPN codes as words: DAY_TO_DAY -> Day to day."""
    return "Free agent" if code == "FREEAGENT" else str(code).replace("_", " ").capitalize()


def value(v, pct: bool) -> str:
    return "–" if v is None or pd.isna(v) else f"{v:.1%}" if pct else f"{v:,.0f}"


def board_rows(cats: pd.DataFrame, show_now: bool) -> list[dict]:
    """Categories from most to least likely to be won, as rows for `ui.versus_html`.

    `cats` has category, pct, lower_is_better, me_final, opp_final, p_win, status, plus me_now, opp_now and
    leader when `show_now`.
    """
    rows = []
    for _, r in cats.sort_values("p_win", ascending=False, kind="stable").iterrows():
        final = [value(r[f"{side}_final"], r["pct"]) for side in ("me", "opp")]
        row = {"label": matchup_name(r["category"]) + (" (fewer wins)" if r["lower_is_better"] else ""), "share": r["p_win"],
               "note": f"{chance(r['p_win'])} chance, {STATUS_WORDS[r['status']].lower()}", "left": final[0],
               "right": final[1], "lead": "left" if r["p_win"] >= 0.5 else "right"}
        if show_now:
            row |= {"left": value(r["me_now"], r["pct"]), "right": value(r["opp_now"], r["pct"]),
                    "left_note": f"likely {final[0]}", "right_note": f"likely {final[1]}",
                    "lead": {"me": "left", "opp": "right"}.get(r["leader"])}
        rows.append(row)
    return rows
