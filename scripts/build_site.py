#!/usr/bin/env python3
"""data/news.json dosyasından _site/ klasörüne statik haber sayfasını (Sinyal) üretir.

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
from urllib.parse import quote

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

TICKER_COUNT = 18     # kayan banttaki başlık sayısı
FEATURED_HOURS = 48   # "Öne çıkanlar" için en fazla bu kadar saatlik haberler


def slugify(value: str) -> str:
    value = value.translate(TR_MAP).lower()
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-") or "kaynak"


def hue(name: str) -> int:
    """Her kaynağa sabit bir renk tonu verir (0-359)."""
    return int(hashlib.md5(name.encode("utf-8")).hexdigest()[:6], 16) % 360


def parse_iso(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(TR_TZ)


def safe_url(url: str | None) -> str | None:
    return url if url and url.startswith(("https://", "http://")) else None


def filter_key(item: dict) -> str:
    return slugify(item["via"]) if item.get("via") else item["source_id"]


def lang_attr(item: dict) -> str:
    return ' lang="en"' if item["lang"] == "en" else ""


def meta_html(item: dict) -> str:
    t = parse_iso(item["published"])
    full = f"{t.day} {MONTHS[t.month - 1]} {t.year} {t:%H:%M}"
    out = (
        f'<div class="meta"><span class="src">{escape(item["source"])}</span>'
        f'<time datetime="{escape(item["published"])}" title="{full}">{t:%H:%M}</time>'
    )
    if item["lang"] == "en":
        out += '<span class="badge" title="İngilizce">EN</span>'
    return out + "</div>"


# ---------------------------------------------------------------- bölümler

def render_ticker(items: list[dict]) -> str:
    def links(hidden: bool) -> str:
        extra = ' tabindex="-1" aria-hidden="true"' if hidden else ""
        out = []
        for item in items[:TICKER_COUNT]:
            link = safe_url(item["link"])
            if not link:
                continue
            out.append(
                f'<a href="{escape(link)}" target="_blank" rel="noopener" data-id="{item["id"]}" style="--h:{hue(item["source"])}"{extra}>'
                f'<span class="t-src">{escape(item["source"])}</span>{escape(item["title"])}</a>'
            )
        return "".join(out)
    # İçerik iki kez yazılır; böylece bant kesintisiz döner.
    return links(False) + links(True)


def pick_featured(items: list[dict], now: datetime) -> list[dict]:
    cutoff = now - timedelta(hours=FEATURED_HOURS)
    picked, seen = [], set()
    for item in items:
        if item.get("via") or not safe_url(item.get("image")) or not safe_url(item["link"]):
            continue
        if parse_iso(item["published"]) < cutoff or item["source"] in seen:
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
            f'<a class="feat" href="{escape(item["link"])}" target="_blank" rel="noopener" data-id="{item["id"]}" style="--h:{hue(item["source"])}">'
            f'<img src="{escape(item["image"])}" alt="" loading="{loading}" decoding="async" referrerpolicy="no-referrer" '
            'onerror="this.remove()">'
            f'<div class="feat-body">{meta_html(item)}<h3{lang_attr(item)}>{escape(item["title"])}</h3></div></a>'
        )
    return (
        '  <section class="featured wrap" aria-labelledby="feat-h">\n'
        '    <div class="sec-head"><h2 id="feat-h">Öne çıkanlar</h2>'
        f'<span class="sec-note">son {FEATURED_HOURS} saat</span></div>\n'
        f'    <div class="bento" data-n="{len(items)}">\n      ' + "\n      ".join(cards) + "\n    </div>\n"
        "  </section>"
    )


def render_item(item: dict) -> str:
    link = safe_url(item["link"])
    if not link:
        return ""
    image = safe_url(item.get("image"))
    img_attr = f' data-img="{escape(image)}"' if image else ""
    parts = [
        f'<article class="item" id="h-{item["id"]}" data-id="{item["id"]}" data-lang="{escape(item["lang"])}" '
        f'data-src="{escape(filter_key(item))}"{img_attr} style="--h:{hue(item["source"])}">'
        '<div class="card"><div class="item-body">',
        meta_html(item),
        f'<h3{lang_attr(item)}><a href="{escape(link)}" target="_blank" rel="noopener">{escape(item["title"])}</a></h3>',
    ]
    if item.get("summary"):
        parts.append(f'<p class="sum"{lang_attr(item)}>{escape(item["summary"])}</p>')
    if item["lang"] == "en":
        tr_url = "https://translate.google.com/translate?sl=auto&tl=tr&u=" + quote(link, safe="")
        parts.append(f'<a class="tr-link" href="{escape(tr_url)}" target="_blank" rel="noopener">Türkçe oku →</a>')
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
        rows = "\n".join(filter(None, (render_item(i) for i in group)))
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
    groups = {"tr": [], "en": []}
    for feed in feeds:
        key = slugify(feed["name"])
        if not counts.get(key):
            continue
        name = "Diğer Türk basını" if feed.get("google_news") else feed["name"]
        groups[feed.get("lang", "en")].append(
            f'          <option value="{escape(key)}">{escape(name)} ({counts[key]})</option>'
        )
    out = []
    for lang, label in (("tr", "Türkçe kaynaklar"), ("en", "İngilizce kaynaklar")):
        if groups[lang]:
            out.append(f'          <optgroup label="{label}">')
            out.extend(groups[lang])
            out.append("          </optgroup>")
    return "\n".join(out)


def render_sources_list(feeds: list[dict]) -> str:
    links = []
    for feed in feeds:
        site = safe_url(feed.get("site")) or safe_url(feed["url"])
        links.append(f'<a href="{escape(site)}" target="_blank" rel="noopener">{escape(feed["name"])}</a>')
    return " · ".join(links)


def main() -> None:
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    feeds = json.loads(FEEDS_FILE.read_text(encoding="utf-8"))
    items = data.get("items", [])
    now = datetime.now(TR_TZ)

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for name in ("style.css", "app.js"):
        shutil.copy2(SITE_SRC / name, OUT / name)
    shutil.copy2(DATA_FILE, OUT / "news.json")
    # Okuma paneli için uzun özetler ayrı ve küçük bir dosyada; panel açılınca yüklenir.
    excerpts = {i["id"]: i["excerpt"] for i in items if i.get("excerpt")}
    (OUT / "excerpts.json").write_text(json.dumps(excerpts, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    assets = (SITE_SRC / "style.css").read_bytes() + (SITE_SRC / "app.js").read_bytes()
    day_count = sum(1 for i in items if parse_iso(i["published"]) >= now - timedelta(hours=24))

    replacements = {
        "{{ASSET_VERSION}}": hashlib.sha1(assets).hexdigest()[:8],
        "{{UPDATED_ISO}}": now.isoformat(timespec="minutes"),
        "{{UPDATED_TEXT}}": f"{now.day} {MONTHS[now.month - 1]}, {now:%H:%M}",
        "{{COUNT}}": str(len(items)),
        "{{DAY_COUNT}}": str(day_count),
        "{{SOURCE_COUNT}}": str(len({i["source"] for i in items})),
        "{{LATEST_ISO}}": items[0]["published"] if items else "",
        "{{TICKER}}": render_ticker(items),
        "{{FEATURED}}": render_featured(pick_featured(items, now)),
        "{{SOURCE_OPTIONS}}": render_source_options(items, feeds),
        "{{DAYS}}": render_days(items),
        "{{SOURCES_LIST}}": render_sources_list(feeds),
    }
    page = (SITE_SRC / "index.html").read_text(encoding="utf-8")
    for key, value in replacements.items():
        page = page.replace(key, value)
    (OUT / "index.html").write_text(page, encoding="utf-8")
    print(f"_site/index.html oluşturuldu ({len(items)} haber)")


if __name__ == "__main__":
    main()
