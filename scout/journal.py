"""Automatic tracking of every recommendation and its outcome.

result_r is stored as a fractional return (0.25 = +25%), not in R units."""
from __future__ import annotations

import datetime as dt
from collections import defaultdict

from .mathx import mid

D = dt.date


KIND_LABEL = {"stock": "акции", "option": "опционы · до 2 нед.", "option_long": "опционы · 2–5 нед.",
              "rebound": "отскок · до 2 нед.", "rebound_long": "отскок · 2–5 нед."}

def _intrinsic(right, k, s):
    return max(0.0, s - k) if right == "call" else max(0.0, k - s)


def _mark(chain: dict, symbol: str):
    r = chain.get(symbol)
    return mid(r["bid"], r["ask"], r.get("last")) if r else None


def evaluate(store, as_of: D, bars: dict[str, dict], chains: dict[str, dict]) -> list[dict]:
    """Close open recs that hit target/stop/expiry. Returns the list of closed today."""
    closed = []
    iso = as_of.isoformat()
    for rec in store.open_recs():
        if rec["as_of"] >= iso:
            continue
        t, p = rec["ticker"], rec["plan"]
        bar = bars.get(t)
        if not bar:
            continue
        s = bar["close"]
        exit_px = reason = None
        if p["type"] in ("option", "spread"):
            ch = chains.get(t, {})
            dte = (D.fromisoformat(p["exp"]) - as_of).days
            if dte <= 0:
                val = _intrinsic(p["right"], p["strike"], s)
                if p["type"] == "spread":
                    val -= _intrinsic(p["right"], p["short_strike"], s)
                exit_px, reason = val, "экспирация"
            else:
                mk = _mark(ch, p["symbol"])
                if mk is not None and p["type"] == "spread":
                    sm = _mark(ch, p["short_symbol"])
                    mk = None if sm is None else mk - sm
                if mk is not None:
                    if mk >= p["target"]:
                        exit_px, reason = mk, "тейк"
                    elif p.get("stop") is not None and mk <= p["stop"]:
                        exit_px, reason = mk, "стоп"
                    elif dte <= 1 or (p.get("time_exit") and iso >= p["time_exit"]):
                        exit_px, reason = mk, "выход по времени"
            if exit_px is not None:
                r = (exit_px - p["entry"]) / p["entry"]
        else:
            bull = p["side"] == "bull"
            if p.get("exit_by"):
                due = as_of.isoformat() >= p["exit_by"]
            else:
                due = (as_of - D.fromisoformat(rec["as_of"])).days * 5 // 7 >= p["max_hold_days"]
            hit_stop = bar["low"] <= p["stop"] if bull else bar["high"] >= p["stop"]
            hit_tgt = bar["high"] >= p["target"] if bull else bar["low"] <= p["target"]
            if hit_stop:
                exit_px, reason = p["stop"], "стоп"
            elif hit_tgt:
                exit_px, reason = p["target"], "тейк"
            elif due:
                exit_px, reason = s, "выход по времени"
            if exit_px is not None:
                r = (exit_px - p["entry"]) / p["entry"] * (1 if bull else -1)
        if exit_px is not None:
            store.close_rec(rec["id"], iso, exit_px, r, reason)
            closed.append({**rec, "exit_price": exit_px, "result_r": r, "exit_reason": reason})
    return closed


def pnl(rec: dict, cur: float | None) -> float | None:
    """Return as a fraction: premium for options, price move in the idea's direction for stocks."""
    p = rec["plan"]
    if cur is None:
        return None
    if p["type"] == "stock":
        return (cur - p["entry"]) / p["entry"] * (1 if p["side"] == "bull" else -1)
    return (cur - p["entry"]) / p["entry"]


def breakdown(recs: list[dict]) -> dict:
    """All closed ideas by kind and, for options, by the market regime when they were opened.
    Option results are the premium's change, stock results the price move in the idea's direction."""
    def agg(xs):
        rs = [x["result_r"] for x in xs]
        return {"n": len(rs), "win": sum(1 for r in rs if r > 0), "avg": sum(rs) / len(rs) if rs else None,
                "usd": sum(x.get("usd") or 0 for x in xs)}

    kinds = {}
    for k in KIND_LABEL:
        xs = [x for x in recs if x["kind"] == k]
        if xs:
            kinds[k] = agg(xs)
    opts = [x for x in recs if x["kind"] != "stock"]
    regime = {}
    for g in ("panic", "calm"):
        xs = [x for x in opts if (x["plan"].get("regime") or "") == g]
        if xs:
            regime[g] = agg(xs)
    return {"kind": kinds, "regime": regime}


def stats(recs: list[dict], since: str | None = None) -> dict:
    rs = [x for x in recs if since is None or x["exit_date"] >= since]

    def agg(xs):
        n = len(xs)
        if not n:
            return {"n": 0, "win": None, "avg_r": None, "sum_r": 0.0}
        wins = sum(1 for x in xs if x["result_r"] > 0)
        tot = sum(x["result_r"] for x in xs)
        return {"n": n, "win": wins / n, "avg_r": tot / n, "sum_r": tot, "usd": sum(x.get("usd") or 0 for x in xs)}

    by_kind, by_driver = defaultdict(list), defaultdict(list)
    for x in rs:
        by_kind[KIND_LABEL.get(x["kind"], x["kind"])].append(x)
        by_driver[x["driver"]].append(x)
    return {"all": agg(rs), "kind": {k: agg(v) for k, v in by_kind.items()},
            "driver": {k: agg(v) for k, v in by_driver.items()}}


# ---------------------------------------------------------------- money: what the ideas did in dollars

def portfolio(cfg: dict) -> float:
    return float(cfg.get("journal", {}).get("portfolio_usd", 10000))


def stock_usd(cfg: dict) -> float:
    jc = cfg.get("journal", {})
    return portfolio(cfg) * jc.get("stock_pct", 10) / 100


def invested(rec: dict, cfg: dict) -> float:
    """One model account for all ideas: a fixed share of it per stock idea, the real price of the contracts per option idea."""
    jc = cfg.get("journal", {})
    p = rec["plan"]
    if p["type"] == "stock":
        return stock_usd(cfg)
    return p["entry"] * 100 * jc.get("option_contracts", 1)


def usd(rec: dict, ret: float | None, cfg: dict) -> float | None:
    return None if ret is None else invested(rec, cfg) * ret


def _close_on(closes: dict[str, float], day: str) -> float | None:
    """SPY close on the day, or the last one before it."""
    ds = [d for d in closes if d <= day]
    return closes[max(ds)] if ds else None


def money(closed: list[dict], open_view: list[dict], spy: dict[str, float], cfg: dict, today: str) -> dict:
    """Dollars made or lost: closed ideas by group and exit reason, open ideas marked to market,
    and what the same money would have made in SPY over the same days."""
    def group(xs):
        pn = [usd(x, x["result_r"], cfg) for x in xs]
        return {"n": len(xs), "win": sum(1 for v in pn if v > 0), "pnl": sum(pn), "invested": sum(invested(x, cfg) for x in xs)}

    def spy_pnl(xs, end_key):
        tot, ok = 0.0, False
        for x in xs:
            a, b = _close_on(spy, x["as_of"]), _close_on(spy, x.get(end_key) or today)
            if a and b:
                tot += invested(x, cfg) * (b / a - 1)
                ok = True
        return tot if ok else None

    opts = [x for x in closed if x["plan"]["type"] != "stock"]
    stks = [x for x in closed if x["plan"]["type"] == "stock"]
    reasons = defaultdict(int)
    for x in closed:
        reasons[x.get("exit_reason") or ""] += 1
    op = [o for o in open_view if o.get("pnl") is not None]
    # the account curve from closed trades, in exit order: the deepest fall from a peak
    eq = peak = dd = 0.0
    for x in sorted(closed, key=lambda x: (x["exit_date"], x.get("id") or 0)):
        eq += usd(x, x["result_r"], cfg)
        peak = max(peak, eq)
        dd = min(dd, eq - peak)
    days = [(dt.date.fromisoformat(x["exit_date"]) - dt.date.fromisoformat(x["as_of"])).days for x in closed]
    start = min((x["as_of"] for x in list(closed) + list(open_view)), default=None)
    a, b = (_close_on(spy, start), _close_on(spy, today)) if start else (None, None)
    return {
        "portfolio": portfolio(cfg), "start": start,
        "spy_account": portfolio(cfg) * (b / a - 1) if a and b else None,
        "closed": group(closed) | {"options": group(opts), "stocks": group(stks), "reasons": dict(reasons),
                                   "spy": spy_pnl(closed, "exit_date"), "max_dd": dd,
                                   "avg_days": sum(days) / len(days) if days else None},
        "open": {"n": len(open_view), "pnl": sum(usd(o, o["pnl"], cfg) for o in op), "in_profit": sum(1 for o in op if o["pnl"] > 0),
                 "priced": len(op), "spy": spy_pnl(open_view, "")},
    }



def postmortem(rec: dict, closes: dict[str, float], spy: dict[str, float]) -> dict | None:
    """What the stock and the market did from the idea's day to its exit (closes), and the plain-words reason."""
    def ret(series, a, b):
        ks = sorted(series)
        a_ = [k for k in ks if k <= a]
        b_ = [k for k in ks if k <= b]
        if not a_ or not b_ or a_[-1] == b_[-1]:
            return None
        return series[b_[-1]] / series[a_[-1]] - 1
    st, mk = ret(closes, rec["as_of"], rec["exit_date"]), ret(spy, rec["as_of"], rec["exit_date"])
    if st is None or mk is None:
        return None
    p = rec["plan"]
    up = p.get("right") == "call" if p["type"] in ("option", "spread") else rec["side"] == "bull"
    d = 1 if up else -1
    s_dir, m_dir = d * st, d * mk
    win = (rec.get("result_r") or 0) > 0
    if win:
        why = "market" if m_dir > 0 and m_dir >= 0.6 * s_dir else "own"
    elif abs(st) < 0.01:
        why = "flat"
    elif m_dir < 0 and abs(m_dir) >= 0.6 * abs(s_dir):
        why = "market_against"
    else:
        why = "own_against"
    return {"stock": st, "spy": mk, "why": why, "option": p["type"] != "stock"}
