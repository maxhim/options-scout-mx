"""Historical test of the price-based signals: does the trend still work in a panic, and does the snap-back?

Uses the same formulas as the daily engine (signals.compute / ideas.exhaustion) on daily bars,
so a rule that wins here is the rule that runs in the brief.

What it can and cannot test
- Price signals (trend, strength vs SPY, 5-day move, RSI, volume spike, sector move): yes, years back.
- Option flow (new OI, unusual volume, skew): no history at Yahoo, the daily journal tests those.
- Option trades: approximated. A one-week at-the-money option is priced with Black-Scholes at
  max(HV20, HV60) x 1.15 (implied vol usually sits above realized) plus 5% for the bid-ask spread,
  and held to expiry. Good for comparing signals with each other, not a promise of real P&L.
- Universe: today's liquid large caps, so the sample leans towards winners (survivorship). Results are
  shown both raw and relative to SPY; compare signals against each other, not against zero.

Signals are taken at the close of day t and trades enter at that close (the brief runs before the close).
"""
from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from . import sectors

HOLD = 5             # trading days: weekly options
OPT_DAYS = {5: 7, 10: 14, 20: 28}   # holding period (trading days) -> option expiry (calendar days)
IV_MULT = 1.15       # implied over realized volatility
SPREAD = 0.05        # paid on entry, as a share of the premium
IS_END = "2023-06-30"  # in-sample until this date, out-of-sample after
_erf = np.frompyfunc(math.erf, 1, 1)


def _ncdf(x):
    return 0.5 * (1.0 + np.asarray(_erf(np.asarray(x, dtype=float) / math.sqrt(2.0)), dtype=float))


def atm_premium(iv, t=7 / 365, r=0.04):
    """At-the-money call price as a share of the stock price."""
    iv = np.maximum(np.asarray(iv, dtype=float), 0.05)
    d1 = (r + 0.5 * iv ** 2) * t / (iv * math.sqrt(t))
    d2 = d1 - iv * math.sqrt(t)
    return _ncdf(d1) - math.exp(-r * t) * _ncdf(d2)


def frames(bars: dict[str, list[dict]]) -> dict[str, pd.DataFrame]:
    def col(k):
        return pd.DataFrame({t: pd.Series({b["date"]: b[k] for b in bs}) for t, bs in bars.items() if bs}).sort_index()
    return {k: col(k) for k in ("close", "volume")}


def panel(bars: dict[str, list[dict]], hold: int = HOLD) -> pd.DataFrame:
    """One row per (date, ticker) with every signal and the forward result."""
    f = frames(bars)
    # NYSE days only (SPY's): an extra date from one series (an index quoted on an exchange holiday, a stray bar)
    # would put a NaN row into every rolling window and blank out the next 50 days
    days = f["close"]["SPY"].dropna().index
    c_all, v_all = f["close"].reindex(days), f["volume"].reindex(days)
    spx = c_all.get("^GSPC")
    vix = c_all.get("^VIX")
    spy = c_all["SPY"]
    names = [t for t in c_all.columns if not t.startswith("^") and t not in ("SPY", "QQQ")]
    c, v = c_all[names], v_all[names]
    c = c.where(c > 0)

    sma20, sma50 = c.rolling(20).mean(), c.rolling(50).mean()
    ret5, ret20 = c / c.shift(5) - 1, c / c.shift(20) - 1
    trend = (0.5 * np.sign(c - sma20) + 0.3 * np.sign(sma20 - sma50) + 0.2 * (ret5 / 0.05).clip(-1, 1)).clip(-1, 1)
    d = c.diff()
    g, l = d.clip(lower=0).rolling(14).sum(), (-d).clip(lower=0).rolling(14).sum()
    rsi = 100 - 100 / (1 + g / l.replace(0, np.nan))
    rsi = rsi.where(l > 0, 100.0)
    lr = np.log(c / c.shift(1))
    hv20, hv60 = lr.rolling(20).std() * math.sqrt(252), lr.rolling(60).std() * math.sqrt(252)
    em5 = hv20 * math.sqrt(5 / 252)                  # one expected weekly move
    rs20 = ret20.sub(spy / spy.shift(20) - 1, axis=0)
    vr = v / v.rolling(50).mean().shift(1)
    news = vr.rolling(5).max() >= 2.0                # a volume spike in the last 5 days: the move had its own story

    grp = {t: sectors.group(t) for t in names}
    sec5 = pd.DataFrame(index=c.index)
    for gname in set(grp.values()):
        members = [t for t in names if grp[t] == gname]
        sec5[gname] = ret5[members].median(axis=1) if len(members) >= 3 and not gname.startswith("solo") else np.nan
    spy5 = spy / spy.shift(5) - 1
    sec_of = pd.DataFrame({t: (sec5[grp[t]] if grp[t] in sec5 else spy5) for t in names}).fillna(
        pd.DataFrame({t: spy5 for t in names}))
    idio5 = ret5 - sec_of

    fwd = c.shift(-hold) / c - 1
    spy_fwd = spy.shift(-hold) / spy - 1
    univ_fwd = fwd.mean(axis=1)                      # the average stock of the list: removes what the whole list did
    iv = np.maximum(hv20, hv60) * IV_MULT
    prem = pd.DataFrame(atm_premium(iv.values, OPT_DAYS.get(hold, hold * 7 // 5) / 365),
                        index=iv.index, columns=iv.columns) * (1 + SPREAD)

    dd = spx / spx.rolling(63).max() - 1 if spx is not None else pd.Series(np.nan, index=c.index)
    cols = {"trend": trend, "rs20": rs20, "ret5": ret5, "rsi": rsi, "em5": em5, "news": news, "idio5": idio5,
            "fwd": fwd, "prem": prem, "hv20": hv20}
    p = pd.concat({k: x.stack(future_stack=True) for k, x in cols.items()}, axis=1)
    p.index.names = ["date", "ticker"]
    p = p.reset_index()
    cov = p.assign(month=p["date"].str[:7]).groupby("month")[["trend", "rs20", "rsi", "em5", "fwd", "prem"]].count()
    panel.coverage = cov   # rows with data per month and column, for diagnostics
    p = p.dropna(subset=["trend", "rs20", "rsi", "em5", "fwd", "prem"])
    p["spy_fwd"] = p["date"].map(spy_fwd)
    p["univ_fwd"] = p["date"].map(univ_fwd)
    p["vix"] = p["date"].map(vix) if vix is not None else np.nan
    p["dd"] = p["date"].map(dd)
    p["sector"] = p["ticker"].map(grp)
    p["news"] = p["news"].astype(bool)
    return p


def regimes(p: pd.DataFrame) -> pd.DataFrame:
    p["vix_b"] = pd.cut(p["vix"], [0, 17, 22, 28, 200], labels=["VIX<17", "17-22", "22-28", "VIX>=28"], right=False)
    p["dd_b"] = pd.cut(p["dd"], [-1, -0.10, -0.05, 1], labels=["SPX -10%+", "SPX -5..-10%", "SPX near high"], right=False)
    p["panic"] = (p["vix"] >= 25) | (p["dd"] <= -0.07)
    p["period"] = np.where(p["date"] <= IS_END, "in-sample", "out-of-sample")
    return p


def events(p: pd.DataFrame) -> pd.DataFrame:
    """Signal events with their direction. The same ticker-day can be in more than one."""
    ex_bear = (p["rsi"] < 30) | (p["ret5"] < -2 * p["em5"])   # ideas.exhaustion, bear side
    ex_bull = (p["rsi"] > 70) | (p["ret5"] > 2 * p["em5"])
    own_down, own_up = p["idio5"] <= -p["em5"], p["idio5"] >= p["em5"]
    rows = []
    for name, mask, side in [
        ("baseline: any stock, long", pd.Series(True, index=p.index), 1),
        ("trend long", (p["trend"] >= 0.6) & (p["rs20"] > 0.02) & ~ex_bull, 1),
        ("trend short", (p["trend"] <= -0.6) & (p["rs20"] < -0.02) & ~ex_bear, -1),
        ("trend short, already stretched", (p["trend"] <= -0.6) & ex_bear, -1),
        ("trend long, already stretched", (p["trend"] >= 0.6) & ex_bull, 1),
        ("rebound long: fell with its sector, no volume spike", ex_bear & ~own_down & ~p["news"], 1),
        ("rebound long: own drop, no volume spike", ex_bear & own_down & ~p["news"], 1),
        ("rebound long: drop on a volume spike (news)", ex_bear & p["news"], 1),
        ("fade short: spike, no volume spike", ex_bull & ~p["news"], -1),
        ("fade short: spike on a volume spike (news)", ex_bull & p["news"], -1),
    ]:
        e = p[mask].copy()
        e["signal"], e["side"] = name, side
        rows.append(e)
    e = pd.concat(rows, ignore_index=True)
    e["ret"] = e["side"] * e["fwd"]
    e["excess"] = e["side"] * (e["fwd"] - e["spy_fwd"])
    e["vs_univ"] = e["side"] * (e["fwd"] - e["univ_fwd"])
    e["opt"] = np.maximum(0.0, e["ret"]) / e["prem"] - 1   # one-week ATM call (long) or put (short), held to expiry
    return e


def stats(e: pd.DataFrame, by: list[str], hold: int = HOLD) -> pd.DataFrame:
    """Day-clustered stats: every day weighs the same, however many tickers fired that day.
    t is divided by sqrt(hold) because holding windows overlap."""
    out = []
    for key, sub in e.groupby(by, observed=True):
        key = key if isinstance(key, tuple) else (key,)
        d = sub.groupby("date").agg(ret=("ret", "mean"), excess=("excess", "mean"), vs_univ=("vs_univ", "mean"),
                                    opt=("opt", "mean"))
        nd = len(d)
        sd = d["ret"].std() if nd > 2 else np.nan
        out.append({**dict(zip(by, key)), "days": nd, "events": len(sub),
                    "avg %": 100 * d["ret"].mean(), "vs SPY %": 100 * d["excess"].mean(),
                    "vs list %": 100 * d["vs_univ"].mean(),
                    "hit %": 100 * (sub["ret"] > 0).mean(),
                    "option avg %": 100 * d["opt"].mean(), "option median %": 100 * sub["opt"].median(),
                    "option x2 %": 100 * (sub["opt"] >= 1).mean(),
                    "t": d["ret"].mean() / (sd / math.sqrt(nd)) / math.sqrt(hold) if sd and sd > 0 else np.nan,
                    "t vs list": (d["vs_univ"].mean() / (d["vs_univ"].std() / math.sqrt(nd)) / math.sqrt(hold)
                                  if nd > 2 and d["vs_univ"].std() > 0 else np.nan)})
    return pd.DataFrame(out)


# ---------------------------------------------------------------- strategies: a trade history per rule set

def _pick(day: pd.DataFrame, n: int, busy: set, rank) -> pd.DataFrame:
    day = day[~day["ticker"].isin(busy)].copy()
    if day.empty:
        return day
    day["rank"] = rank(day)
    day = day.sort_values(["rank", "ticker"], ascending=[False, True])
    return day.groupby("sector", sort=False).head(1).head(n)   # one idea per sector per day


def simulate(e: pd.DataFrame, rule: str, n: int = 3, hold: int = HOLD) -> pd.DataFrame:
    """Each day take up to n ideas, at most one per sector, no ticker twice while a trade is open."""
    trend_sigs = {"trend long", "trend short"}
    rebound = {"rebound long: fell with its sector, no volume spike", "rebound long: own drop, no volume spike"}
    if rule == "now":            # what the brief does today: trend ideas, stretched ones demoted
        pool = e[e["signal"].isin(trend_sigs)]
    elif rule == "regime":       # trend when calm; in a panic no trend shorts, rebounds instead
        calm = e[e["signal"].isin(trend_sigs) & ~e["panic"]]
        panic = e[e["panic"] & (e["signal"].isin(rebound) | (e["signal"] == "trend long"))]
        pool = pd.concat([calm, panic])
    elif rule == "trend long only":
        pool = e[e["signal"] == "trend long"]
    elif rule == "rebound only":
        pool = e[e["signal"].isin(rebound)]
    else:
        raise ValueError(rule)

    def rank(d):
        tr = d["trend"].abs() + 2 * d["rs20"].abs()
        reb = -d["ret5"] / d["em5"]
        return np.where(d["signal"].isin(rebound), reb, tr)

    dates = sorted(pool["date"].unique())
    all_dates = sorted(e["date"].unique())
    pos = {d: i for i, d in enumerate(all_dates)}
    open_until: dict[str, int] = {}
    trades = []
    for d in dates:
        i = pos[d]
        busy = {t for t, j in open_until.items() if j > i}
        pick = _pick(pool[pool["date"] == d], n, busy, rank)
        for _, r in pick.iterrows():
            open_until[r["ticker"]] = i + hold
            trades.append(r)
    t = pd.DataFrame(trades)
    if not t.empty:
        t["rule"] = rule
        t["year"] = t["date"].str[:4]
    return t


def trade_stats(t: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    g = t.groupby(by, observed=True)
    return pd.DataFrame({
        "trades": g.size(), "hit %": 100 * g["ret"].apply(lambda x: (x > 0).mean()),
        "stock avg %": 100 * g["ret"].mean(), "vs SPY %": 100 * g["excess"].mean(),
        "vs list %": 100 * g["vs_univ"].mean(),
        "option avg %": 100 * g["opt"].mean(), "option median %": 100 * g["opt"].median(),
        "option x2 %": 100 * g["opt"].apply(lambda x: (x >= 1).mean()),
        "option P&L per $100": g["opt"].sum() * 100,
    }).reset_index()


def _md(df: pd.DataFrame) -> str:
    if df is None or df.empty:
        return "_нет данных_\n"
    df = df.copy()
    for k in df.columns:
        if df[k].dtype.kind == "f":
            df[k] = df[k].map(lambda x: "" if pd.isna(x) else f"{x:,.1f}" if k != "t" else f"{x:.2f}")
    head = "| " + " | ".join(map(str, df.columns)) + " |\n|" + "---|" * len(df.columns) + "\n"
    return head + "".join("| " + " | ".join(map(str, r)) + " |\n" for r in df.itertuples(index=False))


def run(bars: dict[str, list[dict]], out: Path, log=print, holds=(5, 10, 20)) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    md = [f"# Бэктест сигналов · {dt.date.today()}\n"]
    summary, trades_all = {}, []
    for hold in holds:
        p = regimes(panel(bars, hold))
        if hold == holds[0]:
            panel.coverage.to_csv(out / "coverage.csv")
            for k in ("SPY", "^GSPC", "^VIX"):
                b = bars.get(k) or []
                log(f"{k}: {len(b)} bars, {b[0]['date'] if b else '-'}..{b[-1]['date'] if b else '-'}")
            md.append(f"{p['ticker'].nunique()} тикеров, {p['date'].min()} — {p['date'].max()}. "
                      f"Опцион: ATM по Блэку–Шоулзу (IV = max(HV20, HV60)×{IV_MULT}, +{SPREAD:.0%} на спред), до экспирации. "
                      "Статистика по дням: каждый день весит одинаково. «vs list» — против средней бумаги списка в тот же день "
                      "(убирает то, что весь список рос). t скорректирован на перекрытие окон; |t| > 2 — заметно.\n")
        e = events(p)
        log(f"backtest hold {hold}: {p['ticker'].nunique()} tickers, {p['date'].nunique()} days "
            f"({p['date'].min()}..{p['date'].max()}), {len(e)} signal events")
        h = f"{hold} дн. (опцион {OPT_DAYS.get(hold)} к.д.)"
        sections = {f"Сигналы целиком · {h}": stats(e, ["signal"], hold),
                    f"Сигналы: паника (VIX>=25 или S&P -7% от максимума) против спокойного рынка · {h}": stats(e, ["signal", "panic"], hold)}
        if hold == holds[0]:
            sections.update({
                f"Сигналы по периодам (до/после {IS_END}) · {h}": stats(e, ["signal", "period"], hold),
                f"Сигналы по VIX · {h}": stats(e, ["signal", "vix_b"], hold),
                f"Сигналы по просадке S&P 500 от 3-мес. максимума · {h}": stats(e, ["signal", "dd_b"], hold),
            })
        trades = pd.concat([simulate(e, r, hold=hold) for r in ("now", "regime", "trend long only", "rebound only")], ignore_index=True)
        trades["panic"] = trades["panic"].astype(bool)
        trades["hold"] = hold
        trades_all.append(trades)
        sections.update({
            f"Стратегии целиком · {h}": trade_stats(trades, ["rule"]),
            f"Стратегии по периодам · {h}": trade_stats(trades, ["rule", "period"]),
            f"Стратегии по годам · {h}": trade_stats(trades, ["rule", "year"]),
            f"Стратегии: паника против спокойного рынка · {h}": trade_stats(trades, ["rule", "panic"]),
        })
        for k, v in sections.items():
            md.append(f"\n## {k}\n\n" + _md(v))
        summary.update({k: v.to_dict(orient="records") for k, v in sections.items()})
    (out / "summary.md").write_text("".join(md), encoding="utf-8")
    keep = ["hold", "rule", "date", "ticker", "sector", "signal", "side", "trend", "rs20", "ret5", "rsi", "news", "vix", "dd",
            "panic", "fwd", "spy_fwd", "univ_fwd", "ret", "excess", "vs_univ", "prem", "opt"]
    pd.concat(trades_all, ignore_index=True)[keep].to_csv(out / "trades.csv", index=False, float_format="%.5f")
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, default=str, indent=1), encoding="utf-8")
    return summary


# ---------------------------------------------------------------- analysts: does revision momentum add anything?

def analyst_series(p: pd.DataFrame, actions: dict[str, list[dict]], window: int = 5) -> pd.Series:
    """Net analyst changes (ratings + targets) over the last `window` trading days, known before day t's close.
    An action dated on day t is not counted on day t: it may have come after the close. A weekend action
    counts from the next trading day."""
    from . import analysts

    days = pd.Index(sorted(p["date"].unique()))
    out = {}
    for tk, acts in actions.items():
        daily = analysts.daily_net(acts)
        if not daily:
            continue
        s = pd.Series(0.0, index=days)
        for d, n in daily.items():
            i = days.searchsorted(d)            # the action's day, or the next trading day
            if i < len(days):
                s.iloc[i] += n
        out[tk] = s.rolling(window, min_periods=1).sum().shift(1)
    if not out:
        return pd.Series(np.nan, index=p.index)
    wide = pd.DataFrame(out)
    st = wide.stack(future_stack=True)
    st.index.names = ["date", "ticker"]
    return pd.Series(p.set_index(["date", "ticker"]).index.map(st.to_dict()), index=p.index).astype(float)


def analyst_events(p: pd.DataFrame) -> pd.DataFrame:
    """Analyst momentum alone, and as a filter on the trend ideas the brief already gives."""
    an = p["an"].fillna(0)
    ex_bear = (p["rsi"] < 30) | (p["ret5"] < -2 * p["em5"])
    ex_bull = (p["rsi"] > 70) | (p["ret5"] > 2 * p["em5"])
    t_long = (p["trend"] >= 0.6) & (p["rs20"] > 0.02) & ~ex_bull
    t_short = (p["trend"] <= -0.6) & (p["rs20"] < -0.02) & ~ex_bear
    covered = p["covered"]
    rows = []
    for name, mask, side in [
        ("baseline: any covered stock, long", covered, 1),
        ("analysts raise (net >= +2), long", covered & (an >= 2), 1),
        ("analysts raise (net +1), long", covered & (an == 1), 1),
        ("analysts cut (net <= -2), short", covered & (an <= -2), -1),
        ("analysts cut (net -1), short", covered & (an == -1), -1),
        ("trend long, analysts raising", covered & t_long & (an >= 1), 1),
        ("trend long, analysts quiet", covered & t_long & (an == 0), 1),
        ("trend long, analysts cutting", covered & t_long & (an <= -1), 1),
        ("trend short, analysts cutting", covered & t_short & (an <= -1), -1),
        ("trend short, analysts quiet", covered & t_short & (an == 0), -1),
        ("trend short, analysts raising", covered & t_short & (an >= 1), -1),
    ]:
        e = p[mask].copy()
        e["signal"], e["side"] = name, side
        rows.append(e)
    e = pd.concat(rows, ignore_index=True)
    e["ret"] = e["side"] * e["fwd"]
    e["excess"] = e["side"] * (e["fwd"] - e["spy_fwd"])
    e["vs_univ"] = e["side"] * (e["fwd"] - e["univ_fwd"])
    e["opt"] = np.maximum(0.0, e["ret"]) / e["prem"] - 1
    return e


def run_analysts(bars: dict[str, list[dict]], actions: dict[str, list[dict]], out: Path, log=print,
                 holds=(5, 10, 20)) -> dict:
    from . import analysts

    out.mkdir(parents=True, exist_ok=True)
    # what Yahoo has: changes per year, and how many carry a price target
    cov = []
    for tk, acts in actions.items():
        for a in acts:
            r, t = analysts.classify(a)
            cov.append({"year": a["date"][:4], "ticker": tk, "rating": r != 0, "target": t != 0, "any": bool(r or t)})
    cov = pd.DataFrame(cov)
    first = {tk: acts[0]["date"] for tk, acts in actions.items() if acts}
    md = [f"# Бэктест: импульс пересмотров аналитиков · {dt.date.today()}\n",
          f"Пересмотры Yahoo по {len(first)} тикерам из {len(actions)}. Сигнал — чистое число изменений "
          "(повышение рейтинга или цели +1, понижение −1) за 5 торговых дней до дня входа; действие в день входа "
          "не учитывается (могло выйти после закрытия). Вход по закрытию. «vs list» — против средней бумаги списка. "
          "Сравнивать строки между собой; |t| > 2 — заметно.\n"]
    if len(cov):
        y = cov.groupby("year").agg(tickers=("ticker", "nunique"), rating=("rating", "sum"), target=("target", "sum"))
        md.append("\n## Что есть в истории Yahoo (изменения по годам)\n\n" + _md(y.reset_index()))
    summary = {}
    for hold in holds:
        p = regimes(panel(bars, hold))
        p["an"] = analyst_series(p, actions)
        # covered = Yahoo has history for the ticker by that date
        p["covered"] = p["date"] >= p["ticker"].map(first).fillna("9999")
        e = analyst_events(p)
        log(f"analysts hold {hold}: {int(p['covered'].sum())} covered ticker-days, {len(e)} events")
        h = f"{hold} дн. (опцион {OPT_DAYS.get(hold)} к.д.)"
        sections = {f"Сигналы · {h}": stats(e, ["signal"], hold),
                    f"Сигналы по периодам (до/после {IS_END}) · {h}": stats(e, ["signal", "period"], hold),
                    f"Сигналы: паника против спокойного рынка · {h}": stats(e, ["signal", "panic"], hold)}
        for k, v in sections.items():
            md.append(f"\n## {k}\n\n" + _md(v))
        summary.update({k: v.to_dict(orient="records") for k, v in sections.items()})
    (out / "analysts.md").write_text("".join(md), encoding="utf-8")
    (out / "analysts.json").write_text(json.dumps(summary, ensure_ascii=False, default=str, indent=1), encoding="utf-8")
    return summary


# ---------------------------------------------------------------- exits: which take-profit / stop / time rule keeps more

def bs_call(s, k, t, iv, r=0.04):
    """Black-Scholes call value (vectorized over s)."""
    s = np.asarray(s, dtype=float)
    if t <= 0:
        return np.maximum(s - k, 0.0)
    d1 = (np.log(s / k) + (r + 0.5 * iv ** 2) * t) / (iv * math.sqrt(t))
    return s * _ncdf(d1) - k * math.exp(-r * t) * _ncdf(d1 - iv * math.sqrt(t))


def bs_put(s, k, t, iv, r=0.04):
    return bs_call(s, k, t, iv, r) - np.asarray(s, dtype=float) + k * math.exp(-r * t)


STOCK_RULES = {
    # name: (target in expected moves, stop in expected moves, trailing stop in ATRs, max days, break-even after half target)
    "сейчас: цель 1σ, стоп σ/2 (≥1 ATR), 10 дн.": (1.0, 0.5, None, 10, False),
    "без цели и стопа, 10 дн.": (None, None, None, 10, False),
    "цель 1σ, стоп σ/2, 5 дн.": (1.0, 0.5, None, 5, False),
    "цель 1σ, стоп σ/2, 20 дн.": (1.0, 0.5, None, 20, False),
    "цель 1.5σ, стоп σ/2, 20 дн.": (1.5, 0.5, None, 20, False),
    "цель 0.5σ, стоп σ/2, 10 дн.": (0.5, 0.5, None, 10, False),
    "цель 1σ, стоп в безубыток после ½ цели": (1.0, 0.5, None, 10, True),
    "плавающий стоп 2 ATR, без цели, 20 дн.": (None, None, 2.0, 20, False),
    "плавающий стоп 1.5 ATR + цель 1.5σ, 20 дн.": (1.5, None, 1.5, 20, False),
}

OPTION_RULES = {
    # name: (take-profit on premium, stop on premium, max days)  — an ATM option of about 4 weeks
    "сейчас: тейк +100%, стоп −50%, 10 дн.": (1.0, -0.5, 10),
    "тейк +50%, стоп −50%, 10 дн.": (0.5, -0.5, 10),
    "тейк +50%, без стопа, 10 дн.": (0.5, None, 10),
    "тейк +100%, без стопа, 10 дн.": (1.0, None, 10),
    "тейк +30%, стоп −30%, 10 дн.": (0.3, -0.3, 10),
    "без тейка и стопа, 10 дн.": (None, None, 10),
    "без тейка и стопа, 5 дн.": (None, None, 5),
    "тейк +100%, стоп −50%, 15 дн.": (1.0, -0.5, 15),
}


def exit_entries(p: pd.DataFrame, gap: int = 5) -> pd.DataFrame:
    """Trend ideas as the brief gives them (bears off in a panic), at most one per ticker every `gap` days."""
    ex_bear = (p["rsi"] < 30) | (p["ret5"] < -2 * p["em5"])
    ex_bull = (p["rsi"] > 70) | (p["ret5"] > 2 * p["em5"])
    lo = (p["trend"] >= 0.6) & (p["rs20"] > 0.02) & ~ex_bull
    sh = (p["trend"] <= -0.6) & (p["rs20"] < -0.02) & ~ex_bear & ~p["panic"]
    e = p[lo | sh].copy()
    e["side"] = np.where(lo[lo | sh], 1, -1)
    e = e.sort_values(["ticker", "date"])
    keep, last = [], {}
    days = {d: i for i, d in enumerate(sorted(p["date"].unique()))}
    for i, (tk, d) in enumerate(zip(e["ticker"], e["date"])):
        k = days[d]
        if tk not in last or k - last[tk] >= gap:
            keep.append(i)
            last[tk] = k
    return e.iloc[keep]


def simulate_exits(e: pd.DataFrame, bars: dict[str, list[dict]]):
    """Each entry through every rule. Prices: next days' highs/lows for stock exits (stop first when both are hit
    the same day), closes for options. Entry at the signal day's close."""
    hist = {t: pd.DataFrame(bs).set_index("date")[["high", "low", "close"]] for t, bs in bars.items() if bs}
    out = []
    for r in e.itertuples(index=False):
        h = hist.get(r.ticker)
        if h is None or r.date not in h.index:
            continue
        i0 = h.index.get_loc(r.date)
        path = h.iloc[i0 + 1:i0 + 21]
        if len(path) < 20:
            continue
        s0, d = h["close"].iloc[i0], r.side
        w = h.iloc[max(0, i0 - 14):i0 + 1]
        pc = w["close"].shift(1)
        tr = pd.concat([w["high"] - w["low"], (w["high"] - pc).abs(), (w["low"] - pc).abs()], axis=1).max(axis=1).iloc[1:]
        atr = float(tr.mean()) if len(tr) else s0 * 0.02
        vol = max(r.hv20, 0.15) if not np.isnan(r.hv20) else 0.3
        base = {"date": r.date, "ticker": r.ticker, "side": d, "period": "in-sample" if r.date <= IS_END else "out-of-sample"}
        # stocks
        for name, (tg, sp, trail, days, be) in STOCK_RULES.items():
            mv = s0 * vol * math.sqrt(10 / 252)
            tgt = s0 + d * tg * mv if tg else None
            stop_d = max(sp * mv, atr) if sp else None
            stop = s0 - d * stop_d if stop_d else None
            best, res, held = s0, None, days
            for j in range(days):
                hh, ll, cc = path["high"].iloc[j], path["low"].iloc[j], path["close"].iloc[j]
                fav, adv = (hh, ll) if d > 0 else (ll, hh)
                if trail:
                    best = max(best, fav) if d > 0 else min(best, fav)
                    tstop = best - d * trail * atr
                    stop = tstop if stop is None else (max(stop, tstop) if d > 0 else min(stop, tstop))
                if stop is not None and (adv - stop) * d <= 0:
                    res, held = (stop / s0 - 1) * d, j + 1
                    break
                if tgt is not None and (fav - tgt) * d >= 0:
                    res, held = (tgt / s0 - 1) * d, j + 1
                    break
                if be and tg and (fav - (s0 + d * tg * mv / 2)) * d >= 0:
                    stop = s0 if stop is None else (max(stop, s0) if d > 0 else min(stop, s0))
            if res is None:
                res = (path["close"].iloc[days - 1] / s0 - 1) * d
            out.append({**base, "kind": "акции", "rule": name, "ret": res, "days": held})
        # options: an at-the-money option of 28 calendar days, bought with a 5% spread, sold with 5% off
        iv = max(vol, 0.15) * IV_MULT
        f = bs_call if d > 0 else bs_put
        p0 = float(f(s0, s0, 28 / 365, iv)) * (1 + SPREAD)
        vals = [float(f(path["close"].iloc[j], s0, max(28 - (j + 1) * 7 / 5, 0) / 365, iv)) * (1 - SPREAD) for j in range(20)]
        for name, (tp, sp, days) in OPTION_RULES.items():
            res, held = None, days
            for j in range(days):
                rj = vals[j] / p0 - 1
                if sp is not None and rj <= sp:
                    res, held = rj, j + 1
                    break
                if tp is not None and rj >= tp:
                    res, held = rj, j + 1
                    break
            if res is None:
                res = vals[days - 1] / p0 - 1
            out.append({**base, "kind": "опционы", "rule": name, "ret": res, "days": held})
    return pd.DataFrame(out)


def exit_stats(x: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    rows = []
    for k, g in x.groupby(by, sort=False):
        k = k if isinstance(k, tuple) else (k,)
        daily = g.groupby("date")["ret"].mean()
        t = daily.mean() / daily.std(ddof=1) * math.sqrt(len(daily)) if len(daily) > 2 and daily.std(ddof=1) > 0 else np.nan
        rows.append(dict(zip(by, k)) | {"сделок": len(g), "средний %": g["ret"].mean() * 100, "медиана %": g["ret"].median() * 100,
                                         "в плюсе %": (g["ret"] > 0).mean() * 100, "дней в сделке": g["days"].mean(), "t": t})
    return pd.DataFrame(rows)


def run_exits(bars: dict[str, list[dict]], out: Path, log=print) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    p = regimes(panel(bars, 10))
    e = exit_entries(p)
    log(f"exits: {len(e)} entries")
    x = simulate_exits(e, bars)
    md = [f"# Бэктест: правила выхода · {dt.date.today()}\n",
          f"Идеи по тренду, как в брифе (медвежьи в панике отключены), не чаще раза в 5 дней на тикер: {len(e)} входов. "
          "Акции: выход по максимумам/минимумам дня, при касании цели и стопа в один день считается стоп. "
          "Опционы: опцион на деньгах на 4 недели, оценка по Блэку — Шоулзу от закрытий, спред 5% на входе и выходе. "
          "«Средний %» — к цене входа (для опционов — к премии). |t| > 2 — разница заметна.\n"]
    sections = {}
    for kind in ("акции", "опционы"):
        g = x[x["kind"] == kind]
        sections[f"{kind}: все годы"] = exit_stats(g, ["rule"])
        sections[f"{kind}: до и после {IS_END}"] = exit_stats(g, ["rule", "period"])
        sections[f"{kind}: лонги и шорты"] = exit_stats(g.assign(сторона=np.where(g["side"] > 0, "лонг", "шорт")), ["rule", "сторона"])
    for k, v in sections.items():
        md.append(f"\n## {k}\n\n" + _md(v))
    (out / "exits.md").write_text("".join(md), encoding="utf-8")
    (out / "exits.json").write_text(json.dumps({k: v.to_dict(orient="records") for k, v in sections.items()},
                                               ensure_ascii=False, default=str, indent=1), encoding="utf-8")
    return sections
