"""/check TICKER: the engine's view of one ticker, on request in Telegram.

Same signals and idea builders as the daily scan (pipeline.analyze), nothing written to the journal or the metrics.
Answered by the 5-minute poll (python -m scout poll); owner only while it is tested.
"""
from __future__ import annotations

import datetime as dt
import re

from . import ideas, pipeline, report
from .report import E, _date, _exp, _pct, _right, t

TICKER = re.compile(r"^[A-Z]{1,5}([.-][A-Z]{1,2})?$")
DAILY_LIMIT = 5
BUTTON = "🔎 Проверить тикер"
KEYBOARD = {"keyboard": [[{"text": BUTTON}]], "resize_keyboard": True, "is_persistent": True}
PROMPT = ("Напиши тикер, например <b>FSLR</b> или <b>NVDA</b>.\n"
          "<i>Бот проверяет сообщения раз в 5 минут, поэтому разбор придёт в течение 5 минут, а не сразу.</i>")
HINT = "🔎 Любой тикер — просто напиши его боту (например, FSLR), разбор придёт в течение 5 минут."
HINTS = {"ru": HINT, "uk": "🔎 Будь-який тікер — просто напиши його боту (наприклад, FSLR), розбір прийде протягом 5 хвилин.",
         "en": "🔎 Any ticker — just send it to the bot (e.g. FSLR), the analysis arrives within 5 minutes."}


def ticker_of(text: str) -> str | None:
    """'/check fslr', 'FSLR', '$fslr' -> 'FSLR'. Plain words that aren't a ticker give None."""
    t_ = text.strip()
    if t_.split()[0].split("@")[0].lower() == "/check":
        return parse(t_)
    if len(t_.split()) == 1:
        tk = t_.upper().lstrip("$")
        return tk if TICKER.match(tk) else None
    return None


def parse(text: str) -> str | None:
    """'/check fslr' -> 'FSLR'; None when there is no plausible ticker."""
    parts = text.strip().split()
    if len(parts) < 2:
        return None
    tk = parts[1].upper().lstrip("$")
    return tk if TICKER.match(tk) else None


def allowed(data: dict, cid: str, owner: str | None, today: str) -> bool:
    """Five checks a day per user; the owner has no limit. Counts are kept in the (encrypted) subscriber file."""
    if owner and cid == str(owner):
        return True
    c = data.setdefault("checks", {}).get(cid) or {}
    if c.get("date") != today:
        c = {"date": today, "n": 0}
    if c["n"] >= DAILY_LIMIT:
        return False
    c["n"] += 1
    data["checks"][cid] = c
    return True


def analyze(tk: str, provider, store, cfg: dict, as_of: dt.date, log=print) -> dict | None:
    spy = provider.history("SPY", 60) or []
    spy_r20 = spy[-1]["close"] / spy[-21]["close"] - 1 if len(spy) > 21 else None
    res = pipeline.analyze(tk, as_of, provider, store, cfg, None, spy_r20, {}, {tk}, None, log, save=False)
    return res[0] if res else None


def render(tk: str, row: dict | None, store, cfg: dict, as_of: dt.date, filings: list | None = None) -> str:
    report._set("ru")
    if row is None:
        return f"🔎 <b>{E(tk)}</b>: не нашёл котировок или опционов. Проверь тикер (например, /check FSLR)."
    m, s = row["m"], row["s"]
    day = (m["price"] / m["prev_close"] - 1) if m.get("prev_close") else None
    head = f"🔎 <b>{E(tk)}</b>" + (f" · {E(report._sec(row))}" if report._sec(row) else "") + f" · ${m['price']:,.2f}"
    if day is not None:
        head += f" ({_pct(day, 1)} за день)"
    L = [head]
    side = "🟢 рост" if s["side"] == "bull" else "🔴 падение"
    best = max(row.get("option_score", 0), s["stock_score"])
    verdict = ("сильный сигнал" if best >= 65 else "сигнал есть" if best >= cfg["output"].get("min_score", 55)
               else "слабый сигнал, идеи нет")
    L.append(f"Направление: {side} · сила {best:.0f} из 100 — {verdict}")
    why = [x for x in report._reasons(s)][:4]
    if why:
        L.append("\n".join(f"• {E(x)}" for x in why))
    p = row.get("option")
    if p:
        g = ideas.guard(p) or {}
        lim = f" (не дороже ${g['entry_max']:.2f})" if g.get("entry_max") else ""
        L.append(f"🎯 Опцион: {_right(p)} {p['strike']:g} до {_exp(p['exp'])} за ${p['entry']:.2f}{lim} · "
                 f"безубыток ${p['breakeven']:,.2f} ({_pct(report._be(p), 1)}) · шанс {p['pop'] * 100:.0f}% · сила {row['option_score']:.0f}")
        sp = ideas.spread_note(p)
        if sp:
            L.append(f"⚠ Спред ${sp['spread']:.2f} = {sp['pct'] * 100:.0f}% цены: лимитный ордер около ${sp['mid']:.2f}, не по рынку.")
    elif row.get("option_why"):
        L.append(f"🎯 Опцион: нет подходящего — {E(row['option_why'].split(' (')[0])}")
    sp = row.get("stock")
    if sp and s["stock_score"] >= cfg["output"].get("min_score", 55):
        bull = s["side"] == "bull"
        L.append(f"📈 Акция: {'лонг' if bull else 'шорт'} ${sp['entry']:,.2f} → цель ${sp['target']:,.2f} "
                 f"({_pct(sp['target_pct'] * (1 if bull else -1), 0)}) · стоп ${sp['stop']:,.2f} · до {_date(sp['exit_by'])}")
    an = report._analysts(m, html=False)
    if an:
        L.append("👥 " + E(an))
    ev = []
    if m.get("earnings_days") is not None and m["earnings_days"] >= 0 and not any(x.startswith("Отчёт") for x in why):
        ev.append(f"отчёт через {m['earnings_days']} дн. ({_date(m['earnings'])})")
    for f in filings or []:
        if f["ticker"] == tk:
            ev.append(f"8-K {_date(f['date'])}: " + "; ".join(it[1] for it in f["items"]))
    if ev:
        L.append("🗓 " + E(" · ".join(ev)))
    mine = [r for r in store.open_recs() if r["ticker"] == tk]
    if mine:
        L.append("📒 В журнале: " + ", ".join(f"{report.idea_label(r)} с {_date(r['as_of'])}" for r in mine))
    L.append("<i>Разбор по данным на момент запроса, не инвестиционный совет.</i>")
    return "\n\n".join(L)


def answer(text: str, provider, store, cfg: dict, as_of: dt.date, filings=None, log=print) -> str:
    tk = ticker_of(text)
    if not tk:
        return "Напиши тикер: /check FSLR"
    try:
        row = analyze(tk, provider, store, cfg, as_of, log)
    except Exception as ex:
        log(f"check {tk}: {type(ex).__name__}: {ex}")
        row = None
    return render(tk, row, store, cfg, as_of, filings)
