"""Week calendar: macro releases, earnings and special events, Monday to Friday, with a short note on
how each kind of event tends to move the market.

Sources: Yahoo economic calendar (macro), Yahoo earnings calendar (companies of $10B+ and our list),
events.yaml at the repo root (special events no feed has: hearings, unscheduled speeches, OPEC, tariff dates).
Times: New York first, Madrid in brackets (CET in winter, CEST in summer).
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from . import calendar as nyse
from . import ffcal, sectors
from .market import importance

NY, MAD = ZoneInfo("America/New_York"), ZoneInfo("Europe/Madrid")
ROOT = Path(__file__).resolve().parent.parent
EVENTS_FILE = ROOT / "events.yaml"

# kind -> (name patterns, what higher-than-expected means, RU note, EN note)
# hot: True = a higher number means a hotter economy or inflation; False = a higher number means a cooler one;
# None = no "vs expected" reading (decisions, speeches, minutes).
KINDS = [
    ("cpi", ("cpi", "consumer price"), True,
     "Инфляция потребительских цен — главный ориентир ФРС. Выше ожиданий → снижение ставки откладывается, давит на акции, сильнее на техи; ниже → поддержка рынку.",
     "Consumer inflation, the Fed's main gauge. Hotter → rate cuts get pushed back, stocks and especially tech suffer; cooler → supports the market."),
    ("pce", ("pce",), True,
     "Любимый показатель инфляции ФРС. Горячее ожиданий → доходности вверх, давление на акции; холоднее → поддержка.",
     "The Fed's preferred inflation gauge. Hotter → yields up, pressure on stocks; cooler → support."),
    ("ppi", ("ppi", "producer price"), True,
     "Инфляция производителей, опережает CPI. Выше ожиданий → страх, что цены для потребителей тоже вырастут.",
     "Producer inflation, leads CPI. Hotter → fear that consumer prices follow."),
    ("nfp", ("nonfarm payroll", "non farm payroll", "non-farm payroll", "non-farm employment", "nfp"), True,
     "Число новых рабочих мест — самый сильный ежемесячный отчёт. Сильнее ожиданий → ставки дольше высокие; слабее → ставки на снижение ставки ФРС, но и страх рецессии.",
     "New jobs, the biggest monthly release. Stronger → rates stay high longer; weaker → bets on Fed cuts, but also recession fears."),
    ("unemp", ("unemployment rate",), False,
     "Безработица. Рост → рынок труда остывает: ФРС может снижать ставку, но это и сигнал замедления.",
     "Unemployment. A rise → the labor market cools: the Fed may cut, but it also signals a slowdown."),
    ("wages", ("average hourly earnings", "hourly earnings"), True,
     "Рост зарплат — источник будущей инфляции. Выше ожиданий → давление на ставки и акции.",
     "Wage growth feeds future inflation. Hotter → pressure on rates and stocks."),
    ("adp", ("adp",), True,
     "Частная оценка занятости за два дня до NFP. Рынок реагирует слабее, но задаёт ожидания на пятницу.",
     "Private payrolls two days before NFP. A smaller reaction, but it sets expectations for Friday."),
    ("claims", ("jobless claims", "initial claims", "continuing claims", "jobless clm", "unemployment claims"), False,
     "Еженедельные заявки на пособие по безработице. Рост → рынок труда слабеет; резкий скачок пугает рынок.",
     "Weekly jobless claims. A rise → the labor market weakens; a sharp jump scares the market."),
    ("jolts", ("jolts",), True,
     "Открытые вакансии. Много вакансий → рынок труда горячий, зарплаты и инфляция дольше высокие.",
     "Job openings. Many openings → a hot labor market, wages and inflation stay high longer."),
    ("ism_m", ("ism manufacturing", "ism manuf", "ism mfg"), True,
     "Деловая активность заводов (выше 50 — рост). Сильнее ожиданий → экономика крепкая, но ставки дольше высокие; слабее → ставки на снижение ставки ФРС.",
     "Factory activity (above 50 = growth). Stronger → a solid economy but rates stay high; weaker → bets on Fed cuts."),
    ("ism_s", ("ism services", "ism non-manufacturing", "ism n-mfg"), True,
     "Активность сферы услуг — большая часть экономики США. Сильнее → крепкая экономика и устойчивая инфляция услуг.",
     "Services activity, most of the US economy. Stronger → a solid economy and sticky services inflation."),
    ("pmi", ("pmi",), True,
     "Индекс деловой активности (выше 50 — рост). Обычно умеренная реакция, важен как подтверждение тренда.",
     "Business activity index (above 50 = growth). Usually a modest reaction, matters as trend confirmation."),
    ("gdp", ("gdp",), True,
     "Рост экономики за квартал. Сильно выше или ниже ожиданий меняет взгляд на рецессию и ставки.",
     "Quarterly economic growth. A big miss or beat changes the view on recession and rates."),
    ("retail", ("retail sales",), True,
     "Расходы потребителей — две трети экономики. Сильнее → хорошо для ритейла, но поддерживает высокие ставки.",
     "Consumer spending, two thirds of the economy. Stronger → good for retail, but keeps rates high."),
    ("sentiment", ("consumer sentiment", "consumer confidence", "michigan", "uom"), True,
     "Настроение потребителей и их ожидания инфляции. Важна часть про инфляционные ожидания.",
     "Consumer mood and inflation expectations; the inflation-expectations part matters most."),
    ("fed_rate", ("interest rate decision", "fed funds", "federal funds", "fomc statement", "fomc press", "fed interest rate"), None,
     "Решение ФРС по ставке. Важнее самого решения — тон заявления и прогнозы: рынок может сильно двигаться в обе стороны.",
     "The Fed's rate decision. The tone and projections matter more than the decision; big moves either way."),
    ("fed_minutes", ("fomc minutes", "meeting minutes"), None,
     "Протокол прошлого заседания ФРС: подробности о споре внутри ФРС, обычно умеренная реакция.",
     "Minutes of the last Fed meeting: details of the internal debate, usually a modest reaction."),
    ("fed_speak", ("powell", "fed chair", "fed member", "fomc member", "speaks"), None,
     "Выступление представителя ФРС: намёки на будущие ставки могут двигать рынок, особенно речь главы ФРС.",
     "A Fed official speaking: hints about future rates can move the market, especially from the Chair."),
    ("durable", ("durable goods", "durables"), True,
     "Заказы на товары длительного пользования — индикатор инвестиций бизнеса. Обычно умеренная реакция.",
     "Durable goods orders, a gauge of business investment. Usually a modest reaction."),
    ("housing", ("housing", "home sales", "building permits", "housing starts"), True,
     "Рынок жилья: чувствителен к ставкам, влияет на строителей и банки; на индекс — слабо.",
     "Housing: rate-sensitive, moves builders and banks; little effect on the index."),
]


# Russian names for the usual Yahoo event titles (first match wins, so specific before general)
RU_NAMES = [
    ("adp", "ADP: занятость в частном секторе"), ("non-farm employment", "NFP: новые рабочие места"),
    ("unemployment claims", "Первичные заявки на пособие"), ("federal funds rate", "Решение ФРС по ставке"),
    ("fomc statement", "Заявление ФРС"), ("fomc press conference", "Пресс-конференция ФРС"),
    ("fomc meeting minutes", "Протокол ФРС"), ("factory orders", "Заказы промышленности"),
    ("core pce", "Базовый PCE"), ("pce", "PCE инфляция"), ("core cpi", "Базовый CPI"), ("cpi", "CPI инфляция"),
    ("core ppi", "Базовый PPI"), ("ppi", "PPI цены производителей"),
    ("nonfarm payroll", "NFP: новые рабочие места"), ("non farm payroll", "NFP: новые рабочие места"),
    ("non-farm payroll", "NFP: новые рабочие места"), ("u mich", "Настроения потребителей (Мичиган)"),
    ("umich", "Настроения потребителей (Мичиган)"),
    ("unemployment rate", "Безработица"), ("average hourly earnings", "Зарплаты в час"),
    ("adp", "ADP: занятость в частном секторе"), ("initial jobless claims", "Первичные заявки на пособие"),
    ("initial jobless clm", "Первичные заявки на пособие"), ("ism n-mfg", "ISM услуги"), ("ism manuf", "ISM производство"),
    ("ism mfg", "ISM производство"), ("durables", "Заказы на товары длит. пользования"),
    ("continuing jobless claims", "Повторные заявки на пособие"), ("jolts", "JOLTS: вакансии"),
    ("ism manufacturing prices", "ISM производство: цены"), ("ism manufacturing", "ISM производство"),
    ("ism services prices", "ISM услуги: цены"), ("ism services", "ISM услуги"), ("ism non-manufacturing", "ISM услуги"),
    ("chicago pmi", "Chicago PMI"), ("manufacturing pmi", "PMI производство (S&P)"), ("services pmi", "PMI услуги (S&P)"),
    ("composite pmi", "PMI композитный (S&P)"), ("gdp", "ВВП"), ("core retail sales", "Розничные продажи без авто"),
    ("retail sales", "Розничные продажи"), ("consumer sentiment", "Настроения потребителей (Мичиган)"),
    ("inflation expectations", "Инфляционные ожидания (Мичиган)"), ("consumer confidence", "Доверие потребителей (CB)"),
    ("interest rate decision", "Решение ФРС по ставке"), ("fomc minutes", "Протокол ФРС"), ("meeting minutes", "Протокол ФРС"),
    ("powell speaks", "Выступление главы ФРС"), ("fed chair", "Выступление главы ФРС"), ("speaks", "Выступление представителя ФРС"),
    ("durable goods", "Заказы на товары длит. пользования"), ("building permits", "Разрешения на строительство"),
    ("housing starts", "Новое жильё"), ("existing home sales", "Продажи жилья на вторичном рынке"),
    ("new home sales", "Продажи новых домов"), ("industrial production", "Промышленное производство"),
    ("trade balance", "Торговый баланс"),
]
SUFFIX = [(" m/m", " м/м"), (" y/y", " г/г"), (" q/q", " кв/кв"), (" mom", " м/м"), (" yoy", " г/г"), (" qoq", " кв/кв"),
          (" index", " индекс"), (" nsa", " индекс"), (" sa", " индекс")]


def ru_name(name: str) -> str:
    n = name.lower()
    base = next((ru for pat, ru in RU_NAMES if pat in n), None)
    if not base:
        return name
    suf = next((r for e, r in SUFFIX if n.endswith(e.strip()) or e in n), "")
    return base + suf


# one short phrase per kind for the Telegram calendar
SHORT = {
    "cpi": ("горячая инфляция давит на акции, особенно техи", "hot inflation hits stocks, tech most"),
    "pce": ("главная инфляция для ФРС: горячая → давит на акции", "the Fed's inflation gauge: hot → pressure on stocks"),
    "ppi": ("цены производителей, намёк на будущий CPI", "producer prices, a hint at the next CPI"),
    "nfp": ("сильный → ставки дольше высокие, слабый → ставки на снижение ставки", "strong → rates stay high, weak → cut bets"),
    "unemp": ("рост → рынок труда остывает", "a rise → the labor market cools"),
    "wages": ("рост зарплат → инфляция", "wage growth → inflation"),
    "adp": ("разминка перед NFP", "a warm-up for NFP"),
    "claims": ("резкий рост пугает рынок", "a jump scares the market"),
    "jolts": ("много вакансий → ставки дольше высокие", "many openings → rates stay high"),
    "ism_m": ("заводы: сильнее → ставки дольше высокие", "factories: stronger → rates stay high"),
    "ism_s": ("услуги, большая часть экономики", "services, most of the economy"),
    "pmi": ("подтверждение тренда экономики", "confirms the economic trend"),
    "gdp": ("большой промах меняет взгляд на рецессию", "a big miss changes the recession view"),
    "retail": ("расходы потребителей: сильнее → ставки выше", "consumer spending: stronger → higher rates"),
    "sentiment": ("важны инфляционные ожидания", "inflation expectations matter"),
    "fed_rate": ("решение ФРС: важен тон, движение в обе стороны", "Fed decision: the tone matters, moves both ways"),
    "fed_minutes": ("протокол ФРС, обычно умеренно", "Fed minutes, usually modest"),
    "fed_speak": ("намёки на ставки", "hints on rates"),
    "durable": ("инвестиции бизнеса, умеренно", "business investment, modest"),
    "housing": ("жильё, слабо на индекс", "housing, little effect on the index"),
}
IMPACT_ORDER = ["fed_rate", "cpi", "nfp", "pce", "ppi", "gdp", "retail", "ism_m", "ism_s", "jolts", "unemp", "wages",
                "fed_speak", "fed_minutes", "adp", "claims", "sentiment", "pmi", "durable", "housing"]


def kind_of(name: str):
    n = name.lower()
    if "adp" in n:   # "ADP Non-Farm Employment Change" is not NFP
        n = "adp"
    for k, pats, hot, ru, en in KINDS:
        if any(p in n for p in pats):
            return k, hot, ru, en
    return None, None, "", ""


UNITS_RU = {"K": " тыс.", "M": " млн", "B": " млрд", "T": " трлн"}


def shown(e: dict, key: str, lang: str = "ru") -> str | None:
    """A value as the source wrote it ('198K' -> '198 тыс.', '0.3%'), or the plain number."""
    txt = (e.get(key + "_txt") or "").strip()
    if txt:
        if lang == "en":
            return txt
        from .uk import UNITS
        units = UNITS if lang == "uk" else UNITS_RU
        return re.sub(r"(\d)\s*([KMBT])\b", lambda m: m.group(1) + units[m.group(2)], txt)
    v = e.get(key)
    return None if v is None else f"{v:g}"


def reading(e: dict, lang: str = "ru") -> str:
    """Actual vs expected in plain words, once the number is out."""
    if e.get("actual") is None or e.get("expected") is None:
        return ""
    _, hot, _, _ = kind_of(e["name"])
    a, x = e["actual"], e["expected"]
    tol = max(abs(x) * 0.01, 1e-9)
    ru = lang == "ru"
    if abs(a - x) <= tol:
        return "в рамках ожиданий" if ru else "in line with expectations"
    if hot is None:
        return ("выше ожиданий" if a > x else "ниже ожиданий") if ru else ("above expectations" if a > x else "below expectations")
    hotter = (a > x) == hot
    if ru:
        return ("выше ожиданий" if a > x else "ниже ожиданий") + (" → горячее: давит на ставки и акции" if hotter
                                                                  else " → холоднее: поддержка для снижения ставки")
    return ("above" if a > x else "below") + (" expectations → hotter: pressure on rates and stocks" if hotter
                                             else " expectations → cooler: supports rate cuts")


# parts of a bigger release that only add noise next to it
MINOR = ("manufacturing payrolls", "government payrolls", "private payrolls", "participation rate",
         "u-6", "average weekly hours", "4-week average", "4wk avg", "ex food", "ex-food", "prices paid", "price paid",
         "new orders", "employment idx", "manufacturing prices", "services prices", "mfg prices", "bus act", "cont jobless", "continuing", "ex-def", "ex-transpt", "ex transp",
         "dallas fed", "richmond fed", "kansas fed", "kc fed")
# OTC listings of foreign companies (five letters ending in F, like TRPCF): not traded on US exchanges
OTC_FOREIGN = lambda t: len(t) == 5 and t.endswith("F") and t.isalpha()


def week_range(now_ny: dt.datetime) -> tuple[dt.date, dt.date]:
    """Monday..Friday of the week to show: this week, or the next one from Friday's close and on weekends."""
    d = now_ny.date()
    if d.weekday() >= 5 or (d.weekday() == 4 and now_ny.hour >= 16):
        d += dt.timedelta(days=7 - d.weekday())
    mon = d - dt.timedelta(days=d.weekday())
    return mon, mon + dt.timedelta(days=4)


def tm(t: dt.datetime) -> tuple[str, str]:
    """('10:00 ET', '16:00 CET')"""
    m = t.astimezone(MAD)
    return t.astimezone(NY).strftime("%H:%M") + " ET", m.strftime("%H:%M ") + (m.tzname() or "CET")


def special(mon: dt.date, fri: dt.date, path: Path = EVENTS_FILE) -> list[dict]:
    try:
        items = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    except FileNotFoundError:
        return []
    out = []
    for it in items:
        try:
            d = dt.date.fromisoformat(str(it["date"]))
        except (KeyError, ValueError):
            continue
        end = dt.date.fromisoformat(str(it.get("until") or d))
        if end < mon or d > fri:
            continue
        out.append({"date": max(d, mon).isoformat(), "time": str(it.get("time") or ""), "ru": it.get("ru", ""),
                    "en": it.get("en") or it.get("ru", ""), "note_ru": it.get("note_ru", ""), "note_en": it.get("note_en", "")})
    return out


def build(provider, as_of: dt.date, cfg: dict, log=print, now_ny: dt.datetime | None = None) -> dict:
    """{"mon", "fri", "days": [{"date", "trading", "early_close", "macro": [...], "earnings": {"BMO": [...], "AMC": [...], "": [...]},
    "also": [...], "special": [...]}], "errors": [...]}"""
    now_ny = now_ny or dt.datetime.combine(as_of, dt.time(12), NY)
    mon, fri = week_range(now_ny)
    ours = set(cfg.get("universe", {}).get("tickers", [])) | set(cfg.get("watchlist", []))
    errors = []
    try:
        yahoo = provider.econ_events(mon, fri + dt.timedelta(days=1))
    except Exception as ex:
        log(f"week: macro calendar: {ex}")
        yahoo, errors = [], errors + ["macro"]
    # forecasts come from Forex Factory (Yahoo rarely has them); Yahoo fills in the actual numbers
    ff = None
    if cfg.get("calendar", {}).get("forexfactory", True) and type(provider).__name__ != "DemoProvider":
        ff = ffcal.events(mon, fri, log=log)
    macro = ffcal.merge(ff, yahoo, kind_of)
    log(f"week: forex factory {'off' if ff is None else len(ff)} events, yahoo {len(yahoo)}")
    try:
        earn = provider.earnings_calendar(mon, fri)
    except Exception as ex:
        log(f"week: earnings calendar: {ex}")
        earn, errors = [], errors + ["earnings"]
    log(f"week {mon}..{fri}: {len(macro)} macro events, {len(earn)} earnings from the source")
    spec = special(mon, fri)
    days = []
    for i in range(5):
        d = mon + dt.timedelta(days=i)
        ses = nyse.session(d)
        mac = []
        for e in macro:
            t = dt.datetime.fromisoformat(e["time"])
            if t.astimezone(NY).date() != d:
                continue
            imp = {"High": "high", "Medium": "medium", "Low": "low"}.get(e.get("impact")) or importance(e["name"])
            k, hot, ru, en = kind_of(e["name"])
            if (imp == "low" and not k) or any(p in e["name"].lower() for p in MINOR):
                continue
            ny_s, mad_s = tm(t)
            mac.append(e | {"imp": imp if imp != "low" else "medium", "kind": k, "ny": ny_s, "mad": mad_s, "name_ru": ru_name(e["name"]),
                            "note_ru": ru, "note_en": en, "reading_ru": reading(e, "ru"), "reading_en": reading(e, "en")})
        de = [x for x in earn if x["date"] == d.isoformat() and not OTC_FOREIGN(x["ticker"])]
        de.sort(key=lambda x: (x["ticker"] not in ours, -(x["cap"] or 0)))
        named, also = de[:6], de[6:12]
        for x in named:
            g = sectors.group(x["ticker"])
            x["ours"] = x["ticker"] in ours
            x["sector"] = None if g.startswith("solo") else g
        by_t = {"BMO": [], "AMC": [], "": []}
        for x in named:
            by_t[x["timing"]].append(x)
        days.append({"date": d.isoformat(), "trading": ses is not None,
                     "early_close": bool(ses and ses[1].astimezone(NY).hour < 16),
                     "macro": mac, "earnings": by_t, "also": [x["ticker"] for x in also],
                     "special": [s for s in spec if s["date"] == d.isoformat()]})
    return {"mon": mon.isoformat(), "fri": fri.isoformat(), "days": days, "errors": errors}


def next_day(wk: dict, as_of: dt.date) -> dict | None:
    """The first trading day after as_of that the week calendar covers."""
    for d in wk.get("days") or []:
        if d["date"] > as_of.isoformat() and d["trading"]:
            return d
    return None
