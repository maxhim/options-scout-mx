"""CLI.

  python -m scout run                      # today, provider from SCOUT_PROVIDER (default yfinance)
  python -m scout run --window             # evening brief, only inside the last session hour (cron)
  python -m scout run --intraday           # daytime alert: new strong ideas + closed ones (cron)
  python -m scout run --test               # manual check: works on a copy of the DB, journal untouched
  python -m scout run --provider tradier
  python -m scout run --date 2026-11-24 --provider demo
  python -m scout demo --days 40           # simulate 40 sessions on synthetic data
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path

import yaml

from . import notify, pipeline, report
from .providers import DemoProvider, make_provider
from .storage import Store

ROOT = Path(__file__).resolve().parent.parent


def load_cfg(path: str | None) -> dict:
    with open(path or ROOT / "config.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg.setdefault("market", ["SPY", "QQQ"])
    cfg["earnings"] = {k: str(v) for k, v in (cfg.get("earnings") or {}).items()}
    return cfg


def write_outputs(brief: dict, out: Path, dated=True, weekly=False):
    """Russian page at reports/, English at reports/en/. Returns (texts by language, slim json)."""
    out.mkdir(parents=True, exist_ok=True)
    page = report.render_html(brief, "ru")
    if dated:  # the dated page also marks "evening brief done today"
        (out / f"{brief['as_of']}.html").write_text(page, encoding="utf-8")
    (out / "index.html").write_text(page, encoding="utf-8")
    (out / "en").mkdir(exist_ok=True)
    (out / "en" / "index.html").write_text(report.render_html(brief, "en"), encoding="utf-8")
    slim = {k: brief[k] for k in ("as_of", "provider", "avoid", "stats_all", "stats_30", "errors")}
    slim["options"] = [{"ticker": r["ticker"], "score": r["option_score"], "plan": r["option"],
                        "reasons": r["s"]["reasons"]} for r in brief["options"]]
    slim["stocks"] = [{"ticker": r["ticker"], "score": r["s"]["stock_score"], "plan": r["stock"],
                       "reasons": r["s"]["reasons"]} for r in brief["stocks"]]
    # the raw brief stays out of the public site (it names the data source): kept with the data, not the pages
    raw = ROOT / "data" if Path(out).resolve() == (ROOT / "reports").resolve() else None
    texts = {lang: report.render_text(brief, weekly=weekly, lang=lang) for lang in ("ru", "en", "uk")}
    if raw:
        (raw / "brief.json").write_text(json.dumps(slim, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        (raw / "brief.txt").write_text(texts["ru"], encoding="utf-8")
    return texts, slim


def preclose(ny: dt.datetime) -> bool:
    """The last hour of today's NYSE session (holidays and early closes included): the only time
    ideas go into the track record."""
    from . import calendar
    return calendar.preclose(ny)


def opening_rush(ny: dt.datetime) -> bool:
    """The first 30 minutes of today's NYSE session."""
    from . import calendar
    return calendar.opening_rush(ny)


def bot_username(cfg: dict) -> str:
    """The bot's @username for the subscribe button: asked from Telegram, else config."""
    token = os.environ.get("TELEGRAM_TOKEN")
    if token:
        try:
            import requests

            r = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=15)
            if r.ok:
                return r.json()["result"]["username"]
        except Exception:
            pass
    return (cfg.get("telegram") or {}).get("bot_username") or "option_scout_bot"


def poll(a, cfg):
    """One pass over new bot messages: subscriptions as before, /check answered (owner only while tested)."""
    from zoneinfo import ZoneInfo

    from . import check, subscribers

    token, owner = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token:
        print("no TELEGRAM_TOKEN")
        return
    path = ROOT / "data" / "subscribers.enc"
    data = subscribers.load(path, token)
    tg = cfg.get("telegram") or {}
    gateway = tg.get("gateway") if tg.get("webhook") else None
    get_updates, send = subscribers.telegram_api(token, gateway)
    other: list = []
    log = subscribers.sync(token, data, send, get_updates, owner, other)
    if log:
        print("subscribers:", " ".join(log))
    public = bool((cfg.get("telegram") or {}).get("check_public"))
    if other:
        subscribers.set_commands(token, owner, public)
    ny = dt.datetime.now(ZoneInfo("America/New_York"))
    store = prov = None
    for cid, text, _ in other:
        is_owner = bool(owner) and cid == str(owner)
        cmd = text.split()[0].split("@")[0].lower()
        tk = check.ticker_of(text)
        if text == check.BUTTON or (cmd == "/check" and not tk):
            send(cid, check.PROMPT if (is_owner or public) else "🔎 Проверка тикеров скоро будет доступна всем подписчикам.",
                 check.KEYBOARD if (is_owner or public) else None)
            continue
        if not tk:
            send(cid, "Не понял. Напиши тикер (например, FSLR) или нажми «" + check.BUTTON + "». Отписаться: /stop"
                 if (is_owner or public) else "Команды: /start · /stop")
            continue
        if not (is_owner or public):
            send(cid, "🔎 Проверка тикеров скоро будет доступна всем подписчикам.")
            continue
        if not check.allowed(data, cid, owner, ny.date().isoformat()):
            send(cid, f"Лимит: {check.DAILY_LIMIT} проверок в день. Завтра снова.")
            continue
        if store is None:
            store = Store(Path(a.db), Path(a.db).with_name("scout-chains.db"))
            prov = make_provider(a.provider, ny.date())
        filings = []
        if os.environ.get("SEC_USER_AGENT"):
            from . import sec
            try:
                filings = sec.recent([tk], ny.date() - dt.timedelta(days=4)) or []
            except Exception as ex:
                print("sec:", ex)
        send(cid, check.answer(text, prov, store, cfg, ny.date(), filings), check.KEYBOARD)
        print(f"check answered: {tk}")
    subscribers.save(path, token, data)
    subscribers.ack(token, gateway, data.get("offset", 0))


POLL = lambda cfg: bool((cfg.get("telegram") or {}).get("poll"))
CHECK_PUBLIC = False   # set from config in main(): telegram.check_public


def deliver(texts: dict, test: bool, subs_path: Path, consume: bool = True):
    """Test runs go to the owner only; real runs to every subscriber in their language."""
    from . import subscribers

    texts = {k: v for k, v in texts.items() if v}
    if test:   # owner only, in the language of his own /start
        if texts:
            lang = "ru"
            try:
                own = (subscribers.run_load(subs_path) or {}).get("subs", {}).get(str(os.environ.get("TELEGRAM_CHAT_ID")))
                lang = (own or {}).get("lang") or "ru"
            except Exception:
                pass
            lang = lang if lang in texts else "ru"
            notify.telegram(texts[lang], notify.site_url(lang), lang)
        return None, None
    # subscribers are synced on every real run, even when there is nothing to send, unless the 5-minute poll
    # (python -m scout poll) reads the bot's messages: then only one of them may consume Telegram updates
    data = (subscribers.run_sync(subs_path) if consume else subscribers.run_load(subs_path)) or {}
    if not texts:
        return 0, data
    from .check import HINTS
    rec = subscribers.recipients(data, os.environ.get("TELEGRAM_CHAT_ID"))
    owner = os.environ.get("TELEGRAM_CHAT_ID")
    hint = {c: HINTS[lg] for c, lg in rec.items() if lg in HINTS and (CHECK_PUBLIC or c == str(owner))}
    n = notify.broadcast(texts, rec, hint)
    print(f"delivered to {n} chats")
    return n, data


def record_run(store, brief, mode, delivered, subs, out: Path, subs_path: Path, cfg: dict | None = None):
    """Run history (counts only) for the admin page, then rebuild the encrypted admin page."""
    from . import admin, subscribers

    owner = os.environ.get("TELEGRAM_CHAT_ID")
    if subs is None and os.environ.get("TELEGRAM_TOKEN"):
        try:
            subs = subscribers.load(subs_path, os.environ["TELEGRAM_TOKEN"])
        except Exception:
            subs = None
    u = brief.get("universe") or {}
    rg = (brief.get("macro") or {}).get("regime") or {}
    n_subs = len([c for c in subs.get("subs", {}) if c != str(owner)]) if subs else None
    store.log_run({"ts": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "as_of": brief["as_of"],
                   "mode": mode, "options": len(brief["options"]), "stocks": len(brief["stocks"]),
                   "checked": u.get("checked"), "liquid": u.get("passed"), "deep": u.get("deep"),
                   "errors": len(brief["errors"]), "delivered": delivered, "subscribers": n_subs,
                   "regime": rg.get("label"), "vix": rg.get("vix")})
    repo = os.environ.get("GITHUB_REPOSITORY", "maxhim/options-scout-mx")
    gc = os.environ.get("GOATCOUNTER_CODE")
    links = {"сайт": notify.site_url("ru"), "Actions": f"https://github.com/{repo}/actions",
             "посещения (GoatCounter)": f"https://{gc}.goatcounter.com" if gc else None}
    if admin.write(out, store, subs, owner, links, cfg):
        print("admin page updated")


def main():
    ap = argparse.ArgumentParser(prog="scout")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--date")
    r.add_argument("--provider", default=os.environ.get("SCOUT_PROVIDER", "yfinance"))
    r.add_argument("--window", action="store_true",
                   help="cron guard: evening brief only 15:00-16:30 New York once a day; with --intraday only in its slots")
    r.add_argument("--db", default=str(ROOT / "data" / "scout.db"))
    r.add_argument("--out", default=str(ROOT / "reports"))
    r.add_argument("--config")
    r.add_argument("--notify", action="store_true")
    r.add_argument("--intraday", action="store_true", help="daytime alert run (11:00 and 13:30 New York)")
    r.add_argument("--test", action="store_true", help="run on a throwaway copy of the DB")
    r.add_argument("--preopen", action="store_true", help="morning brief before the open (never recorded)")
    u = sub.add_parser("universe", help="monthly refresh of universe.tickers in config.yaml")
    u.add_argument("--config")
    u.add_argument("--notify", action="store_true")
    bt = sub.add_parser("backtest", help="test the price signals on years of history (needs Yahoo: run in Actions)")
    bt.add_argument("--period", default="7y")
    bt.add_argument("--out", default=str(ROOT / "research" / "backtest"))
    bt.add_argument("--config")
    bt.add_argument("--notify", action="store_true")
    bt.add_argument("--analysts", action="store_true", help="analyst revision momentum instead of the price signals")
    bt.add_argument("--exits", action="store_true", help="exit rules (take-profit, stop, time) on the brief's trend ideas")
    c = sub.add_parser("calendar", help="the week calendar to Telegram (Monday 9:00 Madrid)")
    c.add_argument("--provider", default=os.environ.get("SCOUT_PROVIDER", "yfinance"))
    c.add_argument("--db", default=str(ROOT / "data" / "scout.db"))
    c.add_argument("--config")
    c.add_argument("--window", action="store_true", help="timer guard: Monday 8:30-11:00 Madrid, once a day")
    c.add_argument("--test", action="store_true", help="owner only")
    c.add_argument("--notify", action="store_true")
    po = sub.add_parser("poll", help="read the bot's messages: /start, /stop, /check (every 5 minutes, cron-job.org)")
    po.add_argument("--provider", default=os.environ.get("SCOUT_PROVIDER", "yfinance"))
    po.add_argument("--db", default=str(ROOT / "data" / "scout.db"))
    po.add_argument("--config")
    d = sub.add_parser("demo")
    d.add_argument("--days", type=int, default=40)
    d.add_argument("--end", default=dt.date.today().isoformat())
    d.add_argument("--db", default=str(ROOT / "data" / "demo.db"))
    d.add_argument("--out", default=str(ROOT / "reports" / "demo"))
    d.add_argument("--config")
    a = ap.parse_args()
    cfg = load_cfg(a.config)
    global CHECK_PUBLIC
    CHECK_PUBLIC = bool((cfg.get("telegram") or {}).get("check_public"))

    if a.cmd == "universe":
        from . import universe

        path = Path(a.config) if a.config else ROOT / "config.yaml"
        diff = universe.refresh(path, cfg["universe"]["tickers"])
        text = universe.render(diff)
        print(text)
        if a.notify and (diff["added"] or diff["removed"]):
            notify.telegram(text)  # service message: owner only
        return

    if a.cmd == "calendar":
        from zoneinfo import ZoneInfo

        from . import week

        mad = dt.datetime.now(ZoneInfo("Europe/Madrid"))
        if a.window and not (mad.weekday() == 0 and dt.time(8, 30) <= mad.time() <= dt.time(11, 0)):
            print(f"not Monday morning in Madrid ({mad:%a %H:%M}), skipping")
            return
        store = Store(Path(a.db))
        key = mad.date().isoformat()
        if not a.test and ("WEEK", "calendar") in store.alerted_today(key):
            print("the week calendar was already sent today, skipping")
            return
        ny = dt.datetime.now(ZoneInfo("America/New_York"))
        prov = make_provider(a.provider, ny.date())
        wk = week.build(prov, ny.date(), cfg, print, ny)
        texts = {lang: report.render_week({"week": wk}, lang) for lang in ("ru", "en", "uk")}
        print(texts["ru"])
        if a.notify and texts["ru"]:
            n, _ = deliver(texts, a.test, ROOT / "data" / "subscribers.enc", not POLL(cfg))
            if not a.test:
                store.mark_alerted(key, [("WEEK", "calendar")])
        return

    if a.cmd == "poll":
        poll(a, cfg)
        return

    if a.cmd == "backtest":
        from . import backtest

        prov = make_provider("yfinance", dt.date.today())
        tickers = list(dict.fromkeys(cfg["universe"]["tickers"] + cfg.get("watchlist", [])))
        bars = prov.history_many(tickers + ["SPY", "QQQ", "^GSPC", "^VIX"], 100_000, period=a.period)
        out = Path(a.out) / dt.date.today().isoformat()
        if a.exits:
            backtest.run_exits(bars, out)
            name = "exits.md"
        elif a.analysts:
            acts = {}
            for t in tickers:
                try:
                    acts[t] = prov.analyst_actions(t)
                except Exception as ex:
                    print(f"{t}: analysts: {ex}")
            backtest.run_analysts(bars, acts, out)
            name = "analysts.md"
        else:
            backtest.run(bars, out)
            name = "summary.md"
        print((out / name).read_text(encoding="utf-8"))
        if a.notify:
            notify.telegram(f"🧪 Бэктест готов: {out.relative_to(ROOT)}/{name}")
        return

    if a.cmd == "run":
        from zoneinfo import ZoneInfo

        ny = dt.datetime.now(ZoneInfo("America/New_York"))
        as_of = dt.date.fromisoformat(a.date) if a.date else ny.date()
        from . import calendar

        sess = calendar.session(ny.date())
        if a.window and sess is None:
            print(f"{ny:%Y-%m-%d}: NYSE is closed today (weekend or holiday), skipping")
            return
        if a.window and not (a.intraday or a.preopen):
            if not preclose(ny):
                print(f"outside the last hour of the session ({ny:%H:%M} New York, close {sess[1]:%H:%M}), skipping")
                return
            if (Path(a.out) / f"{as_of}.html").exists():
                print("already ran today, skipping")
                return
        if a.window and a.preopen:
            if not (sess[0] - dt.timedelta(minutes=45) <= ny < sess[0]):
                print(f"outside pre-open window ({ny:%H:%M} New York), skipping")
                return
        if a.window and a.intraday:
            # two cron entries per slot cover summer/winter time; only the one landing here runs
            slots = [(dt.time(10, 55), dt.time(11, 50)), (dt.time(13, 25), dt.time(14, 20))]
            if not any(lo <= ny.time() <= hi for lo, hi in slots) or ny > sess[1]:
                print(f"outside intraday slots ({ny:%H:%M} New York), skipping")
                return
        if not (a.window or a.test or a.intraday or a.preopen) and opening_rush(ny):
            print(f"{ny:%H:%M} New York: the first 30 minutes of the session have wide option spreads and jumpy prices; "
                  "a production brief is not run now. Use mode=test, or run after 10:00 (or before the open).")
            return
        db = a.db
        chains_db = str(Path(a.db).with_name(Path(a.db).stem + "-chains.db"))
        if a.test:
            import shutil
            import tempfile

            tmp = Path(tempfile.mkdtemp())
            for src in (a.db, chains_db):
                if Path(src).exists():
                    shutil.copy(src, tmp / Path(src).name)
            db, chains_db = str(tmp / Path(a.db).name), str(tmp / Path(chains_db).name)
        if a.intraday:
            cfg["output"]["min_score"] = max(cfg["output"]["min_score"], cfg.get("alerts", {}).get("min_score", 55))
        store = Store(db, chains_db)
        record = (not a.test) and preclose(ny)
        brief = pipeline.run(as_of, make_provider(a.provider, as_of), store, cfg, record=record)
        brief["test"] = a.test
        brief["preopen"] = a.preopen
        # Yahoo revises the day's close after the bell and drops option quotes: flag such runs
        brief["off_hours"] = not calendar.in_session(ny) or as_of != ny.date()
        brief["bot"] = bot_username(cfg)
        brief["goatcounter"] = os.environ.get("GOATCOUNTER_CODE")
        subs_path = Path(a.db).with_name("subscribers.enc")
        weekly = as_of.weekday() == 4 and not (a.intraday or a.preopen)
        # only the scheduled evening run marks "brief done today": a manual run must not cancel it
        texts, slim = write_outputs(brief, Path(a.out), dated=a.window and not (a.test or a.intraday or a.preopen), weekly=weekly)
        if a.intraday:
            # alerts don't write the journal any more: remember what was already announced today
            seen = store.alerted_today(brief["as_of"])
            brief["new_ideas"] = [x for x in brief["new_ideas"] if (x["row"]["ticker"], x["kind"]) not in seen]
            if not a.test:
                store.mark_alerted(brief["as_of"], [(x["row"]["ticker"], x["kind"]) for x in brief["new_ideas"]])
            alerts = {lang: report.render_alert(brief, f"{ny:%H:%M}", lang) for lang in ("ru", "en", "uk")}
            print(alerts["ru"] or "intraday: nothing new")
            n, subs = deliver(alerts, a.test, subs_path, not POLL(cfg)) if a.notify else (None, None)
            if not a.test:
                record_run(store, brief, "alert", n, subs, Path(a.out), subs_path, cfg)
            return
        print(texts["ru"])
        n, subs = deliver(texts, a.test, subs_path, not POLL(cfg)) if a.notify else (None, None)
        if not a.test:
            record_run(store, brief, "preopen" if a.preopen else "brief", n, subs, Path(a.out), subs_path, cfg)
        else:   # a test run doesn't log itself, but the owner's page is rebuilt so new lab sections can be checked
            from . import admin, subscribers
            try:
                subs_d = subscribers.load(subs_path, os.environ["TELEGRAM_TOKEN"]) if os.environ.get("TELEGRAM_TOKEN") else None
            except Exception:
                subs_d = None
            admin.write(Path(a.out), store, subs_d, os.environ.get("TELEGRAM_CHAT_ID"), {"сайт": notify.site_url("ru")}, cfg)
    else:
        # synthetic volumes and OI are arbitrary: liquidity filters would only hide demo tickers
        cfg["universe"].update(min_dollar_volume=0, min_option_oi=0)
        if Path(a.db).exists():
            Path(a.db).unlink()
        end = dt.date.fromisoformat(a.end)
        store = Store(a.db)
        days, x = [], end
        while len(days) < a.days:
            if x.weekday() < 5:
                days.append(x)
            x -= dt.timedelta(days=1)
        brief = None
        for day in days[::-1]:
            brief = pipeline.run(day, DemoProvider(day, end=end), store, cfg, log=lambda *_: None)
            print(day, "ideas:", len(brief["options"]), "+", len(brief["stocks"]), "closed:", len(brief["closed_today"]))
        texts, _ = write_outputs(brief, Path(a.out))
        print(texts["ru"])


if __name__ == "__main__":
    main()
