"""Forex Factory's free weekly calendar (JSON): US macro events with impact, forecast and previous.

Yahoo's calendar has the actual numbers but rarely the forecast; Forex Factory has the forecast. The week calendar
takes the event list and forecasts from here and the actual from Yahoo. The feed is unofficial and rate-limited:
one request per week file per run, and the brief falls back to Yahoo alone if it fails.
"""
from __future__ import annotations

import datetime as dt
import re

URLS = {"this": "https://nfs.faireconomy.media/ff_calendar_thisweek.json",
        "next": "https://nfs.faireconomy.media/ff_calendar_nextweek.json"}
_cache: dict = {}


def fetch(which: str, get=None) -> list[dict]:
    if which in _cache:
        return _cache[which]
    if get is None:
        import requests

        def get(url):
            r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0 (Falco Scout)"})
            r.raise_for_status()
            return r.json()
    _cache[which] = get(URLS[which])
    return _cache[which]


def num(s) -> float | None:
    """'198K' -> 198, '0.3%' -> 0.3, '7.46M' -> 7.46, '-1.2B' -> -1.2 (the number as shown, unit kept apart)."""
    if s is None:
        return None
    m = re.match(r"^\s*([<>]?)\s*(-?\d+(?:\.\d+)?)", str(s))
    return float(m.group(2)) if m else None


def unit(s) -> str:
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*([%KMBT])", str(s or ""))
    return m.group(2) if m else ""


def events(start: dt.date, end: dt.date, get=None, log=print) -> list[dict] | None:
    """US events between the dates in the same shape as provider.econ_events, plus "impact", "expected_txt",
    "last_txt". None if the feed could not be read (then the caller uses Yahoo only)."""
    rows = []
    today = dt.date.today()
    which = ["this"] if start <= today + dt.timedelta(days=(6 - today.weekday())) else []
    which += ["next"] if end > today + dt.timedelta(days=(6 - today.weekday())) else []
    try:
        for w in which or ["this"]:
            rows += fetch(w, get) or []
    except Exception as ex:
        log(f"forex factory calendar: {str(ex)[:150]}")
        return None
    out = []
    for r in rows:
        if (r.get("country") or "").upper() != "USD" or (r.get("impact") or "") not in ("High", "Medium", "Low"):
            continue
        try:
            t = dt.datetime.fromisoformat(str(r["date"]))
        except (KeyError, ValueError):
            continue
        if t.tzinfo is None or not (start <= t.astimezone(dt.timezone.utc).date() <= end + dt.timedelta(days=1)):
            continue
        out.append({"time": t.astimezone(dt.timezone.utc).isoformat(), "name": str(r.get("title") or ""), "period": "",
                    "expected": num(r.get("forecast")), "last": num(r.get("previous")), "actual": num(r.get("actual")),
                    "expected_txt": str(r.get("forecast") or ""), "last_txt": str(r.get("previous") or ""),
                    "actual_txt": str(r.get("actual") or ""), "impact": r.get("impact"), "source": "ff"})
    return sorted(out, key=lambda e: e["time"])


def merge(ff: list[dict] | None, yahoo: list[dict], kind_of) -> list[dict]:
    """Forex Factory list (forecasts) with Yahoo's actual number filled in where the same release matches
    (same minute and the same kind of event). Without Forex Factory: Yahoo as before."""
    if not ff:
        return yahoo
    out = []
    for e in ff:
        if e.get("actual") is None:
            k = kind_of(e["name"])[0]
            te = dt.datetime.fromisoformat(e["time"])
            for y in yahoo:
                if y.get("actual") is None or k is None or kind_of(y["name"])[0] != k:
                    continue
                if abs((dt.datetime.fromisoformat(y["time"]) - te).total_seconds()) <= 300:
                    a = y["actual"]
                    # same scale only: Yahoo and Forex Factory sometimes show different units
                    if e.get("expected") is None or abs(a) <= 50 * max(abs(e["expected"]), 1e-9):
                        e = e | {"actual": a, "actual_txt": f"{a:g}" + unit(e["expected_txt"] or e["last_txt"])}
                    break
        out.append(e)
    return out
