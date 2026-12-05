import datetime as dt
import math
import re
from pathlib import Path

from scout import ideas, journal, pipeline, report, signals
from scout.__main__ import load_cfg
from scout.mathx import bs_delta, bs_price, prob_above
from scout.providers import DemoProvider
from scout.storage import Store

CFG = load_cfg(str(Path(__file__).resolve().parent.parent / "config.yaml"))
# keep tests fast and independent of synthetic volumes
CFG["universe"].update(tickers=CFG["universe"]["tickers"][:12], deep_scan=14, min_dollar_volume=0, min_option_oi=0)


def test_black_scholes_parity():
    s, k, t, iv = 100, 105, 0.1, 0.4
    c, p = bs_price("call", s, k, t, iv), bs_price("put", s, k, t, iv)
    assert abs((c - p) - (s - k * math.exp(-0.04 * t))) < 1e-9
    assert 0 < bs_delta("call", s, k, t, iv) < 0.5
    assert abs(prob_above(s, 1e-6, t, iv) - 1) < 1e-6


def test_signals_detect_new_oi_and_unusual():
    as_of = dt.date(2026, 11, 20)
    chain = [
        {"symbol": "X1", "type": "call", "strike": 105, "exp": "2026-11-27", "bid": 1, "ask": 1.1, "last": 1,
         "volume": 3000, "oi": 1000, "iv": 0.4, "delta": 0.3},
        {"symbol": "X2", "type": "put", "strike": 95, "exp": "2026-11-27", "bid": 1, "ask": 1.1, "last": 1,
         "volume": 10, "oi": 1000, "iv": 0.4, "delta": -0.3},
        {"symbol": "X3", "type": "call", "strike": 100, "exp": "2026-11-27", "bid": 2, "ask": 2.1, "last": 2,
         "volume": 10, "oi": 500, "iv": 0.4, "delta": 0.5},
        {"symbol": "X4", "type": "put", "strike": 100, "exp": "2026-11-27", "bid": 2, "ask": 2.1, "last": 2,
         "volume": 10, "oi": 500, "iv": 0.4, "delta": -0.5},
    ]
    prev = {"X1": {"oi": 200, "volume": 900}, "X2": {"oi": 1000, "volume": 5}}
    bars = [{"date": str(i), "open": 100, "high": 101, "low": 99, "close": 100 + i * 0.01, "volume": 1} for i in range(60)]
    m = signals.compute("X", as_of, bars, {"2026-11-27": chain}, prev, [], None, CFG)
    assert m["flow_bias"] > 0.9            # only calls gained OI
    assert m["unusual"][0]["symbol"] == "X1"
    assert m["confirmed"][0]["symbol"] == "X1"
    assert m["pcr_oi"] == 1500 / 1500


def test_option_plan_respects_limits():
    as_of = dt.date(2026, 11, 20)
    prov = DemoProvider(as_of)
    for t in ("AAPL", "NVDA", "W", "COIN"):
        bars = prov.history(t, 200)
        chains = {e: prov.chain(t, e) for e in prov.expirations(t)}
        m = signals.compute(t, as_of, bars, chains, None, [], prov.earnings_date(t), CFG)
        for side in ("bull", "bear"):
            sc = ideas.score(m, CFG) | {"side": side}
            plan, why = ideas.build_option(m, sc, chains, as_of, CFG)
            if plan:
                assert plan["cost_usd"] <= CFG["options"]["max_premium_usd"] + 1e-9
                assert plan["be_to_em"] <= CFG["options"]["max_be_to_em"] + 1e-9
                assert CFG["options"]["dte_min"] <= plan["dte"] <= CFG["options"]["dte_max"]
            else:
                assert why


def test_pipeline_and_journal(tmp_path):
    store = Store(tmp_path / "t.db")
    end = dt.date(2026, 11, 24)
    days = [end - dt.timedelta(days=i) for i in range(30) if (end - dt.timedelta(days=i)).weekday() < 5][::-1]
    brief = None
    for d in days:
        brief = pipeline.run(d, DemoProvider(d, end=end), store, CFG, log=lambda *_: None)
    assert brief["scanner"]
    assert store.closed_recs(), "journal should close some ideas over 20+ sessions"
    st = journal.stats(store.closed_recs())
    assert st["all"]["n"] == len(store.closed_recs())
    page = report.render_html(brief)
    assert page.startswith("<!DOCTYPE html>") and "демо-данные" in page
    assert report.render_text(brief)


def test_yfinance_parsing_with_fake_module(monkeypatch):
    """Yahoo is unreachable in CI sandboxes: check parsing on a fake yfinance."""
    import sys
    import types

    import pandas as pd

    from scout.mathx import bs_price
    from scout.providers import YFinanceProvider

    as_of = dt.date(2026, 11, 20)
    idx = pd.date_range(end="2026-11-23", periods=80, freq="B", tz="America/New_York")
    hist = pd.DataFrame({"Open": 100.0, "High": 101.0, "Low": 99.0, "Close": [100 + i * 0.1 for i in range(80)],
                         "Volume": 1e6}, index=idx)
    s = float(hist[hist.index.date <= as_of]["Close"].iloc[-1])
    t = 7 / 365
    fair = bs_price("call", s, 110, t, 0.45)
    calls = pd.DataFrame([
        {"contractSymbol": "ABC261127C00110000", "strike": 110.0, "lastPrice": fair, "bid": fair - 0.02,
         "ask": fair + 0.02, "volume": float("nan"), "openInterest": 1200.0, "impliedVolatility": 0.00001},
        {"contractSymbol": "ABC261127C00105000", "strike": 105.0, "lastPrice": 1.0, "bid": 0.9, "ask": 1.1,
         "volume": 800.0, "openInterest": float("nan"), "impliedVolatility": 0.5},
    ])
    puts = pd.DataFrame(columns=calls.columns)

    class FakeTicker:
        options = ("2026-11-27",)
        calendar = {"Earnings Date": [dt.date(2026, 11, 2), dt.date(2027, 2, 3)]}

        def __init__(self, sym):
            pass

        def history(self, **kw):
            return hist

        def option_chain(self, exp):
            return types.SimpleNamespace(calls=calls, puts=puts)

    monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(Ticker=FakeTicker))
    p = YFinanceProvider(as_of)
    p.pause = 0
    bars = p.history("ABC")
    assert bars[-1]["date"] == "2026-11-20"            # no look-ahead past as_of
    rows = p.chain("ABC", "2026-11-27")
    junk = next(r for r in rows if r["strike"] == 110)
    assert abs(junk["iv"] - 0.45) < 0.02               # junk IV re-solved from price
    assert junk["volume"] == 0 and 0 < junk["delta"] < 0.5
    assert next(r for r in rows if r["strike"] == 105)["oi"] == 0
    assert p.earnings_date("ABC") == "2027-02-03"


def test_stock_target_is_realistic_and_one_share():
    as_of = dt.date(2026, 11, 24)
    m = {"price": 78.0, "atr14": 9.0, "iv30": 0.9, "hv20": 0.8}
    p = ideas.build_stock(m, {"side": "bear"}, CFG, as_of)
    assert p and "shares" not in p
    assert p["target"] > 50  # ~1 sigma over 10 days, not a 50% crash
    assert abs(p["target_pct"] / p["stop_pct"] - p["rr"]) < 1e-9 and p["rr"] >= 1.5
    assert p["exit_by"] == "2026-12-08"
    assert ideas.build_stock({"price": 100, "atr14": 20, "iv30": 0.2}, {"side": "bull"}, CFG, as_of) is None


def test_telegram_html_and_alert(tmp_path):
    from scout import notify
    store = Store(tmp_path / "t.db")
    end = dt.date(2026, 11, 24)
    days = [end - dt.timedelta(days=i) for i in range(25) if (end - dt.timedelta(days=i)).weekday() < 5][::-1]
    for d in days:
        b = pipeline.run(d, DemoProvider(d, end=end), store, CFG, log=lambda *_: None)
    txt = report.render_text(b, weekly=True)
    assert "<b>" in txt and "Охота за неделю" in txt and "сила" in txt and "рынок:" in txt
    assert txt.count("<b>") == txt.count("</b>") and txt.count("<i>") == txt.count("</i>")
    long = "\n".join(["<b>x</b> " * 20] * 200)
    cut = notify._fit(long)
    assert len(cut) <= notify.LIMIT and cut.count("<b>") == cut.count("</b>")
    alert = report.render_alert(b | {"new_ideas": [], "closed_today": []}, "11:00")
    assert alert is None


def test_high_vol_stock_kept_with_warning():
    as_of = dt.date(2026, 11, 24)
    # IV prices in 70%, the last 20 days moved ~150% a year with a $9.5 daily range:
    # the target follows IV, the stop still respects daily noise (1 ATR), the idea is flagged
    m = {"price": 78.0, "atr14": 9.5, "iv30": 0.7, "hv20": 1.5}
    p = ideas.build_stock(m, {"side": "bear"}, CFG, as_of)
    assert p and p["high_vol"] and p["vol"] == 0.7 and abs(p["stop"] - 87.5) < 1e-9
    assert p["rr"] >= 1.0 and 50 < p["target"] < 78


def test_split_garbage_is_filtered(tmp_path):
    as_of = dt.date(2026, 11, 24)

    class SplitDemo(DemoProvider):
        def chain(self, ticker, exp):
            rows = super().chain(ticker, exp)
            junk = dict(rows[0], symbol=rows[0]["symbol"] + "OLD", strike=rows[0]["strike"] * 40,
                        volume=50_000, oi=10, type="put", bid=900.0, ask=905.0, last=900.0)
            return rows + [junk]

        def recent_split(self, ticker, days=30):
            return ("2026-11-20", 8.0) if ticker == "SNDK" else None

    store = Store(tmp_path / "s.db")
    b = pipeline.run(as_of, SplitDemo(as_of, end=as_of), store, CFG, log=lambda *_: None)
    for r in b["scanner"]:
        assert all(u["strike"] < 5 * r["m"]["price"] for u in r["m"]["unusual"])
    sndk = next(r for r in b["scanner"] if r["ticker"] == "SNDK")
    assert sndk["m"]["split"] and any("Сплит 8:1" in x for x in sndk["s"]["reasons"])


def test_atr_ignores_one_broken_bar():
    bars = [{"open": 100, "high": 101, "low": 99, "close": 100} for _ in range(30)]
    bars[-3] = {"open": 100, "high": 800, "low": 99, "close": 100}  # unadjusted split bar
    assert signals.price_stats(bars)["atr14"] < 3


def test_market_tab_and_page_tabs(tmp_path):
    from scout import market
    as_of = dt.date(2026, 11, 24)
    b = pipeline.run(as_of, DemoProvider(as_of, end=as_of), Store(tmp_path / "m.db"), CFG, log=lambda *_: None)
    mac = b["macro"]
    assert mac["regime"]["label"] and mac["events"] and all(e["imp"] in ("high", "medium") for e in mac["events"])
    assert market.importance("Core PCE Price Index m/m") == "high"
    page = report.render_html(b)
    for t in ('data-t=\'opt\'', 'data-t=\'stk\'', 'data-t=\'mkt\'', 'data-t=\'jr\''):
        assert t in page
    assert page.count('class="srow"') <= 10


def test_universe_filters_and_shortlist(tmp_path):
    import copy
    as_of = dt.date(2026, 11, 24)
    cfg = copy.deepcopy(CFG)
    cfg["universe"].update(min_price=200, deep_scan=6)
    b = pipeline.run(as_of, DemoProvider(as_of, end=as_of), Store(tmp_path / "u.db"), cfg, log=lambda *_: None)
    u = b["universe"]
    assert u["checked"] >= u["passed"] and u["dropped"] > 0
    for r in b["scanner"]:
        if not r.get("watch"):
            assert r["m"]["price"] >= 200
    assert len([r for r in b["scanner"] if not r.get("watch")]) <= 6


def test_universe_refresh_rewrites_config_safely(tmp_path):
    import shutil

    import pytest

    from scout import universe
    cfg_path = tmp_path / "config.yaml"
    shutil.copy(Path(__file__).resolve().parent.parent / "config.yaml", cfg_path)
    current = load_cfg(str(cfg_path))["universe"]["tickers"]
    # fake screener: 300 names; current names rank 151-260 (outside TARGET, inside KEEP_RANK for most)
    fake = [{"symbol": f"N{i:03d}", "quoteType": "EQUITY", "regularMarketPrice": 100, "averageDailyVolume3Month": 10_000_000 - i}
            for i in range(150)]
    fake += [{"symbol": t, "quoteType": "EQUITY", "regularMarketPrice": 100, "averageDailyVolume3Month": 1_000_000 - i}
             for i, t in enumerate(current)]
    fake += [{"symbol": "SPYX", "quoteType": "ETF", "regularMarketPrice": 500, "averageDailyVolume3Month": 9e9}]
    diff = universe.refresh(cfg_path, current, screen=lambda: fake)
    cfg2 = load_cfg(str(cfg_path))
    new = cfg2["universe"]["tickers"]
    assert len(new) == universe.TARGET and "SPYX" not in new
    assert cfg2["watchlist"] and cfg2["options"]["max_premium_usd"] == 100  # rest of the file intact
    assert set(diff["removed"]) == set(current) - set(new)
    kept = [t for t in current if t in new]
    assert kept == current[:len(kept)]  # incumbents inside KEEP_RANK stay
    with pytest.raises(RuntimeError):
        universe.refresh(cfg_path, new, screen=lambda: fake[:10])
    assert load_cfg(str(cfg_path))["universe"]["tickers"] == new


def _brief(tmp_path):
    as_of = dt.date(2026, 11, 24)
    return pipeline.run(as_of, DemoProvider(as_of, end=as_of), Store(tmp_path / "p.db"), CFG, log=lambda *_: None)


def test_page_script_is_valid_js_in_both_languages(tmp_path):
    import re
    import shutil
    import subprocess

    import pytest
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    b = _brief(tmp_path)
    for lang in ("ru", "en"):
        page = report.render_html(b, lang)
        js = re.search(r"<script>(.*?)</script>", page, re.S).group(1)
        f = tmp_path / f"page_{lang}.js"
        f.write_text(js)
        res = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr


def test_english_page_and_texts(tmp_path):
    import re
    b = _brief(tmp_path)
    page = report.render_html(b, "en")
    assert 'lang="en"' in page and "Track record" in page and "t.me/" in page and "?start=en" in page
    visible = re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)[^>]*>.*?</\1>", "", page, flags=re.S))
    assert not re.search(r"[А-Яа-яЁё]{4,}", visible), re.findall(r"[А-Яа-яЁё]{4,}", visible)[:5]
    txt = report.render_text(b, lang="en")
    assert not re.search(r"[А-Яа-яЁё]{4,}", re.sub(r"<[^>]+>", "", txt))
    ru = report.render_html(b, "ru")
    assert "Вижу" not in ru and "сокол видит" not in ru and "?start=ru" in ru


def test_subscribers_sync_and_encryption(tmp_path):
    from scout import subscribers as S
    tok = "123:abc"
    upd = [
        {"update_id": 10, "message": {"chat": {"id": 1, "type": "private"}, "from": {"language_code": "ru"}, "text": "/start"}},
        {"update_id": 11, "message": {"chat": {"id": 2, "type": "private"}, "from": {"language_code": "ru"}, "text": "/start en"}},
        {"update_id": 12, "message": {"chat": {"id": -5, "type": "group"}, "text": "/start"}},
        {"update_id": 13, "message": {"chat": {"id": 3, "type": "private"}, "from": {"language_code": "de"}, "text": "/start"}},
        {"update_id": 14, "message": {"chat": {"id": 3, "type": "private"}, "text": "/stop"}},
    ]
    sent = []
    data = {"offset": 0, "subs": {}}
    S.sync(tok, data, lambda c, t_: sent.append((c, t_)), lambda off: [u for u in upd if u["update_id"] >= off])
    assert {c: v["lang"] for c, v in data["subs"].items()} == {"1": "ru", "2": "en"}
    assert data["offset"] == 15 and len(sent) == 4
    path = tmp_path / "subscribers.enc"
    S.save(path, tok, data)
    assert b"subs" not in path.read_bytes()          # nothing readable in the public repo
    assert S.load(path, tok) == data
    rec = S.recipients(data, "999")
    assert rec == {"1": "ru", "2": "en", "999": "ru"}


def test_same_data_gives_same_brief(tmp_path):
    as_of = dt.date(2026, 11, 24)
    picks = []
    for i in range(2):
        b = pipeline.run(as_of, DemoProvider(as_of, end=as_of), Store(tmp_path / f"d{i}.db"), CFG, log=lambda *_: None)
        picks.append(([r["ticker"] for r in b["options"]], [r["ticker"] for r in b["stocks"]], [r["ticker"] for r in b["scanner"]]))
    assert picks[0] == picks[1]


def test_sector_cap_and_labels(tmp_path):
    import copy
    from scout import sectors
    rows = [{"ticker": t, "sector": sectors.group(t)} for t in ["MRVL", "WDC", "LRCX", "TSM", "AMAT", "GEV", "JPM"]]
    picked = sectors.cap(rows, 2, {})
    assert [r["ticker"] for r in picked] == ["MRVL", "WDC", "LRCX", "GEV", "JPM"]  # TSM, AMAT: third chip name
    cfg = copy.deepcopy(CFG)
    cfg["output"].update(min_score=0, max_per_sector=1)
    as_of = dt.date(2026, 11, 24)
    b = pipeline.run(as_of, DemoProvider(as_of, end=as_of), Store(tmp_path / "s.db"), cfg, log=lambda *_: None)
    secs = [r["sector"] for r in b["options"] + b["stocks"]]
    assert len(secs) == len(set(secs))
    txt = report.render_text(b)
    assert any(sectors.label(s_) in txt for s_ in secs if not s_.startswith("solo"))


def test_admin_page_decrypts_with_webcrypto(tmp_path, monkeypatch):
    import json
    import re
    import shutil
    import subprocess

    import pytest
    from scout import admin
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    store = Store(tmp_path / "a.db")
    store.log_run({"ts": "2026-11-25T15:00:00+00:00", "as_of": "2026-11-25", "mode": "brief", "options": 1, "stocks": 4,
                   "checked": 112, "liquid": 104, "deep": 32, "errors": 0, "delivered": 2, "subscribers": 1,
                   "regime": "Стресс", "vix": 33.8})
    subs = {"subs": {"1": {"lang": "ru", "since": "2026-11-25", "who": "@friend"}, "999": {"lang": "ru", "since": "2026-11-24"}}}
    monkeypatch.setenv("ADMIN_PASSWORD", "correct horse battery staple")
    assert admin.write(tmp_path, store, subs, "999", {"Actions": "https://github.com"})
    page = (tmp_path / "admin" / "index.html").read_text()
    assert "@friend" not in page and "Стресс" not in page          # only ciphertext is published
    data = json.loads(re.search(r"const D=(\{.*?\}), K=", page).group(1))
    js = f"""
const D={json.dumps(data)};const b64=s=>Uint8Array.from(Buffer.from(s,'base64'));
(async()=>{{const enc=new TextEncoder();
const base=await crypto.subtle.importKey('raw',enc.encode(process.argv[2]),'PBKDF2',false,['deriveKey']);
const key=await crypto.subtle.deriveKey({{name:'PBKDF2',salt:b64(D.salt),iterations:D.iter,hash:'SHA-256'}},base,{{name:'AES-GCM',length:256}},false,['decrypt']);
try{{const pt=await crypto.subtle.decrypt({{name:'AES-GCM',iv:b64(D.iv)}},key,b64(D.ct));console.log(new TextDecoder().decode(pt))}}catch(e){{console.log('DENIED')}}}})();"""
    f = tmp_path / "dec.js"
    f.write_text(js)
    ok = subprocess.run([node, str(f), "correct horse battery staple"], capture_output=True, text=True).stdout
    assert "@friend" in ok and "Стресс" in ok and "999" not in ok.split("Подписчики")[1].split("Запуски")[0]
    bad = subprocess.run([node, str(f), "wrong"], capture_output=True, text=True).stdout
    assert "DENIED" in bad


def test_owner_hears_about_new_and_departed_subscribers():
    from scout import subscribers as S
    upd = [{"update_id": 1, "message": {"chat": {"id": 5, "type": "private"}, "from": {"username": "anna"}, "text": "/start"}},
           {"update_id": 2, "message": {"chat": {"id": 999, "type": "private"}, "from": {"username": "me"}, "text": "/start"}},
           {"update_id": 3, "message": {"chat": {"id": 6, "type": "private"}, "from": {"first_name": "Bob"}, "text": "/start en"}},
           {"update_id": 4, "message": {"chat": {"id": 6, "type": "private"}, "from": {"first_name": "Bob"}, "text": "/stop"}}]
    sent = []
    data = {"offset": 0, "subs": {}}
    S.sync("t", data, lambda c, m: sent.append((c, m)), lambda off: upd, owner="999")
    to_owner = [m for c, m in sent if c == "999" and "подписчик" in m.lower()]
    assert len(to_owner) == 1
    assert "@anna" in to_owner[0] and "Bob" in to_owner[0] and "Отписался" in to_owner[0] and "@me" not in to_owner[0]
    assert data["subs"]["5"]["who"] == "@anna"


def test_snap_back_risk_halves_chasing_ideas():
    base = {"trend": -1.0, "flow_bias": 0.0, "unusual_bias": -1.0, "confirmed_bias": 0.0, "price": 120, "sma20": 140,
            "ret5": -0.04, "rsi14": 40, "iv30": 0.6, "hv20": 0.5, "rs20": -0.08, "has_prev": False, "unusual": [],
            "confirmed": [], "iv_rank": None, "iv_hv": 1.1, "iv_hist_n": 3, "earnings_in_window": False}
    calm = ideas.score(dict(base), CFG)
    crash = ideas.score(dict(base, ret5=-0.174, rsi14=24), CFG)        # MRVL-like: -17% in 5 days, RSI 24
    assert not calm["exhausted"] and crash["exhausted"]
    assert abs(crash["stock_score"] - calm["stock_score"] / 2) < 1
    assert any("Риск отскока" in x for x in crash["reasons"]) and "риск отскока" in ideas.tags(base, crash)
    spike_long = ideas.score(dict(base, trend=1.0, unusual_bias=1.0, ret5=0.2, rsi14=78, rs20=0.08), CFG)
    assert not spike_long["exhausted"]  # backtest: stretched longs did as well as other longs, no penalty


def test_options_need_70_and_opening_rush_guard(tmp_path):
    import copy
    from scout.__main__ import opening_rush
    cfg = copy.deepcopy(CFG)
    as_of = dt.date(2026, 11, 24)
    for t_ in cfg["options"]["tiers"]:
        t_["min_score"] = 0
    b = pipeline.run(as_of, DemoProvider(as_of, end=as_of), Store(tmp_path / "o.db"), cfg, log=lambda *_: None)
    tiers = {t_["key"]: t_ for t_ in cfg["options"]["tiers"]}
    assert len({r["ticker"] for r in b["options"]}) == len(b["options"]) <= len(tiers)
    for r in b["options"]:
        t_ = tiers[r["tier"]]
        assert t_.get("min_usd", 0) < r["option"]["cost_usd"] <= t_["max_usd"]
        if t_.get("min_pop"):
            assert r["option"]["pop"] >= t_["min_pop"]
    for r in b["options"] + b.get("rebounds", []):
        assert r["option"]["type"] == "option" and r["option"]["payoff_em"] >= cfg["options"]["min_payoff"]  # buy only
    ny = lambda h, m, d=25: dt.datetime(2026, 11, d, h, m)
    assert opening_rush(ny(9, 30)) and opening_rush(ny(9, 59))
    assert not opening_rush(ny(9, 0)) and not opening_rush(ny(10, 0)) and not opening_rush(ny(9, 45, 28))  # Saturday


def test_only_preclose_ideas_are_recorded(tmp_path):
    import copy
    from scout.__main__ import preclose
    cfg = copy.deepcopy(CFG)
    cfg["output"].update(min_score=0, min_score_options=0)
    as_of = dt.date(2026, 11, 24)
    store = Store(tmp_path / "r.db")
    b = pipeline.run(as_of, DemoProvider(as_of, end=as_of), store, cfg, log=lambda *_: None, record=False)
    assert b["options"] or b["stocks"]
    assert not store.open_recs() and b["recorded"] is False
    b2 = pipeline.run(as_of, DemoProvider(as_of, end=as_of), store, cfg, log=lambda *_: None, record=True)
    assert len(store.open_recs()) == len(b2["options"]) + len(b2["stocks"])
    ny = lambda h, m: dt.datetime(2026, 11, 25, h, m)
    assert preclose(ny(15, 35)) and not preclose(ny(9, 5)) and not preclose(ny(11, 0)) and not preclose(ny(16, 45))
    store.mark_alerted("2026-11-24", [("AAPL", "stock")])
    assert store.alerted_today("2026-11-24") == {("AAPL", "stock")} and not store.alerted_today("2026-11-25")
    b["preopen"] = True
    txt = report.render_text(b)
    assert "утро" in txt and "не записывается" in txt


def test_nyse_calendar_holidays_and_early_closes():
    from scout import calendar
    from scout.__main__ import preclose
    d = lambda day, h, m: dt.datetime(2026, 11, day, h, m)
    assert calendar.session(dt.date(2026, 11, 26)) is None                       # Thanksgiving
    assert not preclose(d(26, 15, 35)) and not calendar.in_session(d(26, 11, 0))
    assert preclose(d(27, 12, 35)) and not preclose(d(27, 15, 35))              # early close at 13:00
    assert preclose(d(25, 15, 35)) and not preclose(d(25, 12, 35))              # normal day
    assert calendar.opening_rush(d(27, 9, 40)) and not calendar.opening_rush(d(26, 9, 40))



def test_rebound_strength_and_section(tmp_path):
    import copy
    assert ideas.rebound_strength({"rsi": 50, "ret5": -0.03, "em_w": 0.05}) == 0
    assert abs(ideas.rebound_strength({"rsi": 15, "ret5": -0.30, "em_w": 0.10}) - 1) < 1e-9
    cfg = copy.deepcopy(CFG)
    cfg["options"]["rebound"]["min_score"] = 0
    as_of = dt.date(2026, 11, 24)
    b = pipeline.run(as_of, DemoProvider(as_of, end=as_of), Store(tmp_path / "rb.db"), cfg, log=lambda *_: None)
    for r in b["rebounds"]:
        assert r["s"]["driver"] == "rebound" and r["tier"] == "rebound"
        assert r["option"]["right"] == ("call" if r["s"]["side"] == "bull" else "put")
    page = report.render_html(b)
    assert page.index("data-t='mkt'") < page.index("data-t='opt'")      # Market is the first tab
    assert "На отскок" in page


def test_market_story_template_and_claude_fallback(tmp_path, monkeypatch):
    from scout import story
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    sm = {"live": True,
          "indices": [{"name": "S&P 500", "yday": -0.005, "today": 0.004}, {"name": "Nasdaq-100", "yday": -0.02, "today": 0.006},
                      {"name": "Dow", "yday": 0.009, "today": 0.003}],
          "sectors_yday": [{"sector": "semis", "chg": -0.027}, {"sector": "fintech", "chg": 0.019}],
          "losers_yday": [{"ticker": "SNDK", "chg": -0.22}], "gainers_yday": [], "sectors_today": [], "losers": [], "gainers": [],
          "other": [], "news": []}
    s = story.build(DemoProvider(dt.date(2026, 11, 25)), dt.date(2026, 11, 25), sm, 28.3, 0.07, [], log=lambda *_: None)
    assert s["source"] == "auto" and "ротац" not in s["ru"] and "деньги уходили" in s["ru"] and "SNDK" in s["ru"]
    assert "развернулся" in s["ru"] and not re.search("[а-яА-Я]", s["en"])
    f = story.facts(DemoProvider(dt.date(2026, 11, 25)), dt.date(2026, 11, 25), sm, 28.3, 0.07, [], log=lambda *_: None)
    assert f["yesterday_indices_pct"]["Nasdaq-100"] == -2.0 and f["yesterday_biggest_moves_pct"][0]["ticker"] == "SNDK"


def test_backtest_runs_on_history_and_has_no_lookahead(tmp_path):
    from scout import backtest
    pv = DemoProvider(dt.date(2026, 11, 20))
    tk = CFG["universe"]["tickers"][:30] + ["SPY", "QQQ", "^GSPC", "^VIX"]
    bars = pv.history_many(tk, 300)
    s = backtest.run(bars, tmp_path, log=lambda *_: None)
    sigs = {r["signal"] for r in s["Сигналы целиком · 5 дн. (опцион 7 к.д.)"]}
    assert "baseline: any stock, long" in sigs and "trend short" in sigs
    assert {r["rule"] for r in s["Стратегии целиком · 5 дн. (опцион 7 к.д.)"]} == {"now", "regime", "trend long only", "rebound only"}
    p = backtest.panel(bars)
    last = sorted(p["date"].unique())[-1]
    # the forward return of the last usable day must end inside the data: no future bars are invented
    all_days = sorted({b["date"] for b in bars["SPY"]})
    assert all_days.index(last) + backtest.HOLD <= len(all_days) - 1
    # signals use only data up to the day: recomputing on a truncated history gives the same trend
    cut = {t: b[:-20] for t, b in bars.items()}
    q = backtest.panel(cut)
    d0 = sorted(q["date"].unique())[-30]
    a = p[p["date"] == d0].set_index("ticker")["trend"]
    b = q[q["date"] == d0].set_index("ticker")["trend"]
    assert (a.loc[b.index] - b).abs().max() < 1e-12


def test_informed_option_measures():
    from scout.signals import informed
    as_of = dt.date(2026, 11, 24)
    exp = "2026-12-24"
    row = lambda typ, k, iv, vol=10, oi=100: {"type": typ, "strike": k, "iv": iv, "volume": vol, "oi": oi, "exp": exp}
    ch = [row("put", 95, 0.40), row("put", 100, 0.33), row("call", 100, 0.30), row("call", 110, 0.28, vol=50), row("put", 110, 0.30)]
    out = informed({exp: ch}, [exp], as_of, 100.0, ch, 10_000)
    assert abs(out["skew"] - 0.10) < 1e-9 and out["cp_iv"] < 0
    assert abs(out["os_ratio"] - 90 / 10_000) < 1e-12 and abs(out["otm_call_share"] - 50 / 90) < 1e-12


def test_panic_drops_bear_ideas_and_two_option_modes(tmp_path, monkeypatch):
    import copy
    from scout import market as mk
    cfg = copy.deepcopy(CFG)
    d = dt.date(2026, 11, 24)
    calm = pipeline.run(d, DemoProvider(d), Store(tmp_path / "a.db"), cfg, log=lambda *_: None, record=False)
    monkeypatch.setattr(mk, "panic_state", lambda *a, **k: {"panic": True, "vix": 31.0, "dd": -0.09, "vix_lim": 25, "dd_lim": -0.07})
    b = pipeline.run(d, DemoProvider(d), Store(tmp_path / "b.db"), cfg, log=lambda *_: None, record=False)
    assert all(r["s"]["side"] == "bull" for r in b["options"] + b["stocks"] + b["rebounds"])
    assert b["panic"]["panic"] and "panic" in calm["panic"]
    for r in calm["options"] + b["options"]:
        lo, hi = cfg["options"]["modes"][r["mode"]]["dte_min"], cfg["options"]["modes"][r["mode"]]["dte_max"]
        assert lo <= r["option"]["dte"] <= hi
    assert all(r["option"]["right"] == "call" for r in calm["rebounds"])   # no fade-the-spike puts
    html = report.render_html(b)
    assert "Режим паники" in html and "Длинные · 2–5 недель" in html
    assert "Режим паники" in report.render_text(b) and "Panic regime" in report.render_text(b, lang="en")
    rec = Store(tmp_path / "c.db")
    pipeline.run(d, DemoProvider(d), rec, cfg, log=lambda *_: None, record=True)
    kinds = {r["kind"] for r in rec.open_recs()}
    assert kinds <= {"option", "option_long", "stock", "rebound", "rebound_long"}


def test_cli_run_end_to_end(tmp_path, monkeypatch):
    """The real entry point the workflow calls: catches errors that unit tests of the pipeline miss."""
    import shutil
    import sys
    from scout import __main__ as cli
    db = tmp_path / "scout.db"
    monkeypatch.setattr(sys, "argv", ["scout", "run", "--provider", "demo", "--date", "2026-11-24",
                                      "--db", str(db), "--out", str(tmp_path / "out"), "--test"])
    cli.main()
    assert (tmp_path / "out" / "index.html").exists() and (tmp_path / "out" / "en" / "index.html").exists()


def test_no_option_expiring_after_earnings(tmp_path):
    from scout import ideas
    d = dt.date(2026, 11, 24)
    oc = CFG["options"]
    assert ideas.crosses_earnings({"earnings": "2026-12-03"}, "2026-12-04", d, oc)
    assert ideas.crosses_earnings({"earnings": "2026-12-04"}, "2026-12-04", d, oc)        # report on expiry day: unsafe
    assert not ideas.crosses_earnings({"earnings": "2026-12-10"}, "2026-12-04", d, oc)
    assert not ideas.crosses_earnings({"earnings": "2026-11-20"}, "2026-12-04", d, oc)    # already reported
    assert not ideas.crosses_earnings({"earnings": None}, "2026-12-04", d, oc)
    # through the pipeline: every proposed option expires before the company's next report
    b = pipeline.run(d, DemoProvider(d), Store(tmp_path / "x.db"), CFG, log=lambda *_: None, record=False)
    for r in b["options"] + b["rebounds"]:
        e = r["m"].get("earnings")
        assert not e or not (d.isoformat() <= e[:10] <= r["option"]["exp"])


def test_weekly_breakdown_by_kind_and_regime():
    from scout import journal
    rec = lambda kind, r, regime: {"kind": kind, "result_r": r, "plan": {"regime": regime}, "ticker": "X",
                                    "exit_date": "2026-12-04"}
    recs = [rec("option", 1.0, "panic"), rec("option", -0.5, "calm"), rec("option_long", 0.4, "calm"), rec("stock", 0.02, "calm")]
    bd = journal.breakdown(recs)
    assert bd["kind"]["option"] == {"n": 2, "win": 1, "avg": 0.25, "usd": 0}
    assert bd["regime"]["panic"]["n"] == 1 and bd["regime"]["calm"]["n"] == 2   # stocks are not in the option regime split
    txt = report.render_weekly({"week_closed": recs, "breakdown": bd}, lang="ru")
    assert "опционы 2–5 нед." in txt and "паника" in txt and "С начала журнала" in txt
    assert "Since the track record began" in report.render_weekly({"week_closed": [], "breakdown": bd}, lang="en")


def test_week_calendar(tmp_path):
    from zoneinfo import ZoneInfo
    from scout import week
    NYZ = ZoneInfo("America/New_York")
    at = lambda y, m, d, h: dt.datetime(y, m, d, h, tzinfo=NYZ)
    assert week.week_range(at(2026, 12, 2, 10)) == (dt.date(2026, 11, 30), dt.date(2026, 12, 4))
    assert week.week_range(at(2026, 12, 4, 17)) == (dt.date(2026, 12, 7), dt.date(2026, 12, 11))   # Friday after the close
    assert week.week_range(at(2026, 12, 5, 9)) == (dt.date(2026, 12, 7), dt.date(2026, 12, 11))    # weekend
    # times: New York first, Madrid in brackets (CET in winter)
    assert week.tm(dt.datetime(2026, 12, 1, 15, 0, tzinfo=dt.timezone.utc)) == ("10:00 ET", "16:00 CET")
    # reading: hotter vs cooler depends on the indicator
    assert "горячее" in week.reading({"name": "CPI m/m", "actual": 0.4, "expected": 0.3})
    assert "холоднее" in week.reading({"name": "Initial Jobless Claims", "actual": 230, "expected": 210})
    assert week.reading({"name": "CPI m/m", "actual": 0.3, "expected": 0.3}) == "в рамках ожиданий"
    assert week.reading({"name": "CPI m/m", "actual": None, "expected": 0.3}) == ""
    # special events from the yaml, multi-day ones show on their first day inside the week
    f = tmp_path / "ev.yaml"
    f.write_text("- {date: 2026-11-27, until: 2026-12-01, ru: Слушания, en: Hearing}\n- {date: 2026-12-20, ru: Позже}\n", encoding="utf-8")
    sp = week.special(dt.date(2026, 11, 30), dt.date(2026, 12, 4), f)
    assert [s["date"] for s in sp] == ["2026-11-30"] and sp[0]["en"] == "Hearing"
    # the whole thing with the demo source: Thanksgiving closed, the day after is an early close
    wk = week.build(DemoProvider(dt.date(2026, 11, 24)), dt.date(2026, 11, 24), CFG, log=lambda *_: None,
                    now_ny=at(2026, 11, 24, 12))
    days = {d["date"]: d for d in wk["days"]}
    assert not days["2026-11-26"]["trading"] and days["2026-11-27"]["early_close"]
    assert all(e["ny"].endswith("ET") and "(" not in e["ny"] for d in wk["days"] for e in d["macro"])
    txt = report.render_week({"week": wk}, "ru")
    assert "Календарь недели · 23.11–27.11" in txt and "биржа закрыта" in txt and "08:30 (14:30)" in txt and "Влияние" in txt
    assert not re.search("[а-яА-Я]", report.render_week({"week": wk}, "en"))


def test_session_started_and_overnight_note():
    from zoneinfo import ZoneInfo
    from scout import market as mk
    NYZ = ZoneInfo("America/New_York")
    d = dt.date(2026, 12, 8)
    assert not mk.session_started(d, dt.datetime(2026, 12, 8, 2, 0, tzinfo=NYZ))     # overnight session: not "today" yet
    assert mk.session_started(d, dt.datetime(2026, 12, 8, 9, 31, tzinfo=NYZ))
    assert mk.session_started(d, dt.datetime(2026, 12, 9, 2, 0, tzinfo=NYZ))         # a past day
    b = {"as_of": "2026-12-08"}
    assert "23/5" in report._overnight(b) and report._overnight({"as_of": "2026-12-04"}) == ""


def test_brief_has_tomorrow_line(tmp_path):
    d = dt.date(2026, 11, 24)
    b = pipeline.run(d, DemoProvider(d), Store(tmp_path / "x.db"), CFG, log=lambda *_: None, record=False)
    txt = report.render_text(b, lang="ru")
    assert "🗓 Завтра (Ср 25.11)" in txt
    assert "Календарь недели" in report.render_html(b)


def test_forex_factory_merge_and_sec_filings():
    from scout import ffcal, sec, week
    feed = [{"title": "Non-Farm Employment Change", "country": "USD", "date": "2026-12-04T08:30:00-05:00", "impact": "High",
             "forecast": "90K", "previous": "165K"},
            {"title": "ADP Non-Farm Employment Change", "country": "USD", "date": "2026-12-02T08:15:00-05:00", "impact": "High",
             "forecast": "80K", "previous": "86K"},
            {"title": "German Factory Orders", "country": "EUR", "date": "2026-12-04T02:00:00-05:00", "impact": "Low"}]
    ff = ffcal.events(dt.date(2026, 11, 30), dt.date(2026, 12, 4), get=lambda url: feed)
    ffcal._cache.clear()
    assert [e["name"] for e in ff] == ["ADP Non-Farm Employment Change", "Non-Farm Employment Change"]
    y = [{"time": "2026-12-04T13:30:00+00:00", "name": "Non-Farm Payrolls", "actual": 120.0, "expected": None, "last": 165.0}]
    m = ffcal.merge(ff, y, week.kind_of)
    nfp = m[1]
    assert nfp["actual"] == 120.0 and week.shown(nfp, "expected") == "90 тыс." and week.shown(nfp, "actual") == "120 тыс."
    assert "горячее" in week.reading(nfp) and week.kind_of(m[0]["name"])[0] == "adp"   # 120K vs 90K expected
    assert ffcal.merge(None, y, week.kind_of) == y   # the feed failed: Yahoo as before
    # SEC: an 8-K with a management change and one with only results
    tick = {"0": {"cik_str": 1045810, "ticker": "NVDA", "title": "NVIDIA"}}
    subs = {"filings": {"recent": {"form": ["8-K", "8-K", "10-Q"], "filingDate": ["2026-11-23", "2026-11-19", "2026-11-19"],
                                   "acceptanceDateTime": ["2026-11-23T16:05:00.000Z"] * 3, "items": ["5.02,9.01", "2.02,9.01", ""],
                                   "accessionNumber": ["0001045810-26-000090", "0001045810-26-000080", "x"],
                                   "primaryDocument": ["a.htm", "b.htm", "c.htm"]}}}
    fs = sec.recent(["NVDA", "ZZZZ"], dt.date(2026, 11, 18), get=lambda url: tick if "company_tickers" in url else subs)
    assert len(fs) == 1 and fs[0]["items"][0][0] == "5.02" and fs[0]["url"].endswith("/000104581026000090/a.htm")
    b = {"as_of": "2026-11-24", "macro": {"filings": fs}, "options": [], "stocks": [], "rebounds": []}
    report._set("ru")
    assert "❗ Уход или назначение руководителей: <a href" in report._tg_filings(b) and "NVDA</a>" in report._tg_filings(b)
    # two 8-Ks of one company: one line, items not repeated; each company on its own line
    dis = [{"ticker": "DIS", "date": "2026-11-24", "url": "u1", "items": [("5.02", "уход или назначение руководителей", "x", True)]},
           {"ticker": "DIS", "date": "2026-11-24", "url": "u2", "items": [("5.02", "уход или назначение руководителей", "x", True),
                                                                          ("8.01", "другое важное событие", "y", False)]},
           {"ticker": "AXP", "date": "2026-11-24", "url": "u3", "items": [("5.02", "уход или назначение руководителей", "x", True)]}]
    tg = report._tg_filings(dict(b, macro={"filings": dis}))
    assert tg.split("\n")[1:] == ["❗ Уход или назначение руководителей: <a href='u1'>DIS</a>, <a href='u3'>AXP</a>",
                                   "Другое важное событие: <a href='u2'>DIS</a>"]


def test_journal_in_dollars():
    from scout import journal
    cfg = {"journal": {"portfolio_usd": 10000, "stock_pct": 10, "option_contracts": 1}}
    st = {"plan": {"type": "stock", "entry": 100.0, "side": "bear"}, "result_r": -0.12, "as_of": "2026-11-25",
          "exit_date": "2026-11-30", "exit_reason": "стоп", "kind": "stock"}
    op = {"plan": {"type": "option", "entry": 1.64}, "result_r": -0.506, "as_of": "2026-11-27", "exit_date": "2026-11-30",
          "exit_reason": "стоп", "kind": "option"}
    assert journal.usd(st, st["result_r"], cfg) == -120.0      # 10% of the $10,000 account

    assert abs(journal.usd(op, op["result_r"], cfg) - (-82.98)) < 0.01   # the real contract: $164 -> about $81
    spy = {"2026-11-25": 600.0, "2026-11-27": 610.0, "2026-11-30": 612.0}
    m = journal.money([st, op], [], spy, cfg, "2026-11-30")
    c = m["closed"]
    assert c["n"] == 2 and c["win"] == 0 and round(c["pnl"], 2) == -202.98
    assert c["stocks"]["n"] == 1 and c["options"]["pnl"] < 0 and c["reasons"] == {"стоп": 2}
    assert round(c["spy"], 2) == round(1000 * (612 / 600 - 1) + 164 * (612 / 610 - 1), 2)
    assert m["portfolio"] == 10000 and m["start"] == "2026-11-25" and round(m["spy_account"], 2) == 200.0
    report._set("ru")
    assert report._usd(-1282.98) == "−$1,283" and report._usd(250) == "+$250"
    assert report._usdp(-522, 10000) == "−$522 (−5.2%)"
    slab = report._money_slab({"portfolio": 10000, "stock_usd": 1000, "money_all": m, "money_30": m})
    assert "$10,000 → $9,797" in slab and "−2.0%" in slab and "$10,000 → $10,200 (+2.0%)" in slab


def test_journal_grouped_tables():
    report._set("ru")
    mk = lambda tk, kind, d, u: {"ticker": tk, "kind": kind, "as_of": "2026-11-20", "exit_date": d, "exit_reason": "стоп",
                                 "exit_price": 1.0, "result_r": -0.5, "usd": u,
                                 "plan": {"type": "stock", "side": "bear", "entry": 100.0} if kind == "stock" else
                                 {"type": "option", "right": "call", "strike": 100.0, "exp": "2026-12-12", "entry": 1.0}}
    closed = [mk(f"T{i}", "stock" if i % 2 else "option", f"2026-11-{10 + i:02d}", -10) for i in range(12)]
    h = report._journal_tables({"portfolio": 10000, "open": [], "closed_all": closed})
    assert "Открытые <i>0</i>" in h and "Закрытые <i>12</i>" in h and "Нет открытых идей." in h
    assert "Акции · 6 шт." in h and "Опционы до 2 нед. · 6 шт." in h and "−$60 (−0.6%)" in h
    assert h.count("class='extra' hidden") == 2 and "Показать все (12)" in h


def test_event_jump_does_not_blow_up_stock_target():
    """NVDA, Dec 2026: two ±30% days in a month made HV20 127% and the target −25%; options priced ~62%."""
    import datetime as dt
    import math
    import yaml
    from scout import ideas, signals
    closes = [100 * (1.003 if i % 2 else 0.997) ** i for i in range(80)]
    closes[-12] = closes[-13] * 0.72          # ousted
    for i in range(-11, 0):
        closes[i] = closes[i - 1] * (1.30 if i == -8 else 0.99)   # reinstated, then drifting down
    bars = [{"close": c, "high": c * 1.01, "low": c * 0.99} for c in closes]
    m = signals.price_stats(bars)
    assert m["hv20"] > 1.0 and m["hv60"] < m["hv20"]
    cfg = yaml.safe_load(open("config.yaml"))
    m["iv30"] = 0.62
    plan = ideas.build_stock(m, {"side": "bear"}, cfg, dt.date(2026, 12, 4))
    assert abs(plan["target_pct"] - 0.62 * math.sqrt(10 / 252)) < 1e-9      # ~12%, not ~25%
    m["iv30"] = None                                                          # no options: 60-day realized
    assert signals.move_vol(m) == m["hv60"]


def test_deep_itm_ignored_in_flow():
    import datetime as dt
    from scout import signals
    as_of = dt.date(2026, 12, 4)
    put230 = {"type": "put", "strike": 230.0, "exp": "2026-12-18", "iv": 0.6}
    atm = {"type": "put", "strike": 137.0, "exp": "2026-12-18", "iv": 0.6}
    assert signals.deep_itm(put230, 137.42, as_of) and not signals.deep_itm(atm, 137.42, as_of)


def test_telegram_retries_and_never_raises(monkeypatch):
    import requests
    from scout import notify
    calls = []

    class Ok:
        ok, status_code = True, 200

    def flaky(*a, **k):
        calls.append(1)
        if len(calls) < 3:
            raise requests.exceptions.ConnectionError("Connection reset by peer")
        return Ok()
    monkeypatch.setattr(requests, "post", flaky)
    assert notify._post("t", "1", "hi", waits=(0, 0, 0)) and len(calls) == 3

    def down(*a, **k):
        raise requests.exceptions.ConnectionError("down")
    monkeypatch.setattr(requests, "post", down)
    assert notify._post("t", "1", "hi", waits=(0, 0)) is False


def test_analysts_summary_and_card_line():
    from scout import analysts
    acts = [{"date": "2026-11-01", "firm": "Old", "action": "down", "to": "Hold", "pt": None, "pt_prior": None},
            {"date": "2026-11-30", "firm": "Jefferies", "action": "main", "to": "Hold", "pt": 168.0, "pt_prior": 199.0},
            {"date": "2026-12-02", "firm": "Mizuho", "action": "main", "to": "Outperform", "pt": 267.0, "pt_prior": 328.0},
            {"date": "2026-12-03", "firm": "Citi", "action": "up", "to": "Buy", "pt": 180.0, "pt_prior": 180.0},
            {"date": "2026-12-03", "firm": "New", "action": "init", "to": "Buy", "pt": 200.0, "pt_prior": None},
            {"date": "2026-12-05", "firm": "Future", "action": "down", "to": "Sell", "pt": 100.0, "pt_prior": 150.0}]
    m = analysts.summary(acts, dt.date(2026, 12, 4))
    assert (m["an_pt_down"], m["an_pt_up"], m["an_up"], m["an_down"]) == (2, 0, 1, 0)   # init, too old and future ignored
    assert m["an_net"] == -1 and m["an_net30"] == -1
    # live: Yahoo consensus, change against the value stored a week ago
    c = analysts.consensus({"an_target": 251.71, "an_rating": 1.9, "an_count": 37}, {"an_target": 262.5, "an_rating": 1.8})
    assert abs(c["an_target_chg"] - (251.71 / 262.5 - 1)) < 1e-12 and abs(c["an_rating_chg"] - 0.1) < 1e-12
    report._set("ru")
    line = report._analysts(dict(c, price=153.22), html=False)
    assert line == "Аналитики: Средняя цель $251.71 — на 64% выше текущей цены · за неделю снизили на 4.1%"
    c = analysts.consensus({"an_target": 251.71, "an_rating": 1.9, "an_count": 37, "an_buy": 27, "an_hold": 8, "an_sell": 2}, None)
    line = report._analysts(dict(c, price=153.22), html=False)
    assert line == "Аналитики (37): 27 покупать · 8 держать · 2 продавать · Средняя цель $251.71 — на 64% выше текущей цены"
    h = report._analysts(dict(c, price=153.22))
    assert "class='anbar'" in h and "width:73.0%" in h and "width:5.4%" in h
    assert analysts.consensus(None, None)["an_target"] is None and report._analysts({}) == ""


def test_regime_backfill(tmp_path):
    store = Store(tmp_path / "r.db")
    store.add_rec("2026-11-02", "AAPL", "option", "bull", 60, "trend", {"type": "option", "entry": 1.0, "exp": "2026-11-20"})
    store.add_rec("2026-11-02", "MSFT", "stock", "bull", 60, "trend", {"type": "stock", "entry": 100.0})
    pipeline.backfill_regime(store, DemoProvider(dt.date(2026, 11, 20)), CFG, log=lambda *_: None)
    recs = {r["ticker"]: r for r in store.open_recs()}
    assert recs["AAPL"]["plan"]["regime"] in ("panic", "calm") and "regime" not in recs["MSFT"]["plan"]


def test_analyst_backtest_has_no_lookahead(tmp_path):
    from scout import backtest
    pv = DemoProvider(dt.date(2026, 11, 20))
    tk = CFG["universe"]["tickers"][:12] + ["SPY", "QQQ", "^GSPC", "^VIX"]
    bars = pv.history_many(tk, 300)
    p = backtest.panel(bars)
    days = sorted(p["date"].unique())
    d = days[100]
    t0 = tk[0]
    acts = {t0: [{"date": d, "firm": "X", "action": "down", "pt": 90.0, "pt_prior": 100.0}]}   # -2 on day d
    an = backtest.analyst_series(p, acts)
    s = p.assign(an=an)[p["ticker"] == t0].set_index("date")["an"]
    assert s[d] == 0 and s[days[101]] == -2 and s[days[105]] == -2 and s[days[106]] == 0   # known only after day d
    out = backtest.run_analysts(bars, acts, tmp_path, log=lambda *_: None, holds=(5,))
    sigs = {r["signal"] for r in out["Сигналы · 5 дн. (опцион 7 к.д.)"]}
    assert "analysts cut (net <= -2), short" in sigs and (tmp_path / "analysts.md").exists()


def test_check_command(tmp_path):
    from scout import check, subscribers
    assert check.parse("/check fslr") == "FSLR" and check.parse("/check $brk.b") == "BRK.B" and check.parse("/check") is None
    assert check.parse("/check 123") is None
    assert check.ticker_of("fslr") == "FSLR" and check.ticker_of("$nvda") == "NVDA" and check.ticker_of("/check amd") == "AMD"
    assert check.ticker_of("привет") is None and check.ticker_of("what is up") is None and check.ticker_of(check.BUTTON) is None
    data = {}
    assert all(check.allowed(data, "7", "1", "2026-12-07") for _ in range(5)) and not check.allowed(data, "7", "1", "2026-12-07")
    assert check.allowed(data, "7", "1", "2026-12-08") and check.allowed(data, "1", "1", "2026-12-07")   # new day; owner unlimited
    store = Store(tmp_path / "c.db")
    d = dt.date(2026, 11, 20)
    pv = DemoProvider(d)
    txt = check.answer("/check " + CFG["universe"]["tickers"][0], pv, store, CFG, d)
    assert txt.startswith("🔎 <b>") and "Направление:" in txt and "не инвестиционный совет" in txt
    assert "не нашёл" in check.render("ZZZZ", None, store, CFG, d)
    # the poll hands every other command over; /start still subscribes
    sent, other = [], []
    ups = [{"update_id": 5, "message": {"chat": {"id": 1, "type": "private"}, "text": "/check NVDA", "from": {}}},
           {"update_id": 6, "message": {"chat": {"id": 2, "type": "private"}, "text": "/start", "from": {}}},
           {"update_id": 7, "message": {"chat": {"id": 1, "type": "private"}, "text": "fslr", "from": {}}}]
    data = {"offset": 0, "subs": {}}
    subscribers.sync("t", data, lambda c, x, *_: sent.append(c), lambda off: ups, "1", other)
    assert other == [("1", "/check NVDA", {}), ("1", "fslr", {})] and "2" in data["subs"] and data["offset"] == 8


def test_entry_guard_and_stale():
    p = {"type": "option", "right": "call", "entry": 1.0, "underlying": 150.0, "em_pct": 0.06}
    g = ideas.guard(p)
    assert g == {"entry_max": 1.1, "lo": 147.0, "hi": 153.0}
    assert ideas.stale(p, 151.0, 1.05) is None
    assert ideas.stale(p, 154.0, 1.05)["why"] == "ahead" and ideas.stale(p, 146.0, 0.8)["why"] == "against"
    assert ideas.stale(p, 151.0, 1.2)["why"] == "price"
    put = dict(p, right="put")
    assert ideas.stale(put, 154.0)["why"] == "against" and ideas.stale(put, 146.0)["why"] == "ahead"
    st = {"type": "stock", "side": "bear", "entry": 100.0, "target_pct": 0.09}
    assert ideas.guard(st) == {"entry_max": None, "lo": 97.0, "hi": 103.0} and ideas.stale(st, 96.0)["why"] == "ahead"
    report._set("ru")
    assert report._guard_line(p) == "Входить не дороже $1.10 · идея актуальна, пока акция $147.00–153.00"
    assert "Не догонять: акция уже $154.00" in report._stale_note(ideas.stale(p, 154.0), p)
    assert report._pub("2026-12-04T16:02+00:00", "2026-12-04") == "опубликовано 17:02 CET (11:02 NY)"
    assert report._pub("2026-07-01T15:02+00:00", "2026-07-02").startswith("опубликовано 01.07 17:02 CEST")


def test_postmortem_lines():
    from scout import journal
    closes = {"2026-11-25": 100.0, "2026-11-26": 104.0, "2026-11-27": 109.0}
    spy = {"2026-11-25": 600.0, "2026-11-26": 606.0, "2026-11-27": 618.0}
    short = {"ticker": "MRVL", "as_of": "2026-11-25", "exit_date": "2026-11-27", "side": "bear", "result_r": -0.14,
             "exit_reason": "стоп", "usd": -140.0, "plan": {"type": "stock"}}
    pm = journal.postmortem(short, closes, spy)
    assert abs(pm["stock"] - 0.09) < 1e-9 and abs(pm["spy"] - 0.03) < 1e-9 and pm["why"] == "own_against"
    call = {"ticker": "UPS", "as_of": "2026-11-25", "exit_date": "2026-11-27", "side": "bull", "result_r": 1.0,
            "exit_reason": "тейк", "usd": 250.0, "plan": {"type": "option", "right": "call"}}
    assert journal.postmortem(call, closes, spy)["why"] == "own"
    flat = dict(call, result_r=-0.6, usd=-60.0, exit_reason="экспирация")
    assert journal.postmortem(flat, {"2026-11-25": 100.0, "2026-11-27": 100.5}, spy)["why"] == "flat"
    report._set("ru")
    wk = [dict(short, pm=pm), dict(call, pm=journal.postmortem(call, closes, spy))]
    txt = report._postmortems(wk)
    assert "✅ UPS +$250" in txt and "акция +9.0% при рынке +3.0%: собственное движение акции, не рынка" in txt
    assert "❌ MRVL −$140 · стоп · акция +9.0% при рынке +3.0%: акция сама пошла против идеи" in txt
    many = report._postmortems([dict(call, ticker=f"T{i}", usd=float(i), pm=wk[1]["pm"]) for i in range(10)])
    assert "3 лучшие и 3 худшие" in many and many.count("\n") == 7


def test_ukrainian_telegram_has_no_russian(tmp_path):
    from scout import subscribers, uk
    store = Store(tmp_path / "u.db")
    end = dt.date(2026, 11, 27)
    days = [end - dt.timedelta(days=i) for i in range(30) if (end - dt.timedelta(days=i)).weekday() < 5][::-1]
    b = None
    for d in days:
        b = pipeline.run(d, DemoProvider(d, end=end), store, CFG, log=lambda *_: None)
    b = dict(b, panic={"panic": True, "vix": 27.0, "dd": -0.08}, dropped_bear=["A", "B", "C", "D", "E", "F"], test=True)
    report.MISSING.clear()
    texts = [report.render_text(b, weekly=True, lang="uk"),
             report.render_alert(dict(b, new_ideas=[{"kind": "option", "row": r, "score": 70} for r in b["options"]][:2]), "11:00", "uk") or "",
             report.render_week({"week": {"mon": "2026-12-07", "fri": "2026-12-11", "days": [
                 {"date": "2026-12-10", "trading": True, "early_close": False, "special": [],
                  "macro": [{"name": "CPI y/y", "name_ru": "CPI инфляция г/г", "imp": "high", "ny": "08:30 ET", "mad": "14:30 CET",
                             "kind": "cpi", "last": 3.7, "expected": 3.6, "actual": None}],
                  "earnings": {"AMC": [{"ticker": "COST", "sector": "consumer", "ours": True}]}, "also": []}]}}, "uk") or ""]
    assert not report.MISSING, report.MISSING
    for x in texts:
        assert not uk.RUSSIAN_ONLY.search(x), uk.RUSSIAN_ONLY.findall(x)[:5]
    assert "Підсумки" in texts[0] or "Цілей" in texts[0] or "ОПЦІОНИ" in texts[0]
    report._set("ru")
    # language at /start: Ukrainian Telegram -> uk, explicit choice wins, the owner's own choice is kept
    assert subscribers._lang("/start", {"language_code": "uk"}) == "uk"
    assert subscribers._lang("/start ru", {"language_code": "uk"}) == "ru" and subscribers._lang("/start ua", {}) == "uk"
    assert subscribers._lang("/start", {"language_code": "ru"}) == "ru" and subscribers._lang("/start", {"language_code": "es"}) == "en"
    assert subscribers.recipients({"subs": {"1": {"lang": "uk"}}}, "1") == {"1": "uk"}
    assert subscribers.recipients({"subs": {}}, "1") == {"1": "ru"}


def test_spread_note_and_drawdown():
    from scout import journal
    assert ideas.spread_note({"type": "option", "bid": 1.0, "entry": 1.2})["mid"] == 1.1
    assert ideas.spread_note({"type": "option", "bid": 1.0, "entry": 1.04}) is None and ideas.spread_note({"type": "stock"}) is None
    report._set("ru")
    assert "Спред $0.20 = 18% цены" in report._spread_line({"type": "option", "bid": 1.0, "entry": 1.2})
    cfg = {"journal": {"portfolio_usd": 10000, "stock_pct": 10}}
    st = lambda d0, d1, r: {"as_of": d0, "exit_date": d1, "result_r": r, "plan": {"type": "stock"}, "side": "bull"}
    closed = [st("2026-11-02", "2026-11-05", 0.10), st("2026-11-03", "2026-11-09", -0.15), st("2026-11-04", "2026-11-10", -0.05),
              st("2026-11-05", "2026-11-12", 0.30)]
    c = journal.money(closed, [], {}, cfg, "2026-11-12")["closed"]
    assert round(c["max_dd"], 2) == -200.0 and c["avg_days"] == 5.5   # +100, −150, −50: from the +100 peak down to −100


def test_lab_records_and_closes_like_the_journal(tmp_path):
    from scout import admin, lab
    store = Store(tmp_path / "l.db")
    d = dt.date(2026, 11, 20)
    row = {"ticker": "XYZ", "market": False, "m": {"iv_hv": 0.6, "short_float": 0.2, "days_to_cover": 4, "flow_bias": 0.3},
           "s": {"side": "bull", "stock_score": 55, "driver": "trend"}, "option_score": 45,
           "option": {"type": "option", "symbol": "XYZ1", "right": "call", "strike": 100.0, "exp": "2026-12-04", "entry": 2.0,
                      "target": 4.0, "stop": 1.0, "exit_by": "2026-12-04", "underlying": 100.0, "em_pct": 0.05},
           "stock": {"type": "stock", "side": "bull", "entry": 100.0, "target": 110.0, "stop": 95.0, "exit_by": "2026-12-04", "target_pct": 0.1}}
    assert lab.record(store, [row], d.isoformat(), False, "2026-11-20T20:35+00:00") == 2
    assert lab.record(store, [row], d.isoformat(), False, "x") == 0                     # one open idea per strategy and ticker
    assert lab.record(store, [dict(row, s=dict(row["s"], side="bear"))], d.isoformat(), True, "x") == 0   # panic: no bears
    bars = {"XYZ": {"date": "2026-11-23", "open": 100, "high": 111, "low": 99, "close": 110}}
    lab.evaluate(store, dt.date(2026, 11, 23), bars, {"XYZ": {"XYZ1": {"bid": 4.1, "ask": 4.3, "last": 4.2}}})
    sm = lab.summary(store, CFG)
    assert sm["squeeze"]["n"] == 1 and sm["squeeze"]["win"] == 1 and sm["cheap_vol"]["n"] == 1
    assert store.open_recs() == [] and store.closed_recs() == []                         # the real journal is untouched
    html = admin.body(store, {"subs": {}}, "1", {}, CFG)
    assert "Лаборатория" in html and "Сжатие шортов" in html and "Исследования" in html
    assert "<table>" in admin.md_html("# T\nтекст\n| a | b |\n|---|---|\n| 1 | x |\n")


def test_exit_rules_backtest(tmp_path):
    from scout import backtest
    pv = DemoProvider(dt.date(2026, 11, 20))
    tk = CFG["universe"]["tickers"][:15] + ["SPY", "QQQ", "^GSPC", "^VIX"]
    bars = pv.history_many(tk, 300)
    sec = backtest.run_exits(bars, tmp_path, log=lambda *_: None)
    st = sec["акции: все годы"]
    assert len(st) == len(backtest.STOCK_RULES) and (st["сделок"] > 0).all()
    op = sec["опционы: все годы"]
    assert len(op) == len(backtest.OPTION_RULES) and op["средний %"].notna().all()
    assert (tmp_path / "exits.md").exists()
    # a put loses when the stock rises; values are sane
    assert backtest.bs_put(110, 100, 0.05, 0.3) < backtest.bs_put(90, 100, 0.05, 0.3)


def test_exit_rule_changes(tmp_path):
    from scout import journal
    # longs: 1.5 expected moves, the same stop (0.5 move), 20 trading days; shorts unchanged
    m = {"price": 100.0, "atr14": 1.0, "iv30": 0.3}
    lo = ideas.build_stock(m, {"side": "bull"}, CFG, dt.date(2026, 12, 7))
    sh = ideas.build_stock(m, {"side": "bear"}, CFG, dt.date(2026, 12, 7))
    mv = 100 * 0.3 * (10 / 252) ** 0.5
    assert abs(lo["target"] - (100 + 1.5 * mv)) < 1e-9 and abs(lo["stop"] - (100 - 0.5 * mv)) < 1e-9 and lo["max_hold_days"] == 20
    assert abs(sh["target"] - (100 - mv)) < 1e-9 and sh["max_hold_days"] == 10
    # options: no stop, sold after 10 trading days or the day before expiry
    assert ideas.time_exit(dt.date(2026, 12, 7), "2027-01-15", CFG["options"]) == "2026-12-21"
    assert ideas.time_exit(dt.date(2026, 12, 7), "2026-12-11", CFG["options"]) == "2026-12-10"
    store = Store(tmp_path / "x.db")
    plan = {"type": "option", "symbol": "S1", "right": "call", "strike": 100.0, "exp": "2027-01-15", "entry": 2.0,
            "target": 4.0, "stop": None, "time_exit": "2026-12-21"}
    store.add_rec("2026-12-07", "ABC", "option_long", "bull", 60, "trend", plan)
    bar = {"ABC": {"close": 95.0, "high": 96.0, "low": 94.0}}
    assert journal.evaluate(store, dt.date(2026, 12, 9), bar, {"ABC": {"S1": {"bid": 0.5, "ask": 0.6, "last": 0.55}}}) == []  # −72%: held
    out = journal.evaluate(store, dt.date(2026, 12, 21), bar, {"ABC": {"S1": {"bid": 0.9, "ask": 1.0, "last": 0.95}}})
    assert out and out[0]["exit_reason"] == "выход по времени"


def test_gateway_updates_and_ack(monkeypatch):
    """Webhook mode: updates come from the Cloudflare gateway with the derived Bearer secret, old ones filtered."""
    import requests
    from scout import subscribers

    calls = []

    class R:
        def __init__(self, data): self.data = data
        def raise_for_status(self): pass
        def json(self): return self.data

    def fake_get(url, params=None, headers=None, timeout=None):
        calls.append((url, params, headers))
        return R({"ok": True, "result": [{"update_id": 5, "message": {}}, {"update_id": 9, "message": {}}]})

    monkeypatch.setattr(requests, "get", fake_get)
    get_updates, _ = subscribers.telegram_api("TOKEN", "https://bot.example/")
    got = get_updates(6)
    assert [u["update_id"] for u in got] == [9]
    url, params, headers = calls[-1]
    assert url == "https://bot.example/pending" and params == {"ack": 6}
    assert headers["Authorization"] == "Bearer " + subscribers.poll_secret("TOKEN")
    assert len(subscribers.poll_secret("TOKEN")) == 64
    subscribers.ack("TOKEN", "https://bot.example", 10)
    assert calls[-1][1] == {"ack": 10}
    n = len(calls)
    subscribers.ack("TOKEN", None, 10)   # getUpdates mode: nothing to ack
    assert len(calls) == n
