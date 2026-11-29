#!/usr/bin/env python3
"""Yapay zeka haber kaynaklarını (RSS) okur ve data/news.json dosyasını günceller.

Kaynak listesi: feeds.json
Çalıştırma:     python scripts/fetch_news.py
"""
from __future__ import annotations

import calendar
import hashlib
import html
import json
import re
import ssl
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

import feedparser

try:  # macOS'taki Python kurulumlarında sistem sertifikaları eksik olabiliyor
    import certifi
    SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CONTEXT = ssl.create_default_context()

ROOT = Path(__file__).resolve().parent.parent
FEEDS_FILE = ROOT / "feeds.json"
DATA_FILE = ROOT / "data" / "news.json"

MAX_AGE_DAYS = 21      # bundan eski haberler siteden düşer
MAX_ITEMS = 500        # sitede tutulacak en fazla haber
DEFAULT_LIMIT = 20     # her kaynaktan her çalışmada alınacak en fazla haber
SUMMARY_CHARS = 280    # kartlarda gösterilen kısa özet
EXCERPT_CHARS = 700    # okuma panelinde gösterilen özet (yalnızca RSS'teki özet alanından)
TIMEOUT = 25
USER_AGENT = "Mozilla/5.0 (compatible; YapayZekaHaberleri/1.0; RSS okuyucu)"

# Genel teknoloji sitelerinde ("filter": true) yalnızca bu kelimeleri içeren haberler alınır.
AI_WORDS = re.compile(
    r"yapay ?zek|makine öğren|derin öğren|dil model|sohbet bot|chatbot|chatgpt|openai|"
    r"gemini|claude|anthropic|copilot|deepseek|\bgrok\b|\bllama\b|mistral|midjourney|"
    r"\bsora\b|perplexity|hugging ?face|\bgpt-?\d|\bllm|üretken|nöral ağ|neural|"
    r"artificial intelligence|machine learning",
    re.IGNORECASE,
)
AI_ACRONYMS = re.compile(r"\b(AI|YZ|AGI)\b")  # büyük/küçük harf duyarlı

TRACKING_PARAMS = re.compile(r"^(utm_|fbclid|gclid|mc_|ref$|source$)")
FOOTER_PATTERNS = [
    re.compile(r"\s*The (post|article) .{0,300}? appeared first on .{0,200}$", re.S),
    re.compile(r"\s*\S[^.]{0,300}? (yazısı|haberi|içeriği) ilk (önce|olarak) .{0,200}$", re.S),
    re.compile(r"\s*(Continue reading|Read more|Devamını oku|Devamı).{0,80}$", re.S | re.I),
]
IMG_IN_HTML = re.compile(r"<img[^>]+src=[\"']([^\"']+)[\"']", re.I)

TR_MAP = str.maketrans("çğıöşüÇĞİÖŞÜâîû", "cgiosucgiosuaiu")


BLOCK_TAGS = {"p", "br", "div", "li", "ul", "ol", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6", "section"}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "figcaption"):
            self._skip += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "figcaption") and self._skip:
            self._skip -= 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_paragraphs(value: str) -> list[str]:
    if not value:
        return []
    parser = _TextExtractor()
    try:
        parser.feed(value)
        parser.close()
        text = " ".join(parser.parts)
    except Exception:
        text = re.sub(r"<[^>]+>", " ", value)
    text = html.unescape(text)
    paragraphs = (re.sub(r"\s+", " ", chunk).strip() for chunk in text.split("\n"))
    return [p for p in paragraphs if p]


def html_to_text(value: str) -> str:
    return " ".join(html_to_paragraphs(value))


def shorten(text: str, limit: int = SUMMARY_CHARS) -> str:
    for pattern in FOOTER_PATTERNS:
        text = pattern.sub("", text)
    text = text.strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",;:-–— ")
    return cut + "…"


def make_excerpt(paragraphs: list[str], limit: int = EXCERPT_CHARS) -> str:
    """Paragrafları koruyarak en fazla `limit` karakterlik özet üretir."""
    text = "\n\n".join(paragraphs)
    for pattern in FOOTER_PATTERNS:
        text = pattern.sub("", text)
    text = text.strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    sentence_end = max(cut.rfind(". "), cut.rfind(".\n"), cut.rfind("! "), cut.rfind("? "))
    if sentence_end > limit * 0.6:
        return cut[: sentence_end + 1].strip()
    return cut.rsplit(" ", 1)[0].rstrip(",;:-–— ") + "…"


def slugify(value: str) -> str:
    value = value.translate(TR_MAP).lower()
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-") or "kaynak"


def clean_url(url: str) -> str:
    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not TRACKING_PARAMS.match(k)]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))


def title_key(title: str) -> str:
    return re.sub(r"\W+", "", title.translate(TR_MAP).lower())


def is_http(url: str | None) -> bool:
    return bool(url) and url.startswith(("http://", "https://"))


def entry_time(entry, now: float) -> float | None:
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        value = entry.get(key)
        if value:
            try:
                ts = float(calendar.timegm(value))
            except (TypeError, ValueError, OverflowError):
                continue
            return min(ts, now)  # gelecekteki tarihleri şimdiye çek
    return None


def entry_image(entry) -> str | None:
    for key in ("media_thumbnail", "media_content"):
        for media in entry.get(key) or []:
            url = media.get("url")
            medium = media.get("medium", "image")
            mtype = media.get("type", "image/")
            if is_http(url) and (medium == "image" or mtype.startswith("image/")):
                return url
    for enc in entry.get("enclosures") or []:
        if is_http(enc.get("href")) and (enc.get("type") or "").startswith("image/"):
            return enc["href"]
    blobs = [entry.get("summary") or ""] + [c.get("value", "") for c in entry.get("content") or []]
    for blob in blobs:
        match = IMG_IN_HTML.search(blob)
        if match and is_http(html.unescape(match.group(1))):
            return html.unescape(match.group(1))
    return None


def entry_summary(entry) -> str:
    raw = entry.get("summary") or ""
    if not raw and entry.get("content"):
        raw = entry["content"][0].get("value", "")
    return shorten(html_to_text(raw))


def entry_excerpt(entry) -> str:
    # Bilinçli olarak yalnızca yayıncının özet alanı (description) kullanılır;
    # bazı akışların gönderdiği haber metninin tamamı (content) sitede gösterilmez.
    return make_excerpt(html_to_paragraphs(entry.get("summary") or ""))


def fetch(url: str) -> bytes:
    req = Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, */*;q=0.8",
    })
    with urlopen(req, timeout=TIMEOUT, context=SSL_CONTEXT) as resp:
        return resp.read()


def read_feed(feed: dict, now: float, known_sources: set[str]) -> tuple[dict, list[dict], str | None]:
    """Bir kaynağı okur. (kaynak, haberler, hata) döndürür."""
    try:
        parsed = feedparser.parse(fetch(feed["url"]))
    except Exception as exc:  # ağ hatası, zaman aşımı, 4xx/5xx...
        return feed, [], f"{type(exc).__name__}: {exc}"
    if not parsed.entries:
        reason = parsed.get("bozo_exception") or "akışta haber yok"
        return feed, [], str(reason)

    cutoff = now - MAX_AGE_DAYS * 86400
    limit = feed.get("limit", DEFAULT_LIMIT)
    items: list[dict] = []

    for entry in parsed.entries:
        title = html_to_text(entry.get("title", ""))
        link = entry.get("link") or ""
        if not title or not is_http(link):
            continue
        published = entry_time(entry, now)
        if published is not None and published < cutoff:
            continue

        source_name = feed["name"]
        via = None
        summary = ""
        excerpt = ""
        image = None

        if feed.get("google_news"):
            publisher = ((entry.get("source") or {}).get("title") or "").strip()
            allow = feed.get("allow")
            if allow and not any(slugify(publisher).startswith(slugify(a)) for a in allow):
                continue  # yalnızca listedeki tanınmış yayıncılar
            if publisher:
                if title.endswith(f" - {publisher}"):
                    title = title[: -len(publisher) - 3].strip()
                # Zaten doğrudan takip ettiğimiz bir siteyse tekrar ekleme
                if slugify(publisher) in known_sources:
                    continue
                source_name, via = publisher, feed["name"]
            title = re.sub(r"\s+\|\s+[^|]{1,40}$", "", title)  # "... | Sağlık Haberleri" ekini at
        else:
            summary = entry_summary(entry)
            excerpt = entry_excerpt(entry)
            image = entry_image(entry)

        if feed.get("filter"):
            haystack = f"{title} {summary}"
            if not (AI_WORDS.search(haystack) or AI_ACRONYMS.search(haystack)):
                continue

        link = clean_url(link)
        item = {
            "id": hashlib.sha1(link.encode()).hexdigest()[:12],
            "title": title,
            "link": link,
            "source": source_name,
            "source_id": slugify(source_name),
            "lang": feed.get("lang", "en"),
            "published": published,
            "summary": summary,
            "image": image,
        }
        if excerpt and excerpt.replace("\n\n", " ") != summary:
            item["excerpt"] = excerpt
        if via:
            item["via"] = via
        items.append(item)

    items.sort(key=lambda i: i["published"] or now, reverse=True)
    return feed, items[:limit], None


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def from_iso(value: str) -> float:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()


def load_existing() -> dict[str, dict]:
    if not DATA_FILE.exists():
        return {}
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        print("! data/news.json okunamadı, sıfırdan başlanıyor", file=sys.stderr)
        return {}
    return {item["id"]: item for item in data.get("items", [])}


def main() -> int:
    feeds = json.loads(FEEDS_FILE.read_text(encoding="utf-8"))
    now = time.time()
    known_sources = {slugify(f["name"]) for f in feeds if not f.get("google_news")}
    existing = load_existing()
    merged = dict(existing)
    new_count = 0
    failures = 0

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda f: read_feed(f, now, known_sources), feeds))

    for feed, items, error in results:
        if error:
            failures += 1
            print(f"  ✗ {feed['name']}: {error}")
            continue
        added = 0
        for item in items:
            old = merged.get(item["id"])
            if old:
                for key in ("image", "excerpt"):
                    if not old.get(key) and item.get(key):
                        old[key] = item[key]
                continue
            # Tarihi olmayan haberler ilk görüldükleri an ile kaydedilir
            item["published"] = iso(item["published"] or now)
            merged[item["id"]] = item
            added += 1
        new_count += added
        print(f"  ✓ {feed['name']}: {len(items)} haber ({added} yeni)")

    # feeds.json'dan çıkarılmış kaynakların eski haberlerini at
    feed_keys = {slugify(f["name"]) for f in feeds}
    current = [
        i for i in merged.values()
        if (slugify(i["via"]) if i.get("via") else i["source_id"]) in feed_keys
    ]

    # Aynı başlıklı haberleri tekilleştir (doğrudan kaynak, Google Haberler'e tercih edilir)
    by_title: dict[str, dict] = {}
    for item in sorted(current, key=lambda i: (bool(i.get("via")), i["published"])):
        by_title.setdefault(title_key(item["title"]), item)

    cutoff = now - MAX_AGE_DAYS * 86400
    items = [i for i in by_title.values() if from_iso(i["published"]) >= cutoff]
    items.sort(key=lambda i: (i["published"], i["id"]), reverse=True)
    items = items[:MAX_ITEMS]

    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {"items": items}
    DATA_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    print(f"\nToplam {len(items)} haber, {new_count} yeni. Hatalı kaynak: {failures}/{len(feeds)}")
    # Kaynakların hepsi başarısız olduysa iş akışı hata versin
    return 1 if failures == len(feeds) else 0


if __name__ == "__main__":
    sys.exit(main())
