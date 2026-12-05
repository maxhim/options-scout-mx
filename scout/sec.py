"""Company disclosures from SEC EDGAR: recent 8-K filings of the companies on our list.

An 8-K is the official notice of a material event: a CEO leaving or returning, a big deal, a cyber incident,
restated accounts. Free, no key; the SEC asks for a User-Agent with a contact and at most 10 requests a second.
Quarterly results (item 2.02) are skipped: the earnings calendar covers them.
"""
from __future__ import annotations

import datetime as dt
import os
import time

UA = os.environ.get("SEC_USER_AGENT") or "StrikePick maxhim@users.noreply.github.com"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"

# item -> (RU, EN, important)
ITEMS = {
    "1.01": ("крупный договор", "material agreement", False),
    "1.02": ("расторжение крупного договора", "material agreement terminated", False),
    "1.03": ("банкротство", "bankruptcy", True),
    "1.05": ("кибератака", "cybersecurity incident", True),
    "2.01": ("сделка с активами завершена", "acquisition or sale completed", False),
    "2.03": ("новый крупный долг", "new material debt", False),
    "2.04": ("ускоренное погашение долга", "debt acceleration", True),
    "2.05": ("реструктуризация", "restructuring costs", False),
    "2.06": ("обесценение активов", "impairment", False),
    "3.01": ("риск делистинга", "delisting notice", True),
    "4.01": ("смена аудитора", "auditor change", False),
    "4.02": ("отчётность признана недостоверной", "prior financials unreliable", True),
    "5.01": ("смена контроля", "change in control", True),
    "5.02": ("уход или назначение руководителей", "executive or director change", True),
    "8.01": ("другое важное событие", "other material event", False),
}


def _getter():
    import requests

    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Encoding": "gzip, deflate", "Accept": "application/json"})

    def get(url):
        r = s.get(url, timeout=20)
        r.raise_for_status()
        time.sleep(0.12)   # stay well under the SEC's 10 requests a second
        return r.json()
    return get


def recent(tickers: list[str], since: dt.date, get=None, log=print) -> list[dict]:
    """8-K filings filed on or after `since`: [{"ticker", "date", "time", "items": [(code, ru, en, important)], "url"}],
    newest first. Errors are logged and skipped: disclosures must never break the brief."""
    get = get or _getter()
    try:
        cmap = {v["ticker"].upper(): int(v["cik_str"]) for v in get(TICKERS_URL).values()}
    except Exception as ex:
        log(f"sec: ticker map: {str(ex)[:150]}")
        try:   # diagnostics: is data.sec.gov reachable at all from here?
            get(SUBMISSIONS_URL.format(cik=1045810))
            log("sec: data.sec.gov reachable, only the ticker map failed")
        except Exception as ex2:
            log(f"sec: data.sec.gov: {str(ex2)[:150]}")
        return None
    out = []
    for t in tickers:
        cik = cmap.get(t.upper().replace(".", "-")) or cmap.get(t.upper())
        if not cik:
            continue
        try:
            rec = (get(SUBMISSIONS_URL.format(cik=cik)).get("filings") or {}).get("recent") or {}
        except Exception as ex:
            log(f"sec: {t}: {str(ex)[:120]}")
            continue
        for i, form in enumerate(rec.get("form") or []):
            if form not in ("8-K", "8-K/A"):
                continue
            day = rec["filingDate"][i]
            if day < since.isoformat():
                break   # newest first
            codes = [c.strip() for c in str((rec.get("items") or [""] * (i + 1))[i] or "").split(",") if c.strip()]
            items = [(c, *ITEMS[c]) for c in codes if c in ITEMS]
            if not items:
                continue
            acc = rec["accessionNumber"][i]
            doc = rec["primaryDocument"][i]
            out.append({"ticker": t, "date": day, "time": (rec.get("acceptanceDateTime") or [""] * (i + 1))[i],
                        "form": form, "items": items,
                        "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}"})
    return sorted(out, key=lambda x: (x["date"], x["time"]), reverse=True)
