"""Analyst rating and price-target changes: one classification for the daily engine and the backtest.

Observed only: the card shows them and the metrics table records them every day, but they do not change
the score. The backtest (`python -m scout backtest --analysts`) and the journal decide if they earn a weight.

An action is {"date": "YYYY-MM-DD" (New York), "firm", "action" (up/down/main/init/reit),
"from", "to", "pt" (new target or None), "pt_prior" (previous target or None)}.
"""
from __future__ import annotations

import datetime as dt

D = dt.date
PT_EPS = 0.005      # a target moved less than 0.5% is a rounding, not a change


def classify(a: dict) -> tuple[int, int]:
    """(rating, target): +1 up, -1 down, 0 no change. A new coverage (init) is not a change."""
    act = (a.get("action") or "").lower()
    rating = 1 if act == "up" else -1 if act == "down" else 0
    pt, prior = a.get("pt"), a.get("pt_prior")
    target = 0
    if pt and prior and pt > 0 and prior > 0:
        ch = pt / prior - 1
        target = 1 if ch > PT_EPS else -1 if ch < -PT_EPS else 0
    return rating, target


def summary(actions: list[dict], as_of: D, days: int = 7, long_days: int = 30) -> dict:
    """Counts over the last `days` calendar days (today included), the net over `long_days`."""
    out = {"an_up": 0, "an_down": 0, "an_pt_up": 0, "an_pt_down": 0, "an_net": 0, "an_net30": 0,
           "an_pt_chg": None, "an_last": None}
    lo, lo30 = (as_of - dt.timedelta(days=days)).isoformat(), (as_of - dt.timedelta(days=long_days)).isoformat()
    top = as_of.isoformat()
    chg = []
    for a in sorted(actions, key=lambda x: x["date"]):
        if not (lo30 < a["date"] <= top):
            continue
        r, p = classify(a)
        out["an_net30"] += r + p
        if a["date"] <= lo:
            continue
        out["an_up"] += r > 0
        out["an_down"] += r < 0
        out["an_pt_up"] += p > 0
        out["an_pt_down"] += p < 0
        if p:
            chg.append(a["pt"] / a["pt_prior"] - 1)
        if r or p:
            out["an_last"] = {k: a.get(k) for k in ("date", "firm", "action", "to", "pt", "pt_prior")}
    out["an_net"] = out["an_up"] + out["an_pt_up"] - out["an_down"] - out["an_pt_down"]
    out["an_pt_chg"] = sum(chg) / len(chg) if chg else None
    return out


def daily_net(actions: list[dict]) -> dict[str, int]:
    """date -> net count of that day's changes (ratings + targets), for the backtest."""
    out: dict[str, int] = {}
    for a in actions:
        r, p = classify(a)
        if r or p:
            out[a["date"]] = out.get(a["date"], 0) + r + p
    return out
