"""Owner-only admin page, published at /admin/ but encrypted with ADMIN_PASSWORD.

GitHub Pages is public and static, so the page ships only ciphertext (AES-256-GCM, key from the
password via PBKDF2-SHA256, 600k iterations); the browser decrypts it after the password is typed.
A weak password can be brute-forced offline: use a long one.
"""
from __future__ import annotations

import base64
import datetime as dt
import html
import os
from zoneinfo import ZoneInfo

from . import journal, sectors

E = html.escape
ITER = 600_000
SALT = b"falco-scout-admin-v1"
MAD = ZoneInfo("Europe/Madrid")


def encrypt(plain: str, password: str) -> dict:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

    # a fixed salt keeps the derived key the same from one build to the next, so a browser that chose
    # "remember on this device" keeps opening new versions; it changes only with the password
    salt, iv = SALT, os.urandom(12)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER).derive(password.encode())
    ct = AESGCM(key).encrypt(iv, plain.encode(), None)
    b64 = lambda x: base64.b64encode(x).decode()
    return {"salt": b64(salt), "iv": b64(iv), "ct": b64(ct), "iter": ITER}


def _pct(x):
    return "—" if x is None else f"{x * 100:+.1f}%".replace("-", "−")


def _local(ts):
    try:
        return dt.datetime.fromisoformat(ts).astimezone(MAD).strftime("%d.%m %H:%M")
    except Exception:
        return ts


def vix_s(r):
    return f", VIX {r['vix']:.1f}" if r.get("vix") else ""


ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


def md_html(md: str) -> str:
    """The research reports' markdown (headers, paragraphs, pipe tables) as HTML. Text is escaped."""
    out, table = [], []

    def flush():
        if table:
            rows = [r for r in table if not set(r.replace("|", "").strip()) <= set("-: ")]
            cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
            head, body = cells[0], cells[1:]
            num = lambda c: bool(c) and c.replace(",", "").replace(".", "").replace("-", "").replace("+", "").replace("−", "").isdigit()
            out.append("<div class=t><table><tr>" + "".join(f"<th>{E(c)}</th>" for c in head) + "</tr>"
                       + "".join("<tr>" + "".join(f"<td{' class=n' if num(c) else ''}>{E(c)}</td>" for c in r) + "</tr>" for r in body)
                       + "</table></div>")
            table.clear()
    for line in md.splitlines():
        if line.startswith("|"):
            table.append(line)
            continue
        flush()
        if line.startswith("## "):
            out.append(f"<h3>{E(line[3:])}</h3>")
        elif line.startswith("# "):
            out.append(f"<h3>{E(line[2:])}</h3>")
        elif line.strip() and line.strip() != "_нет данных_":
            out.append(f"<p class=m>{E(line.strip())}</p>")
    flush()
    return "".join(out)


NOTES = {   # the takeaway of each report, written when it was read; the tables are below it
    "summary.md": ("Ценовые сигналы на истории",
                   "Ценовые сигналы дают ±0.1–0.3% в неделю против средней бумаги списка: преимущество небольшое. "
                   "Шорты по тренду в панике: −1.3% в неделю, 44% в плюсе → правило паники (медвежьи идеи отключаются). "
                   "Внедрено 30.11."),
    "analysts.md": ("Пересмотры аналитиков",
                    "Повышения целей ничего не дают: рынок отыгрывает их сразу. После понижения акция 1–2 недели отстаёт "
                    "на 0.3–0.6% (t≈2). Лонг по тренду при понижениях отстаёт почти на 1% за 2 недели. "
                    "Только наблюдение: строка аналитиков в карточке, на силу не влияет."),
    "exits.md": ("Правила выхода",
                 "Лонги по акциям: цель 1.5σ на 20 дней лучше прежней (+0.96% против +0.60% за сделку, оба периода). "
                 "Шорты по акциям в минусе при любых правилах. Опционы: стоп −50% вредит; путы по тренду ≈ −15% за сделку. "
                 "Внедрено 05.12: путы убраны в лабораторию, у опционов нет стопа, лонги 1.5σ / 20 дней."),
}


def md_sections(md: str) -> str:
    """A report split at its ## headers, each one folded."""
    head, *secs = md.split("\n## ")
    intro = md_html("\n".join(head.splitlines()[1:]))
    return intro + "".join(f"<details class=sub><summary>{E(x.splitlines()[0])}</summary>{md_html(chr(10).join(x.splitlines()[1:]))}</details>"
                           for x in secs)


def research_html() -> str:
    """The latest report of each kind (research/backtest/<date>/*.md): the takeaway first, the tables folded."""
    seen, parts = set(), []
    for d in sorted((ROOT / "research" / "backtest").glob("*"), reverse=True):
        for f in sorted(d.glob("*.md")):
            if f.name in seen:
                continue
            seen.add(f.name)
            name, note = NOTES.get(f.name, (f.read_text(encoding="utf-8").splitlines()[0].lstrip("# "), ""))
            parts.append(f"<div class=card><div class=ch><b>{E(name)}</b><span class=m>{E(d.name)}</span></div>"
                         + (f"<p class=v>{E(note)}</p>" if note else "")
                         + f"<details><summary>Таблицы</summary>{md_sections(f.read_text(encoding='utf-8'))}</details></div>")
    return "".join(parts) or "<p class=m>Отчётов пока нет.</p>"


def lab_html(store, cfg) -> str:
    from . import lab
    from .report import idea_label, _set
    _set("ru")
    acc = journal.portfolio(cfg)
    sm = lab.summary(store, cfg)
    parts = ["<p class=m>Экспериментальные стратегии на живом рынке: те же правила выхода и размер позиций, что в журнале. "
             "Пользователи их не видят. В бриф стратегия попадает только по твоему решению.</p>"]
    for k, (name, rule) in lab.STRATEGIES.items():
        x = sm[k]
        res = (f"{'+' if x['usd'] >= 0 else '−'}${abs(x['usd']):,.0f} <small>({x['usd'] / acc * 100:+.1f}% счёта)</small>" if x["n"] else "—")
        trs = "".join(f"<tr><td>{E(idea_label(r))}</td><td>{E(r['as_of'][5:])}</td><td>открыта</td><td class=n>—</td></tr>" for r in x["open"])
        trs += "".join(f"<tr><td>{E(idea_label(r))}</td><td>{E(r['as_of'][5:])} → {E(r['exit_date'][5:])}</td><td>{E(r['exit_reason'] or '')}</td>"
                       f"<td class=n>{journal.usd(r, r['result_r'], cfg):+,.0f}$</td></tr>" for r in x["closed"])
        table = (f"<details><summary>Сделки ({len(x['open'])} откр. · {x['n']} закр.)</summary><div class=t><table>"
                 f"<tr><th>Идея</th><th>Даты</th><th>Итог</th><th class=n>$</th></tr>{trs}</table></div></details>" if trs
                 else "<p class=m>Пока ни одной идеи.</p>")
        parts.append(f"<div class=card><div class=ch><b>{E(name)}</b><span class=big>{res}</span></div>"
                     f"<p class=m>закрыто {x['n']}, в плюсе {x['win']} · открыто {len(x['open'])}</p>"
                     f"<p class=v>{E(rule)}</p>{table}</div>")
    return "".join(parts)


def body(store, subs: dict | None, owner: str | None, links: dict, cfg: dict | None = None) -> str:
    subs = (subs or {}).get("subs", {})
    others = {c: s for c, s in subs.items() if c != str(owner)}
    today = dt.date.today()
    new7 = sum(1 for s in others.values() if s.get("since", "") >= (today - dt.timedelta(days=7)).isoformat())
    by_lang = {lg: sum(1 for s in others.values() if s["lang"] == lg) for lg in ("ru", "uk", "en")}
    runs = store.runs(60)
    closed, opened = store.closed_recs(), store.open_recs()
    st_all, st30 = journal.stats(closed), journal.stats(closed, (today - dt.timedelta(days=30)).isoformat())

    by_sector: dict = {}
    for c in closed:
        g = sectors.label(sectors.group(c["ticker"])) or "Другое"
        d = by_sector.setdefault(g, [])
        d.append(c["result_r"])
    sector_rows = "".join(
        f"<tr><td>{E(g)}</td><td class=n>{len(v)}</td><td class=n>{sum(1 for x in v if x > 0) / len(v) * 100:.0f}%</td><td class=n>{_pct(sum(v) / len(v))}</td></tr>"
        for g, v in sorted(by_sector.items(), key=lambda kv: -len(kv[1])))
    driver_rows = "".join(
        f"<tr><td>{E(k)}</td><td class=n>{v['n']}</td><td class=n>{v['win'] * 100:.0f}%</td><td class=n>{_pct(v['avg_r'])}</td></tr>"
        for k, v in st_all["driver"].items() if v["n"] and v.get("win") is not None)
    sub_rows = "".join(f"<tr><td>{E(s.get('who') or '— (подписался до учёта имён)')}</td><td>{s['lang']}</td><td>{E(s.get('since', ''))}</td></tr>"
                       for s in sorted(others.values(), key=lambda s: s.get("since", ""), reverse=True))
    growth, cum = [], 0
    for d in sorted({s.get("since", "") for s in others.values()}):
        cum += sum(1 for s in others.values() if s.get("since") == d)
        growth.append(f"<tr><td>{E(d)}</td><td class=n>{cum}</td></tr>")
    run_rows = "".join(
        f"<tr><td>{_local(r['ts'])}</td><td>{E(r['mode'])}</td><td class=n>{r['options']} + {r['stocks']}</td>"
        f"<td class=n>{r['checked']}→{r['liquid']}→{r['deep']}</td><td class=n>{r['errors']}</td>"
        f"<td class=n>{'—' if r['delivered'] is None else r['delivered']}</td><td>{E(r['regime'] or '')}{vix_s(r)}</td></tr>"
        for r in runs)
    lk = " · ".join(f'<a href="{E(u)}" target="_blank" rel="noopener">{E(n)}</a>' for n, u in links.items() if u)
    tbl = lambda head, rows: f"<div class=t><table><tr>{head}</tr>{rows}</table></div>"
    overview = (f"""<div class=k><div><small>Подписчики</small><b>{len(others)}</b><span>ru {by_lang['ru']} · uk {by_lang['uk']} · en {by_lang['en']} · +{new7} за 7 дней</span></div>
<div><small>Идеи в журнале</small><b>{len(opened)} / {len(closed)}</b><span>открыто / закрыто</span></div>
<div><small>Последний запуск</small><b>{(_local(runs[0]['ts']) if runs else '—')}</b><span>{E(runs[0]['mode']) if runs else ''}</span></div></div>"""
        + "<h2>Журнал по секторам</h2>" + (tbl("<th>Сектор</th><th class=n>Идей</th><th class=n>В плюсе</th><th class=n>Средний</th>", sector_rows) if sector_rows else "<p class=m>Пока нет закрытых идей.</p>")
        + ("<h2>Журнал по сигналам</h2>" + tbl("<th>Сигнал</th><th class=n>Идей</th><th class=n>В плюсе</th><th class=n>Средний</th>", driver_rows) if driver_rows else ""))
    subs_tab = ((tbl("<th>Кто</th><th>Язык</th><th>С</th>", sub_rows) if sub_rows else "<p class=m>Пока никого, кроме тебя.</p>")
                + ("<h2>Рост</h2>" + tbl("<th>Дата</th><th class=n>Всего</th>", "".join(growth)) if growth else ""))
    runs_tab = ("<p class=m>brief — вечерний бриф, alert — дневной алерт. Отбор: проверено → ликвидных → полный разбор.</p>"
                + (tbl("<th>Когда</th><th>Режим</th><th class=n>Идеи о+а</th><th class=n>Отбор</th><th class=n>Ошибки</th><th class=n>Дост.</th><th>Рынок</th>", run_rows)
                   if run_rows else "<p class=m>Запусков ещё не было.</p>"))
    tabs = [("ov", "Обзор", overview), ("lab", "Лаборатория", lab_html(store, cfg or {})), ("res", "Исследования", research_html()),
            ("sub", "Подписчики", subs_tab), ("run", "Запуски", runs_tab)]
    nav = "".join(f"<button data-tab='{k}'{' class=on' if n == 0 else ''}>{E(name)}</button>" for n, (k, name, _) in enumerate(tabs))
    panes = "".join(f"<section id='{k}'{'' if n == 0 else ' hidden'}>{html_}</section>" for n, (k, _, html_) in enumerate(tabs))
    return (f"<h1>Falco Scout · админка</h1><p class=m>Обновлено {dt.datetime.now(MAD):%d.%m.%Y %H:%M} (Мадрид) · {lk}</p>"
            f"<nav class=tabs>{nav}<button id=logout>Выйти</button></nav>{panes}")

PAGE = """<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>Falco Scout · админка</title><style>
:root{color-scheme:dark}body{margin:0;background:#0b1020;color:#e8ecf4;font:15px/1.5 system-ui,sans-serif}
main{max-width:980px;margin:0 auto;padding:24px 16px 48px}h1{font-size:24px;margin:0 0 4px}h2{font-size:18px;margin:26px 0 8px}h3{font-size:15px;margin:16px 0 6px}details{margin:6px 0;padding:8px 12px;background:#121a2e;border:1px solid #222c45;border-radius:10px}summary{cursor:pointer;font-weight:600}
.m{color:#8b95ad;margin:0 0 8px}a{color:#7c8cff}
.k{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px;margin-top:14px}
.k div{background:#121a2e;border:1px solid #222c45;border-radius:12px;padding:12px}.k small{display:block;color:#8b95ad;font-size:12px;text-transform:uppercase}
.k b{display:block;font-size:22px}.k span{color:#8b95ad;font-size:13px}
.t{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:14px}th,td{padding:6px 8px;border-bottom:1px solid #222c45;text-align:left}th{color:#8b95ad;font-weight:600}
.n{text-align:right;white-space:nowrap}form{display:flex;flex-wrap:wrap;gap:8px;margin-top:30vh;justify-content:center}
input,button{font:inherit;padding:10px 12px;border-radius:10px;border:1px solid #222c45;background:#121a2e;color:#e8ecf4}
label.rm{flex-basis:100%;text-align:center;color:#8b95ad;font-size:13px}#logout{background:#121a2e;color:#c9d0e0;border:1px solid #222c45;padding:4px 10px;font-weight:600;margin-left:8px}
button{background:#f5a524;color:#141006;border:0;font-weight:700;cursor:pointer}#err{color:#f87171;text-align:center}
.tabs{position:sticky;top:0;z-index:5;display:flex;gap:6px;overflow-x:auto;padding:10px 0;margin:10px 0 6px;background:#0b1020;border-bottom:1px solid #222c45}
.tabs button{flex:0 0 auto;background:#121a2e;color:#c9d0e0;border:1px solid #222c45;border-radius:999px;padding:7px 14px;font-weight:600}
.tabs button.on{background:#f5a524;color:#141006;border-color:#f5a524}
.card{background:#121a2e;border:1px solid #222c45;border-radius:14px;padding:14px 16px;margin:12px 0}
.ch{display:flex;justify-content:space-between;align-items:baseline;gap:10px;flex-wrap:wrap}.ch b{font-size:16px}.big{font-size:20px;font-weight:700}
.v{margin:8px 0;padding:10px 12px;border-left:3px solid #f5a524;background:#0f1628;border-radius:6px;line-height:1.55}
.card details{background:transparent;border:0;padding:0;margin:8px 0 0}details.sub{margin:6px 0 6px 10px}
td{vertical-align:top}</style></head><body><main id="app"><form id="f" method="post" action="#"><input type="text" name="username" autocomplete="username" value="falco-admin" hidden readonly>
<input id="p" name="password" type="password" placeholder="Пароль" autocomplete="current-password" autofocus>
<button>Открыть</button><label class=rm><input id="rm" type="checkbox" checked> Запомнить на этом устройстве</label></form><p id="err"></p></main>
<script>
const D=@@DATA@@, K='falco-admin-key';
const b64=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
const toB64=b=>btoa(String.fromCharCode(...new Uint8Array(b)));
async function open_(key){
 const pt=await crypto.subtle.decrypt({name:'AES-GCM',iv:b64(D.iv)},key,b64(D.ct));
 const app=document.getElementById('app');app.innerHTML=new TextDecoder().decode(pt);
 app.addEventListener('click',ev=>{
  if(ev.target.closest('#logout')){try{localStorage.removeItem(K)}catch(e){}location.reload();return}
  const b=ev.target.closest('.tabs button');if(!b)return;
  for(const x of app.querySelectorAll('.tabs button'))x.classList.toggle('on',x===b);
  for(const p of app.querySelectorAll('section'))p.hidden=p.id!==b.dataset.tab;window.scrollTo(0,0)});
}
(async()=>{let raw=null;try{raw=localStorage.getItem(K)}catch(e){}
 if(!raw)return;
 try{await open_(await crypto.subtle.importKey('raw',b64(raw),'AES-GCM',false,['decrypt']))}
 catch(x){try{localStorage.removeItem(K)}catch(e){}}   // the password changed: ask again
})();
document.getElementById('f').addEventListener('submit',async e=>{e.preventDefault();
 const err=document.getElementById('err');err.textContent='Проверяю…';
 try{const enc=new TextEncoder();
  const base=await crypto.subtle.importKey('raw',enc.encode(document.getElementById('p').value),'PBKDF2',false,['deriveKey']);
  const key=await crypto.subtle.deriveKey({name:'PBKDF2',salt:b64(D.salt),iterations:D.iter,hash:'SHA-256'},base,{name:'AES-GCM',length:256},true,['decrypt']);
  const remember=document.getElementById('rm').checked;   // read before the form is replaced
  await open_(key);
  if(remember){try{localStorage.setItem(K,toB64(await crypto.subtle.exportKey('raw',key)))}catch(x){}}
 }catch(x){err.textContent='Неверный пароль'}});
</script></body></html>"""


def write(out_dir, store, subs: dict | None, owner: str | None, links: dict, cfg: dict | None = None) -> bool:
    password = os.environ.get("ADMIN_PASSWORD")
    if not password:
        return False
    import json
    data = encrypt(body(store, subs, owner, links, cfg), password)
    (out_dir / "admin").mkdir(parents=True, exist_ok=True)
    (out_dir / "admin" / "index.html").write_text(PAGE.replace("@@DATA@@", json.dumps(data)), encoding="utf-8")
    return True
