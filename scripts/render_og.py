#!/usr/bin/env python3
"""Kapakların PNG hâlini üretir: WhatsApp, Telegram, X gibi uygulamalardaki bağlantı önizlemeleri için.

Kapaklar gerçek bir tarayıcıda (Google Chrome) çizilir; böylece yazı tipleri ve şekiller sitedekiyle
birebir aynı olur. Çıktı: _og/<haber-id>.png ve _og/sinyal.png (ana sayfa). build_site.py bunları
siteye kopyalar. Chrome ya da Playwright bulunamazsa sessizce atlanır; site önizleme resmi olmadan çalışır.

Çalıştırma: python scripts/render_og.py   (build_site.py'den önce)
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_site import DATA_FILE, FONTS_LINK, OG_DIR, SITE_SRC, visible_items  # noqa: E402
from covers import cover_svg  # noqa: E402

HOME_ITEM = {"id": "sinyal-ana-sayfa", "title": ""}


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright kurulu değil; önizleme resimleri atlandı.")
        return 0

    items = visible_items(json.loads(DATA_FILE.read_text(encoding="utf-8"))["items"])
    OG_DIR.mkdir(exist_ok=True)
    shutil.copy2(SITE_SRC / "style.css", OG_DIR / "style.css")

    jobs = [("sinyal", cover_svg(HOME_ITEM, "wide", word="Sinyal", label="YAPAY ZEKÂ GÜNDEMİ"))]
    jobs += [(i["id"], cover_svg(i, "wide")) for i in items if not (OG_DIR / f"{i['id']}.png").exists()]

    blocks = "".join(f'<div class="og" id="c-{key}">{svg}</div>' for key, svg in jobs)
    html = (
        '<!doctype html><html lang="tr"><head><meta charset="utf-8">'
        f'{FONTS_LINK}<link rel="stylesheet" href="style.css">'
        "<style>body{margin:0;background:#fff}.og{width:1200px;height:675px;overflow:hidden}</style>"
        f"</head><body>{blocks}</body></html>"
    )
    page_file = OG_DIR / "render.html"
    page_file.write_text(html, encoding="utf-8")

    started = time.time()
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(channel="chrome")
        except Exception as exc:  # Chrome yoksa
            print(f"Chrome başlatılamadı; önizleme resimleri atlandı ({str(exc).splitlines()[0]})")
            return 0
        page = browser.new_page(viewport={"width": 1200, "height": 675}, device_scale_factor=1)
        page.goto(page_file.as_uri(), wait_until="networkidle")
        page.evaluate("document.fonts.ready.then(() => true)")
        for key, _ in jobs:
            page.locator(f"#c-{key}").screenshot(path=str(OG_DIR / f"{key}.png"))
        browser.close()

    print(f"{len(jobs)} önizleme resmi üretildi ({time.time() - started:.0f} sn).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
