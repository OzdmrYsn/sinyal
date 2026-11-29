#!/usr/bin/env python3
"""Haberleri Google Gemini ile Türkçe olarak, kendi cümleleriyle yeniden yazar.

- GEMINI_API_KEY ortam değişkeni yoksa hiçbir şey yapmaz; site yayıncı özetleriyle çalışmaya devam eder.
- Her haberin kaynak sayfasındaki metin yalnızca yapay zekâya girdi olarak kullanılır;
  kaynak metin sitede yayınlanmaz ve depoya kaydedilmez.
- Sonuç data/news.json içindeki habere "ai" alanı olarak eklenir.

Çalıştırma:
  GEMINI_API_KEY=... python scripts/rewrite_news.py
  python scripts/rewrite_news.py --dry-run     # API'yi çağırmadan hangi haberlerin işleneceğini gösterir
"""
from __future__ import annotations

import gzip
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

import trafilatura
from google import genai
from google.genai import errors, types
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_news import DATA_FILE, SSL_CONTEXT, USER_AGENT  # noqa: E402

MAX_PER_RUN = int(os.environ.get("GEMINI_MAX_PER_RUN", "30"))  # her saatlik çalışmada en fazla
MIN_INTERVAL = 4.5        # iki istek arası saniye (ücretsiz katman: dakikada ~15 istek)
MIN_SOURCE_CHARS = 500    # bundan kısa kaynak metinden yazdırma (uydurmasın diye)
MAX_SOURCE_CHARS = 12000  # çok uzun metinleri kırp
MAX_TRIES = 3             # başarısız olan haber en fazla bu kadar denenir
FALLBACK_MODEL = "gemini-3.5-flash-lite"
PROMPT_VERSION = 2  # talimat değişince "ilgisiz" bulunan haberler yeniden değerlendirilir

SYSTEM = """Sen lise ve üniversite öğrencilerine yönelik "Sinyal" adlı bir yapay zekâ haber sitesinin editörüsün.
Sana bir haberin başlığı ve kaynak metni verilecek. Haberi, okuyucu kaynağa gitmeden anlayabilsin diye
KENDİ CÜMLELERİNLE, Türkçe olarak yeniden yaz.

Kurallar:
- Yalnızca kaynak metindeki bilgileri kullan. Tahmin, yorum ya da metinde olmayan bilgi ekleme.
- Kaynaktan cümle kopyalama; cümleleri baştan kur. Birinin sözünü aktarman gerekirse en fazla bir kısa alıntı yap,
  tırnak içinde ve kime ait olduğunu belirterek.
- Kaynak sitenin, muhabirin ya da editörün adını yazma. Reklam, abonelik, bülten, "devamını oku",
  "ilgili haberler" gibi sayfa öğelerini ve sitenin kendi "yapay zekâ özeti" kutularını yok say.
- Tarafsız, sade ve akıcı bir dil kullan. Teknik terimleri ilk geçtikleri yerde kısaca açıkla.
  Türkçede yaygın olan kullanımı tercih et (ör. "sosyal medya").

Alanlar:
- "metin": 3-5 paragraf, toplam 180-320 kelime; kaynak metin kısaysa daha kısa yaz, dolgu ekleme.
  Her paragraf ayrı bir dize olsun.
- "ozet": haberin tek cümlelik özeti, en fazla 30 kelime.
- "one_cikanlar": haberden 3 kısa madde, her biri en fazla 15 kelime.
- "sozluk": metinde geçen en fazla 3 teknik terim ve bir lise öğrencisinin anlayacağı tek cümlelik açıklaması.
  Gerek yoksa boş liste.
- "yapay_zeka_ile_ilgili": haber yapay zekâ araçları, modelleri, araştırmaları, etkileri ya da yapay zekâ
  şirketleri (OpenAI, Anthropic, Google DeepMind, Nvidia, Mistral vb.) hakkındaysa true. Bu şirketlerin dava,
  yatırım, yönetim ve iş haberleri de ilgilidir. Yalnızca yapay zekâ geçerken anılan, konusu başka olan
  haberlerde (ör. sıradan bir ürün kampanyası) false.
Kaynak metin bir rehber ya da deneme yazısıysa da aynı kurallarla kısa ve bilgilendirici bir metin yaz."""


class Terim(BaseModel):
    terim: str
    aciklama: str


class Haber(BaseModel):
    yapay_zeka_ile_ilgili: bool
    ozet: str
    metin: list[str]
    one_cikanlar: list[str]
    sozluk: list[Terim]


# ---------------------------------------------------------------- kaynak metin

def fetch_page(url: str) -> str:
    req = Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        "Accept-Encoding": "gzip",
    })
    with urlopen(req, timeout=25, context=SSL_CONTEXT) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
    if raw[:2] == b"\x1f\x8b":  # bazı siteler sorulmasa da sıkıştırılmış gönderiyor
        raw = gzip.decompress(raw)
    return raw.decode(charset, "ignore")


def extract_text(html: str) -> str:
    opts = {"include_comments": False, "include_tables": False}
    text = trafilatura.extract(html, favor_precision=True, **opts) or ""
    if len(text) < MIN_SOURCE_CHARS:
        text = trafilatura.extract(html, favor_recall=True, **opts) or text
    return text[:MAX_SOURCE_CHARS]


# ---------------------------------------------------------------- model

def version_key(name: str) -> tuple[int, ...]:
    m = re.search(r"gemini-(\d+(?:\.\d+)*)-flash-lite$", name)
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def pick_model(client: genai.Client) -> str:
    """GEMINI_MODEL verilmediyse anahtarın erişebildiği en yeni Flash-Lite modelini seçer
    (ücretsiz katmanda günlük kotası en yüksek olan model ailesi)."""
    wanted = os.environ.get("GEMINI_MODEL", "").strip()
    if wanted:
        return wanted
    best = ""
    try:
        for m in client.models.list():
            name = (m.name or "").removeprefix("models/")
            actions = m.supported_actions or []
            if version_key(name) and (not actions or "generateContent" in actions):
                if version_key(name) > version_key(best or "x"):
                    best = name
    except errors.APIError as exc:
        print(f"  ! model listesi alınamadı ({exc.code}); {FALLBACK_MODEL} kullanılacak")
    return best or FALLBACK_MODEL


RETRY_NOTE = ("\n\nÖNEMLİ: Önceki denemende kaynak metindeki bazı cümleleri neredeyse aynen kullandın. "
              "Bu kez hiçbir cümleyi kaynaktaki sırayla ve kelimelerle kurma; bilgileri kendi cümle yapılarınla anlat.")


def rewrite(client: genai.Client, model: str, item: dict, text: str, extra: str = "") -> Haber:
    prompt = f"Başlık: {item['title']}\n\nKaynak metin:\n{text}{extra}"
    resp = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM,
            response_mime_type="application/json",
            response_schema=Haber,
            max_output_tokens=4096,
        ),
    )
    if isinstance(resp.parsed, Haber):
        return resp.parsed
    return Haber.model_validate_json(resp.text or "")


# ---------------------------------------------------------------- denetim

def words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def copied_sequences(new_text: str, source: str, n: int = 10) -> int:
    """Kaynakla birebir aynı n kelimelik dizi sayısı (kopyalamayı yakalamak için)."""
    src = words(source)
    grams = {tuple(src[i:i + n]) for i in range(len(src) - n + 1)}
    new = words(new_text)
    return sum(1 for i in range(len(new) - n + 1) if tuple(new[i:i + n]) in grams)


def validate(result: Haber, source: str) -> str | None:
    paragraphs = [p.strip() for p in result.metin if p.strip()]
    body = " ".join(paragraphs)
    min_words = max(45, min(90, int(len(words(source)) * 0.35)))  # kısa kaynakta daha kısa metin olabilir
    if result.yapay_zeka_ile_ilgili and len(words(body)) < min_words:
        return "metin çok kısa"
    if copied_sequences(body, source) > 2:
        return "kaynaktan birebir kopyalanmış cümleler var"
    return None


def fail(item: dict, reason: str) -> None:
    item["ai_tries"] = item.get("ai_tries", 0) + 1
    print(f"  ✗ {item['source']}: {item['title'][:60]} ({reason})")


def save(data: dict) -> None:
    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- ana akış

def main() -> int:
    dry_run = "--dry-run" in sys.argv
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key and not dry_run:
        print("GEMINI_API_KEY tanımlı değil; yapay zekâ ile yeniden yazma adımı atlandı.")
        return 0

    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    def needs_work(i: dict) -> bool:
        if i.get("ai_tries", 0) >= MAX_TRIES:
            return False
        if "ai" not in i:
            return True
        return not i["ai"].get("relevant", True) and i["ai"].get("v", 1) < PROMPT_VERSION

    # Sayfası alınamayan haberler Gemini kotası harcamaz; sınır yalnızca Gemini isteklerini sayar.
    todo = [i for i in data["items"] if needs_work(i)]
    if not todo:
        print("Yeniden yazılacak yeni haber yok.")
        return 0

    if dry_run:
        print(f"[deneme] {min(len(todo), MAX_PER_RUN)} haber işlenecekti:")
        for item in todo[:MAX_PER_RUN]:
            try:
                n = len(extract_text(fetch_page(item["link"])))
            except Exception as exc:
                n = f"hata: {exc}"
            print(f"  - {item['source']}: {item['title'][:60]} (kaynak metin: {n})")
        return 0

    client = genai.Client(api_key=key)
    model = pick_model(client)
    print(f"Model: {model} · bekleyen haber: {len(todo)} · bu çalışmada en fazla {MAX_PER_RUN} istek")
    done, calls, last_call = 0, 0, 0.0

    for item in todo:
        if calls >= MAX_PER_RUN:
            break
        try:
            text = extract_text(fetch_page(item["link"]))
        except Exception as exc:
            fail(item, f"sayfa alınamadı: {type(exc).__name__}")
            continue
        if len(text) < MIN_SOURCE_CHARS:
            fail(item, "kaynak metin çok kısa")
            continue

        wait = MIN_INTERVAL - (time.time() - last_call)
        if wait > 0:
            time.sleep(wait)
        last_call = time.time()
        calls += 1
        try:
            result = rewrite(client, model, item, text)
        except errors.APIError as exc:
            if exc.code == 429:
                print("  ! Gemini kotası doldu; kalan haberler bir sonraki çalışmada işlenecek.")
                break
            if exc.code in (401, 403):
                print(f"  ! API anahtarı reddedildi ({exc.code}); GEMINI_API_KEY'i kontrol edin.")
                break
            if exc.code == 404:
                print(f"  ! Model bulunamadı: {model}. GEMINI_MODEL ile başka bir model seçin.")
                break
            fail(item, f"API hatası {exc.code}")
            continue
        except Exception as exc:
            fail(item, f"{type(exc).__name__}")
            continue

        problem = validate(result, text)
        if problem and "kopyalanmış" in problem and calls < MAX_PER_RUN:
            # Kopya çıktıysa aynı çalışmada bir kez daha, uyarıyla dene
            time.sleep(max(0.0, MIN_INTERVAL - (time.time() - last_call)))
            last_call = time.time()
            calls += 1
            try:
                result = rewrite(client, model, item, text, extra=RETRY_NOTE)
                problem = validate(result, text)
            except errors.APIError as exc:
                if exc.code == 429:
                    fail(item, problem)
                    print("  ! Gemini kotası doldu; kalan haberler bir sonraki çalışmada işlenecek.")
                    break
            except Exception:
                pass
        if problem:
            fail(item, problem)
            continue

        item["ai"] = {
            "relevant": result.yapay_zeka_ile_ilgili,
            "summary": result.ozet.strip(),
            "text": [p.strip() for p in result.metin if p.strip()],
            "points": [p.strip() for p in result.one_cikanlar if p.strip()][:3],
            "glossary": [{"term": t.terim.strip(), "explain": t.aciklama.strip()} for t in result.sozluk][:3],
            "model": model,
            "v": PROMPT_VERSION,
            "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        item.pop("ai_tries", None)
        done += 1
        flag = "" if result.yapay_zeka_ile_ilgili else "  (YZ ile ilgisiz → sitede gizlenecek)"
        print(f"  ✓ {item['source']}: {item['title'][:60]}{flag}")
        save(data)  # çalışma yarıda kesilse de ilerleme kaybolmasın

    save(data)
    print(f"\n{done} haber yeniden yazıldı.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
