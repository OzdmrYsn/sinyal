#!/usr/bin/env python3
"""data/news.json dosyasından _site/ klasörüne Sinyal'i üretir:
ana sayfa (akış) + her haber için ayrı bir sayfa (_site/haber/<başlık>-<kimlik>/).

Çalıştırma: python scripts/build_site.py
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "news.json"
FEEDS_FILE = ROOT / "feeds.json"
SITE_SRC = ROOT / "site"
OUT = ROOT / "_site"

TR_TZ = timezone(timedelta(hours=3))  # Türkiye saati (UTC+3, yaz/kış saati yok)
MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
          "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
WEEKDAYS = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
TR_MAP = str.maketrans("çğıöşüÇĞİÖŞÜâîû", "cgiosucgiosuaiu")

FEATURED_HOURS = 48   # "Öne çıkanlar" için en fazla bu kadar saatlik haberler
RELATED_COUNT = 6     # haber sayfasındaki "İlgili haberler" sayısı

# "İlgili haberler" eşleştirmesinde yok sayılan sık kelimeler
STOPWORDS = {
    "yapay", "zeka", "zekâ", "zekasi", "zekayla", "zekali", "ile", "icin", "için", "ve", "bir", "bu", "da", "de",
    "mi", "mı", "ne", "nasil", "nasıl", "yeni", "ilk", "en", "daha", "gibi", "olan", "oldu", "olarak", "artik",
    "artık", "kadar", "son", "tum", "tüm", "her", "cok", "çok", "yz", "ai", "the", "and", "for", "with",
}

ASSET_VERSION = ""  # main() içinde doldurulur


# ---------------------------------------------------------------- yardımcılar

def slugify(value: str) -> str:
    value = value.translate(TR_MAP).lower()
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-") or "kaynak"


def hue(name: str) -> int:
    """Her kaynağa sabit bir renk tonu verir (0-359)."""
    return int(hashlib.md5(name.encode("utf-8")).hexdigest()[:6], 16) % 360


def parse_iso(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(TR_TZ)


def full_date(value: str) -> str:
    t = parse_iso(value)
    return f"{t.day} {MONTHS[t.month - 1]} {t.year}, {t:%H:%M}"


def safe_url(url: str | None) -> str | None:
    return url if url and url.startswith(("https://", "http://")) else None


def filter_key(item: dict) -> str:
    return slugify(item["via"]) if item.get("via") else item["source_id"]


def page_slug(item: dict) -> str:
    base = slugify(item["title"])[:64].strip("-")
    return f"{base}-{item['id'][:8]}"


def page_url(item: dict, root: str) -> str:
    return f"{root}haber/{page_slug(item)}/"


def meta_html(item: dict, relative: bool = True) -> str:
    t = parse_iso(item["published"])
    rel = " data-rel" if relative else ""
    shown = f"{t:%H:%M}" if relative else full_date(item["published"])
    return (
        f'<div class="meta"><span class="src">{escape(item["source"])}</span>'
        f'<time datetime="{escape(item["published"])}" title="{full_date(item["published"])}"{rel}>{shown}</time></div>'
    )


def ai(item: dict) -> dict:
    return item.get("ai") or {}


def paragraphs(item: dict) -> list[str]:
    if ai(item).get("text"):
        return ai(item)["text"]
    text = item.get("excerpt") or item.get("summary") or ""
    return [p.strip() for p in text.split("\n\n") if p.strip()]


def card_summary(item: dict) -> str:
    return ai(item).get("summary") or item.get("summary") or ""


# ---------------------------------------------------------------- ortak parçalar

def head_common(root: str) -> str:
    return f"""  <link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Cdefs%3E%3ClinearGradient id='g' x1='0' y1='0' x2='1' y2='1'%3E%3Cstop offset='0' stop-color='%235b3df5'/%3E%3Cstop offset='.55' stop-color='%231f6feb'/%3E%3Cstop offset='1' stop-color='%230d9488'/%3E%3C/linearGradient%3E%3C/defs%3E%3Crect width='64' height='64' rx='16' fill='%23f6f3ec'/%3E%3Ccircle cx='32' cy='32' r='6' fill='url(%23g)'/%3E%3Cpath d='M21 21a15.5 15.5 0 0 0 0 22M43 21a15.5 15.5 0 0 1 0 22M13 13a27 27 0 0 0 0 38M51 13a27 27 0 0 1 0 38' fill='none' stroke='url(%23g)' stroke-width='4.5' stroke-linecap='round'/%3E%3C/svg%3E">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;700&family=Newsreader:opsz,wght@6..72,400;6..72,500&family=Unbounded:wght@600;800&display=swap">
  <link rel="stylesheet" href="{root}style.css?v={ASSET_VERSION}">
  <script>document.documentElement.className = "js";</script>"""


def topbar(root: str, now: datetime) -> str:
    return f"""  <header class="topbar wrap">
    <a class="brand" href="{root or './'}" aria-label="Sinyal ana sayfa">
      <svg class="brand-mark" viewBox="0 0 32 32" aria-hidden="true">
        <defs>
          <linearGradient id="bg-grad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stop-color="#5b3df5"/><stop offset=".55" stop-color="#1f6feb"/><stop offset="1" stop-color="#0d9488"/>
          </linearGradient>
        </defs>
        <circle cx="16" cy="16" r="3.2" fill="url(#bg-grad)"/>
        <path class="wave w1" d="M10.5 10.5a7.8 7.8 0 0 0 0 11M21.5 10.5a7.8 7.8 0 0 1 0 11"/>
        <path class="wave w2" d="M6.5 6.5a13.4 13.4 0 0 0 0 19M25.5 6.5a13.4 13.4 0 0 1 0 19"/>
      </svg>
      <span class="brand-name">SİNYAL</span>
    </a>
    <span class="status"><span class="status-dot"></span><span class="status-label">Son güncelleme</span> <time datetime="{now.isoformat(timespec='minutes')}">{now.day} {MONTHS[now.month - 1]}, {now:%H:%M}</time></span>
  </header>"""


def footer(feeds: list[dict]) -> str:
    links = []
    for feed in feeds:
        site = safe_url(feed.get("site")) or safe_url(feed["url"])
        links.append(f'<a href="{escape(site)}" target="_blank" rel="noopener">{escape(feed["name"])}</a>')
    return f"""  <footer class="foot wrap">
    <div class="foot-word" aria-hidden="true">SİNYAL</div>
    <p>Haberler aşağıdaki sitelerin herkese açık RSS akışlarından otomatik olarak alınır. Sinyal'de yayıncının paylaştığı özet ve görsel gösterilir; her haberin altında kaynağına bağlantı vardır. İçeriklerin hakları ilgili yayıncılara aittir.</p>
    <p class="sources">{" · ".join(links)}</p>
    <p class="fine">Kısayol: aramak için <kbd>/</kbd> tuşuna bas.</p>
  </footer>"""


# ---------------------------------------------------------------- ana sayfa

def pick_featured(items: list[dict], now: datetime) -> list[dict]:
    cutoff = now - timedelta(hours=FEATURED_HOURS)
    picked, seen = [], set()
    for item in items:
        if not safe_url(item.get("image")) or parse_iso(item["published"]) < cutoff or item["source"] in seen:
            continue
        picked.append(item)
        seen.add(item["source"])
        if len(picked) == 5:
            break
    if len(picked) >= 5:
        return picked
    return picked[:3] if len(picked) >= 3 else []


def render_featured(items: list[dict]) -> str:
    if not items:
        return ""
    cards = []
    for i, item in enumerate(items):
        loading = "eager" if i == 0 else "lazy"
        cards.append(
            f'<a class="feat" href="{page_url(item, "")}" style="--h:{hue(item["source"])}">'
            f'<img src="{escape(item["image"])}" alt="" loading="{loading}" decoding="async" referrerpolicy="no-referrer" '
            'onerror="this.remove()">'
            f'<div class="feat-body">{meta_html(item)}<h3>{escape(item["title"])}</h3></div></a>'
        )
    return (
        '  <section class="featured wrap" aria-labelledby="feat-h">\n'
        '    <div class="sec-head"><h2 id="feat-h">Öne çıkanlar</h2>'
        f'<span class="sec-note">son {FEATURED_HOURS} saat</span></div>\n'
        f'    <div class="bento" data-n="{len(items)}">\n      ' + "\n      ".join(cards) + "\n    </div>\n"
        "  </section>"
    )


def render_item(item: dict) -> str:
    image = safe_url(item.get("image"))
    parts = [
        f'<article class="item" data-id="{item["id"]}" data-src="{escape(filter_key(item))}" '
        f'style="--h:{hue(item["source"])}"><div class="card"><div class="item-body">',
        meta_html(item),
        f'<h3><a href="{page_url(item, "")}">{escape(item["title"])}</a></h3>',
    ]
    if card_summary(item):
        parts.append(f'<p class="sum">{escape(card_summary(item))}</p>')
    parts.append("</div>")
    if image:
        parts.append(
            f'<div class="thumb"><img src="{escape(image)}" alt="" loading="lazy" decoding="async" '
            'referrerpolicy="no-referrer" onerror="this.parentNode.remove()"></div>'
        )
    parts.append("</div></article>")
    return "".join(parts)


def render_days(items: list[dict]) -> str:
    groups: dict[str, list[dict]] = {}
    for item in items:
        groups.setdefault(parse_iso(item["published"]).strftime("%Y-%m-%d"), []).append(item)
    out = []
    for key, group in groups.items():
        d = datetime.strptime(key, "%Y-%m-%d")
        rows = "\n".join(render_item(i) for i in group)
        out.append(
            f'<section class="day" data-date="{key}">\n'
            f'<h2 class="day-head"><span class="d-num">{d.day:02d}</span>'
            f'<span class="d-txt"><span class="rel" hidden></span>'
            f'<span>{MONTHS[d.month - 1]} {d.year} · {WEEKDAYS[d.weekday()]}</span></span></h2>\n'
            f'<div class="list">\n{rows}\n</div>\n</section>'
        )
    return "\n".join(out)


def render_source_options(items: list[dict], feeds: list[dict]) -> str:
    counts = Counter(filter_key(i) for i in items)
    out = []
    for feed in feeds:
        key = slugify(feed["name"])
        if counts.get(key):
            out.append(f'          <option value="{escape(key)}">{escape(feed["name"])} ({counts[key]})</option>')
    return "\n".join(out)


# ---------------------------------------------------------------- haber sayfaları

def title_tokens(title: str) -> set[str]:
    tokens = set()
    for word in re.findall(r"[\w'’]+", title.lower()):
        word = re.split(r"['’]", word)[0].translate(TR_MAP)
        if len(word) >= 3 and word not in STOPWORDS:
            tokens.add(word[:6])  # basit kök: Türkçe ekleri kabaca atar
    return tokens


def related_items(items: list[dict]) -> dict[str, list[dict]]:
    tokens = {i["id"]: title_tokens(i["title"]) for i in items}
    out = {}
    for item in items:
        mine = tokens[item["id"]]
        scored = []
        for pos, other in enumerate(items):
            if other["id"] == item["id"]:
                continue
            score = len(mine & tokens[other["id"]])
            if score:
                scored.append((-score, pos, other))
        scored.sort(key=lambda x: (x[0], x[1]))
        picks = [o for _, _, o in scored[:RELATED_COUNT]]
        if len(picks) < RELATED_COUNT:  # yeterli benzer yoksa en yeni haberlerle tamamla
            have = {p["id"] for p in picks} | {item["id"]}
            picks += [o for o in items if o["id"] not in have][: RELATED_COUNT - len(picks)]
        out[item["id"]] = picks
    return out


def render_related(related: list[dict], root: str) -> str:
    cards = []
    for item in related:
        image = safe_url(item.get("image"))
        img = (
            f'<img src="{escape(image)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" '
            'onerror="this.remove()">' if image else ""
        )
        cards.append(
            f'<a class="rcard" href="{page_url(item, root)}" style="--h:{hue(item["source"])}">'
            f'<div class="rcard-img">{img}</div>'
            f'<div class="rcard-body">{meta_html(item, relative=False)}<h3>{escape(item["title"])}</h3></div></a>'
        )
    return (
        '  <section class="related wrap narrow" aria-labelledby="rel-h">\n'
        '    <div class="sec-head"><h2 id="rel-h">İlgili haberler</h2></div>\n'
        '    <div class="related-grid">\n      ' + "\n      ".join(cards) + "\n    </div>\n  </section>"
    )


def render_pager(newer: dict | None, older: dict | None, root: str) -> str:
    parts = ['    <nav class="pager" aria-label="Diğer haberler">']
    if newer:
        parts.append(
            f'      <a class="prev" href="{page_url(newer, root)}"><span class="pager-label">← Daha yeni</span>'
            f'<span class="pager-title">{escape(newer["title"])}</span></a>'
        )
    if older:
        parts.append(
            f'      <a class="next" href="{page_url(older, root)}"><span class="pager-label">Daha eski →</span>'
            f'<span class="pager-title">{escape(older["title"])}</span></a>'
        )
    parts.append("    </nav>")
    return "\n".join(parts)


def render_article(item: dict, newer, older, related, feeds, now, template: str) -> str:
    root = "../../"
    link = safe_url(item["link"]) or ""
    image = safe_url(item.get("image"))
    paras = paragraphs(item)
    if not paras:
        paras = ["Bu haber için yayıncı bir özet paylaşmamış. Haberin tamamını aşağıdaki kaynak bağlantısından okuyabilirsin."]
    text = "\n".join(f"      <p>{escape(p)}</p>" for p in paras)
    figure = (
        f'    <figure class="art-fig"><img src="{escape(image)}" alt="" decoding="async" referrerpolicy="no-referrer" '
        'onerror="this.parentNode.remove()"></figure>' if image else ""
    )
    og_image = (
        f'  <meta property="og:image" content="{escape(image)}">\n  <meta name="twitter:card" content="summary_large_image">'
        if image else '  <meta name="twitter:card" content="summary">'
    )
    host = urlsplit(link).netloc.removeprefix("www.")
    description = card_summary(item) or item["title"]
    info = ai(item)
    points = ""
    if info.get("points"):
        lis = "".join(f"<li>{escape(p)}</li>" for p in info["points"])
        points = f'    <aside class="art-points" aria-label="Öne çıkanlar"><h2>Öne çıkanlar</h2><ul>{lis}</ul></aside>'
    glossary = ""
    if info.get("glossary"):
        rows = "".join(
            f"<div><dt>{escape(g['term'])}</dt><dd>{escape(g['explain'])}</dd></div>" for g in info["glossary"]
        )
        glossary = f'    <aside class="art-gloss" aria-label="Sözlük"><h2>Sözlük</h2><dl>{rows}</dl></aside>'
    if info.get("text"):
        note = (f"Bu metin, {escape(item['source'])} kaynağındaki haberden yararlanılarak yapay zekâ ile Türkçe olarak "
                f"yeniden yazılmıştır. Görsel: {escape(item['source'])}.")
    else:
        note = f"Özet ve görsel {escape(item['source'])} kaynaklıdır; tüm hakları yayıncıya aittir."
    replacements = {
        "{{HEAD_COMMON}}": head_common(root),
        "{{TOPBAR}}": topbar(root, now),
        "{{FOOTER}}": footer(feeds),
        "{{ROOT}}": root,
        "{{ASSET_VERSION}}": ASSET_VERSION,
        "{{TITLE}}": escape(item["title"]),
        "{{DESCRIPTION}}": escape(description),
        "{{OG_IMAGE}}": og_image,
        "{{HUE}}": str(hue(item["source"])),
        "{{META}}": meta_html(item, relative=False).removeprefix('<div class="meta">').removesuffix("</div>"),
        "{{FIGURE}}": figure,
        "{{DROPCAP}}": " dropcap" if sum(len(p) for p in paras) > 220 else "",
        "{{TEXT}}": text,
        "{{POINTS}}": points,
        "{{GLOSSARY}}": glossary,
        "{{NOTE}}": note,
        "{{LINK}}": escape(link),
        "{{SOURCE}}": escape(item["source"]),
        "{{HOST}}": escape(host),
        "{{PAGER}}": render_pager(newer, older, root),
        "{{RELATED}}": render_related(related, root),
    }
    page = template
    for key, value in replacements.items():
        page = page.replace(key, value)
    return page


NOT_FOUND = """<!doctype html>
<html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Haber bulunamadı · Sinyal</title>
<style>
  body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f6f3ec;color:#16161b;
       font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;padding:24px}
  main{max-width:520px;text-align:center}
  h1{font-size:1.8rem;margin:0 0 8px}
  p{color:#5b5e69;margin:0 0 24px}
  a{display:inline-block;padding:12px 18px;border-radius:12px;background:#16161b;color:#fff;text-decoration:none;font-weight:600}
</style></head>
<body><main>
  <h1>Bu haber artık burada değil</h1>
  <p>Sinyal yalnızca son haftaların haberlerini saklar. Bu haber arşivden kaldırılmış olabilir.</p>
  <a id="home" href="/">Güncel haberlere dön</a>
</main>
<script>var s=location.pathname.split("/")[1];if(s&&s!=="haber")document.getElementById("home").href="/"+s+"/";</script>
</body></html>
"""


# ---------------------------------------------------------------- ana akış

def main() -> None:
    global ASSET_VERSION
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    feeds = json.loads(FEEDS_FILE.read_text(encoding="utf-8"))
    items = [i for i in data.get("items", []) if ai(i).get("relevant", True)]
    now = datetime.now(TR_TZ)

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for name in ("style.css", "app.js"):
        shutil.copy2(SITE_SRC / name, OUT / name)
    shutil.copy2(DATA_FILE, OUT / "news.json")
    (OUT / "404.html").write_text(NOT_FOUND, encoding="utf-8")

    assets = (SITE_SRC / "style.css").read_bytes() + (SITE_SRC / "app.js").read_bytes()
    ASSET_VERSION = hashlib.sha1(assets).hexdigest()[:8]

    # Ana sayfa
    day_count = sum(1 for i in items if parse_iso(i["published"]) >= now - timedelta(hours=24))
    replacements = {
        "{{HEAD_COMMON}}": head_common(""),
        "{{TOPBAR}}": topbar("", now),
        "{{FOOTER}}": footer(feeds),
        "{{ROOT}}": "",
        "{{ASSET_VERSION}}": ASSET_VERSION,
        "{{COUNT}}": str(len(items)),
        "{{DAY_COUNT}}": str(day_count),
        "{{SOURCE_COUNT}}": str(len({i["source"] for i in items})),
        "{{LATEST_ISO}}": items[0]["published"] if items else "",
        "{{FEATURED}}": render_featured(pick_featured(items, now)),
        "{{SOURCE_OPTIONS}}": render_source_options(items, feeds),
        "{{DAYS}}": render_days(items),
    }
    page = (SITE_SRC / "index.html").read_text(encoding="utf-8")
    for key, value in replacements.items():
        page = page.replace(key, value)
    (OUT / "index.html").write_text(page, encoding="utf-8")

    # Haber sayfaları
    template = (SITE_SRC / "article.html").read_text(encoding="utf-8")
    related = related_items(items)
    for pos, item in enumerate(items):
        newer = items[pos - 1] if pos > 0 else None
        older = items[pos + 1] if pos + 1 < len(items) else None
        html_page = render_article(item, newer, older, related[item["id"]], feeds, now, template)
        target = OUT / "haber" / page_slug(item) / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html_page, encoding="utf-8")

    print(f"_site oluşturuldu: ana sayfa + {len(items)} haber sayfası")


if __name__ == "__main__":
    main()
