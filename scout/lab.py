"""The lab: experimental strategies tracked on the live market, hidden from users.

Every run, each strategy below picks its own ideas from the same scan (rows) and records them in a separate
table (lab_recs). They are closed by the same rules as the real journal (journal.evaluate), and only the
owner's encrypted /admin/ page shows them. A strategy reaches the brief only after its record says so.

Strategies that need data the scan doesn't have yet (insider clusters, post-earnings drift) are added when
their sources are; the ones here run on metrics the scan already collects.
"""
from __future__ import annotations

import json

from . import journal

SCHEMA = """
CREATE TABLE IF NOT EXISTS lab_recs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  strategy TEXT, as_of TEXT, ticker TEXT, kind TEXT, side TEXT, score REAL, driver TEXT,
  plan TEXT, status TEXT DEFAULT 'open',
  exit_date TEXT, exit_price REAL, result_r REAL, exit_reason TEXT
);
"""

STRATEGIES = {
    "cheap_vol": ("Дешёвая волатильность", "Опцион по направлению сигнала, когда IV < 0.7 × фактической волатильности "
                  "(премия ниже реальных движений акции). Порог силы 40 вместо 50."),
    "trend_puts": ("Путы по тренду", "Пут по нисходящему тренду, как бриф давал до 05.12.2026: сила от 50, не в панике. "
                   "Убраны из брифа после бэктеста выходов (около −15% за сделку); здесь проверяются на живом рынке."),
    "squeeze": ("Сжатие шортов", "Лонг акции: в коротких позициях от 15% бумаг в обращении, на закрытие нужно 3+ дня, "
                "направление вверх и деньги идут в коллы."),
}


class LabBook:
    """The real journal's interface (open_recs, closed_recs, close_rec, has_open) over lab_recs,
    so journal.evaluate closes lab ideas by exactly the same rules."""

    def __init__(self, store):
        self.db = store.db
        self.db.executescript(SCHEMA)

    def add(self, strategy, as_of, ticker, kind, side, score, driver, plan):
        self.db.execute("INSERT INTO lab_recs (strategy,as_of,ticker,kind,side,score,driver,plan) VALUES (?,?,?,?,?,?,?,?)",
                        (strategy, as_of, ticker, kind, side, score, driver, json.dumps(plan)))

    def _rows(self, where, order):
        return [dict(r) | {"plan": json.loads(r["plan"])} for r in
                self.db.execute(f"SELECT * FROM lab_recs WHERE {where} ORDER BY {order}")]

    def open_recs(self):
        return self._rows("status='open'", "as_of")

    def closed_recs(self):
        return self._rows("status='closed'", "exit_date")

    def has_open(self, strategy, ticker):
        return self.db.execute("SELECT 1 FROM lab_recs WHERE status='open' AND strategy=? AND ticker=?",
                               (strategy, ticker)).fetchone() is not None

    def close_rec(self, rid, date, price, r, reason):
        self.db.execute("UPDATE lab_recs SET status='closed', exit_date=?, exit_price=?, result_r=?, exit_reason=? WHERE id=?",
                        (date, price, r, reason, rid))


def picks(rows: list[dict], panic: bool) -> list[tuple[str, dict, str, dict]]:
    """(strategy, row, kind, plan) for every experimental idea in today's scan."""
    out = []
    for r in rows:
        if r.get("market"):
            continue
        m, s = r["m"], r["s"]
        if panic and s["side"] == "bear":
            continue
        ivhv = m.get("iv_hv")
        if r.get("option") and ivhv is not None and ivhv < 0.7 and (r.get("option_score") or 0) >= 40:
            out.append(("cheap_vol", r, "option", r["option"]))
        o = r.get("option") or {}
        if s["side"] == "bear" and o.get("right") == "put" and (r.get("option_score") or 0) >= 50:
            out.append(("trend_puts", r, "option", o))
        sf, dtc = m.get("short_float"), m.get("days_to_cover")
        if (sf and sf >= 0.15 and dtc and dtc >= 3 and s["side"] == "bull" and (m.get("flow_bias") or 0) > 0
                and r.get("stock")):
            out.append(("squeeze", r, "stock", r["stock"]))
    return out


def record(store, rows, as_of_iso: str, panic: bool, now_utc: str) -> int:
    lab = LabBook(store)
    n = 0
    for strat, r, kind, plan in picks(rows, panic):
        if lab.has_open(strat, r["ticker"]):
            continue
        sc = r["s"]["stock_score"] if kind == "stock" else r.get("option_score") or 0
        lab.add(strat, as_of_iso, r["ticker"], kind, r["s"]["side"], sc, r["s"]["driver"],
                dict(plan, published=now_utc, regime="panic" if panic else "calm"))
        n += 1
    return n


def evaluate(store, as_of, bars_today, chains_today):
    return journal.evaluate(LabBook(store), as_of, bars_today, chains_today)


def summary(store, cfg) -> dict:
    """Per strategy: closed (count, winners, $ and % of the account), open."""
    lab = LabBook(store)
    closed, opened = lab.closed_recs(), lab.open_recs()
    out = {}
    for k in STRATEGIES:
        c = [x for x in closed if x["strategy"] == k]
        usd = [journal.usd(x, x["result_r"], cfg) for x in c]
        out[k] = {"n": len(c), "win": sum(1 for u in usd if u > 0), "usd": sum(usd),
                  "open": [x for x in opened if x["strategy"] == k], "closed": c[-15:][::-1]}
    return out
