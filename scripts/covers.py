"""Sinyal kapak görselleri: her haber için kodla çizilen, yapay zekâ kullanılmayan özgün SVG kapaklar.

Kapak, haberin kimliğinden (id) türetilen sabit bir rastgelelik tohumu ile üretilir:
aynı haber her zaman aynı kapağı alır, farklı haberler farklı kapaklar alır.
Bileşenler: renk paleti + şekil düzeni + konu etiketi + büyük anahtar kelime + Sinyal imzası.

İki biçim vardır:
  wide -> 1200x675 (16:9): haber sayfası, öne çıkanlar, ilgili haberler
  mini -> 400x400 (kare): ana sayfadaki küçük kapaklar
"""
from __future__ import annotations

import hashlib
import math
import random
import re
from html import escape

TR_MAP = str.maketrans("çğıöşüÇĞİÖŞÜâîû", "cgiosucgiosuaiu")

# bg: zemin · a/b/c: şekil renkleri · fg: yazı · lbg/lfg: etiket zemini/yazısı
PALETTES = [
    {"bg": "#16161b", "a": "#5b3df5", "b": "#1f6feb", "c": "#2dd4bf", "fg": "#f6f3ec", "lbg": "#f6f3ec", "lfg": "#16161b"},
    {"bg": "#efe9dc", "a": "#16161b", "b": "#5b3df5", "c": "#0d9488", "fg": "#16161b", "lbg": "#16161b", "lfg": "#efe9dc"},
    {"bg": "#5b3df5", "a": "#f6f3ec", "b": "#16161b", "c": "#7ee8d6", "fg": "#f6f3ec", "lbg": "#16161b", "lfg": "#f6f3ec"},
    {"bg": "#1f6feb", "a": "#f6f3ec", "b": "#0b2e6b", "c": "#7ee8d6", "fg": "#ffffff", "lbg": "#0b2e6b", "lfg": "#ffffff"},
    {"bg": "#0d9488", "a": "#f6f3ec", "b": "#16161b", "c": "#c4b5fd", "fg": "#f6f3ec", "lbg": "#16161b", "lfg": "#f6f3ec"},
    {"bg": "#e9e4ff", "a": "#5b3df5", "b": "#16161b", "c": "#1f6feb", "fg": "#16161b", "lbg": "#5b3df5", "lfg": "#ffffff"},
]

# Başlıkta geçen şirket/ürün adı büyük anahtar kelime olur (logo değil, yalnızca ad).
ENTITIES = [
    (r"\bchatgpt\b", "ChatGPT"), (r"\bopenai\b|\baltman\b", "OpenAI"), (r"\bgemini\b", "Gemini"),
    (r"\banthropic\b|\bclaude\b", "Claude"), (r"\bnvidia\b|\bjensen\b", "NVIDIA"), (r"\bdeepseek\b", "DeepSeek"),
    (r"\bgrok\b|\bxai\b|\bmusk\b", "xAI"), (r"\bcopilot\b", "Copilot"), (r"\bmicrosoft\b", "Microsoft"),
    (r"\bdeepmind\b|\bgoogle\b", "Google"), (r"\bapple\b|\bsiri\b", "Apple"), (r"\bmeta\b|\bllama\b", "Meta"),
    (r"\bsamsung\b|\bgalaxy\b", "Samsung"), (r"\bamazon\b|\baws\b", "Amazon"), (r"\bmistral\b", "Mistral"),
    (r"\btesla\b", "Tesla"), (r"\bbaidu\b", "Baidu"), (r"\bhuawei\b", "Huawei"),
]

# (desen, anahtar kelime, kategori etiketi) — desenler Türkçe karakterleri sadeleştirilmiş metinde aranır
TOPICS = [
    (r"robot|insansi", "ROBOT", "ROBOTİK"),
    (r"\bcip|islemci|\bgpu\b|yari iletken|veri merkez|donanim|sunucu", "ÇİP", "DONANIM"),
    (r"dava|mahkeme|yasa\b|yasasi|kanun|duzenleme|yasak|regulasyon|telif", "HUKUK", "HUKUK"),
    (r"egitim|okul|ogrenci|ogretmen|universite|\bders", "EĞİTİM", "EĞİTİM"),
    (r"saglik|hasta|doktor|\btip\b|hastane|ilac|kanser|obezite", "SAĞLIK", "SAĞLIK"),
    (r"guvenlik|siber|saldiri|dolandiric|sahte|deepfake|ihlal|hack", "GÜVENLİK", "GÜVENLİK"),
    (r"video|film|gorsel|fotograf|resim|sanat|animasyon", "GÖRSEL", "YARATICILIK"),
    (r"\bses\b|sesini|muzik|sarki|podcast", "SES", "YARATICILIK"),
    (r"\bajan", "AJAN", "ARAÇLAR"),
    (r"yatirim|milyar|borsa|hisse|degerleme|\bfon\b|halka arz", "YATIRIM", "EKONOMİ"),
    (r"istihdam|isten cikar|calisan|is gucu|meslek", "İŞ", "İŞ DÜNYASI"),
    (r"arastirma|bilim|kesif|matematik|deney", "BİLİM", "BİLİM"),
    (r"\bmodel|\bllm\b|dil model", "MODEL", "MODELLER"),
]


def _plain(text: str) -> str:
    return text.translate(TR_MAP).lower()


def topic(item: dict) -> tuple[str, str]:
    """(anahtar kelime, kategori etiketi)"""
    title = _plain(item.get("title", ""))
    body = _plain(" ".join([item.get("summary", ""), (item.get("ai") or {}).get("summary", "")]))
    entity = next((name for pat, name in ENTITIES if re.search(pat, title)), None)
    found = next(((word, label) for pat, word, label in TOPICS if re.search(pat, title)), None)
    if not found:
        found = next(((word, label) for pat, word, label in TOPICS if re.search(pat, body)), None)
    if entity:
        return entity, found[1] if found else "ŞİRKETLER"
    if found:
        return found
    return "YZ", "GÜNDEM"


# ---------------------------------------------------------------- şekil düzenleri
# Her düzen (r, p, w, h) alır ve 0..w × 0..h alanına çizer; çıktı iç içe bir <svg> ile kırpılır.

def _n(v: float) -> str:
    return f"{v:.0f}"


def t_waves(r, p, w, h):
    cx, cy = r.choice([(w, h), (w, 0), (w * 0.55, h), (w, h * 0.5), (0, h)])
    step = min(w, h) * r.choice([0.07, 0.085, 0.1])
    n = int(math.hypot(w, h) / step) + 2
    cols = [p["a"], p["b"], p["c"]]
    r.shuffle(cols)
    out = []
    for i in range(n, 0, -1):
        fill = p["bg"] if i % 4 == 0 else cols[i % 3]
        out.append(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(i * step)}" fill="{fill}"/>')
    return "".join(out)


def t_grid(r, p, w, h):
    u = min(w, h)
    cell = u * r.choice([0.1, 0.12, 0.14])
    gap = cell * 0.24
    cols, rows = int(w // (cell + gap)), int(h // (cell + gap))
    ox = (w - cols * (cell + gap) + gap) / 2
    oy = (h - rows * (cell + gap) + gap) / 2
    f1, f2, ph = r.uniform(0.4, 1.1), r.uniform(0.4, 1.1), r.uniform(0, 6.3)
    thr = r.uniform(-0.7, 0.1)
    out = []
    for i in range(cols):
        for j in range(rows):
            x, y = ox + i * (cell + gap), oy + j * (cell + gap)
            v = math.sin(i * f1 + ph) + math.cos(j * f2 - ph) + r.uniform(-0.6, 0.6)
            if v > thr:
                fill = r.choice([p["a"], p["a"], p["b"], p["c"]])
                out.append(f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(cell)}" height="{_n(cell)}" rx="{_n(cell * 0.22)}" fill="{fill}"/>')
            else:
                out.append(f'<circle cx="{_n(x + cell / 2)}" cy="{_n(y + cell / 2)}" r="{_n(cell * 0.08)}" fill="{p["fg"]}" opacity=".3"/>')
    return "".join(out)


def t_orbit(r, p, w, h):
    u = min(w, h)
    cx, cy = w * r.uniform(0.45, 0.65), h * r.uniform(0.42, 0.58)
    out = []
    radii = [u * k for k in (0.24, 0.38, 0.52, 0.66)]
    dash = ' stroke-dasharray="4 14" stroke-linecap="round"' if r.random() < 0.5 else ""
    for rad in radii:
        out.append(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(rad)}" fill="none" stroke="{p["fg"]}" stroke-opacity=".35" stroke-width="{_n(u * 0.008 + 1)}"{dash}/>')
    out.append(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(u * 0.15)}" fill="{p["a"]}"/>')
    out.append(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(u * 0.07)}" fill="{p["bg"]}"/>')
    for rad in radii:
        for _ in range(r.choice([1, 1, 2])):
            ang = r.uniform(0, 6.283)
            out.append(f'<circle cx="{_n(cx + rad * math.cos(ang))}" cy="{_n(cy + rad * math.sin(ang))}" '
                       f'r="{_n(u * r.uniform(0.025, 0.055))}" fill="{r.choice([p["a"], p["b"], p["c"]])}"/>')
    return "".join(out)


def t_bars(r, p, w, h):
    u = min(w, h)
    bw = u * r.choice([0.035, 0.045, 0.055])
    gap = bw * 0.65
    n = int(w // (bw + gap))
    ox = (w - n * (bw + gap) + gap) / 2
    freq, phase = r.uniform(0.25, 0.6), r.uniform(0, 6.3)
    out = []
    for i in range(n):
        level = 0.18 + 0.82 * abs(math.sin(i * freq + phase)) * r.uniform(0.75, 1.0)
        bh = h * 0.86 * level
        x = ox + i * (bw + gap)
        fill = p["c"] if i % 7 == 3 else (p["a"] if i % 2 else p["b"])
        out.append(f'<rect x="{_n(x)}" y="{_n((h - bh) / 2)}" width="{_n(bw)}" height="{_n(bh)}" rx="{_n(bw / 2)}" fill="{fill}"/>')
    return "".join(out)


def t_stripes(r, p, w, h):
    angle = r.choice([-1, 1]) * r.uniform(0.35, 0.8)
    band = min(w, h) * r.choice([0.16, 0.2, 0.24])
    cols = [p["a"], p["b"], p["c"], p["bg"]]
    out = []
    span = w + h
    k = 0
    pos = -span
    while pos < span:
        thick = band * r.choice([0.5, 1, 1, 1.5])
        fill = cols[k % 4]
        dx = math.tan(angle) * h
        pts = [(pos, 0), (pos + thick, 0), (pos + thick + dx, h), (pos + dx, h)]
        out.append(f'<polygon points="{" ".join(f"{_n(x)},{_n(y)}" for x, y in pts)}" fill="{fill}"/>')
        pos += thick
        k += 1
    out.append(f'<circle cx="{_n(w * r.uniform(0.3, 0.7))}" cy="{_n(h * r.uniform(0.3, 0.7))}" r="{_n(min(w, h) * 0.18)}" '
               f'fill="{p["bg"]}" stroke="{p["fg"]}" stroke-width="{_n(min(w, h) * 0.02)}"/>')
    return "".join(out)


def t_bauhaus(r, p, w, h):
    u = min(w, h)
    cols = [p["a"], p["b"], p["c"]]
    r.shuffle(cols)
    out = []
    # 1) büyük temel şekil: daire ya da yuvarlatılmış kare
    cx, cy, big = w * r.uniform(0.3, 0.7), h * r.uniform(0.35, 0.65), u * r.uniform(0.3, 0.44)
    if r.random() < 0.6:
        out.append(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(big)}" fill="{cols[0]}"/>')
    else:
        out.append(f'<rect x="{_n(cx - big)}" y="{_n(cy - big)}" width="{_n(big * 2)}" height="{_n(big * 2)}" rx="{_n(big * 0.25)}" '
                   f'fill="{cols[0]}" transform="rotate({r.uniform(-20, 20):.1f} {_n(cx)} {_n(cy)})"/>')
    # 2) yarım daire, rastgele yönde
    hx, hy, hr = w * r.uniform(0.2, 0.8), h * r.uniform(0.25, 0.8), u * r.uniform(0.18, 0.3)
    out.append(f'<path d="M{_n(hx - hr)} {_n(hy)} A{_n(hr)} {_n(hr)} 0 0 1 {_n(hx + hr)} {_n(hy)} Z" fill="{cols[1]}" '
               f'transform="rotate({r.choice([0, 90, 180, 270])} {_n(hx)} {_n(hy)})"/>')
    # 3) isteğe bağlı eğik çubuk
    if r.random() < 0.6:
        rot = r.uniform(-60, 60)
        out.append(f'<rect x="{_n(w * 0.05)}" y="{_n(h * r.uniform(0.2, 0.8))}" width="{_n(w * 0.9)}" height="{_n(u * r.uniform(0.04, 0.08))}" '
                   f'fill="{cols[2]}" transform="rotate({rot:.1f} {_n(w / 2)} {_n(h / 2)})"/>')
    # 4) küçük şekiller: üçgen, daire ya da halka
    for _ in range(r.randint(1, 3)):
        x, y, s = w * r.uniform(0.1, 0.9), h * r.uniform(0.1, 0.9), u * r.uniform(0.05, 0.11)
        kind = r.choice(["tri", "dot", "ring"])
        if kind == "tri":
            out.append(f'<polygon points="{_n(x)},{_n(y - s)} {_n(x + s)},{_n(y + s)} {_n(x - s)},{_n(y + s)}" fill="{p["fg"]}"/>')
        elif kind == "dot":
            out.append(f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(s * 0.6)}" fill="{p["fg"]}"/>')
        else:
            out.append(f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(s)}" fill="none" stroke="{p["fg"]}" stroke-width="{_n(s * 0.3)}"/>')
    return "".join(out)


def t_network(r, p, w, h):
    u = min(w, h)
    n = r.randint(8, 11)
    nodes = [(w * r.uniform(0.08, 0.92), h * r.uniform(0.1, 0.9)) for _ in range(n)]
    out = []
    edges = set()
    for i, (x, y) in enumerate(nodes):
        nearest = sorted(range(n), key=lambda j: (nodes[j][0] - x) ** 2 + (nodes[j][1] - y) ** 2)[1:3]
        for j in nearest:
            edges.add(tuple(sorted((i, j))))
    for i, j in edges:
        (x1, y1), (x2, y2) = nodes[i], nodes[j]
        out.append(f'<line x1="{_n(x1)}" y1="{_n(y1)}" x2="{_n(x2)}" y2="{_n(y2)}" stroke="{p["fg"]}" stroke-opacity=".45" stroke-width="{_n(u * 0.012 + 1)}"/>')
    for x, y in nodes:
        out.append(f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(u * r.uniform(0.03, 0.075))}" fill="{r.choice([p["a"], p["b"], p["c"]])}" '
                   f'stroke="{p["bg"]}" stroke-width="{_n(u * 0.015)}"/>')
    return "".join(out)


TEMPLATES = [t_waves, t_grid, t_orbit, t_bars, t_stripes, t_bauhaus, t_network]


# ---------------------------------------------------------------- kapak

def _keyword(text: str, x: float, y_mid: float, avail: float, max_size: float, p: dict, anchor: str = "start") -> str:
    size = min(max_size, avail / (0.8 * max(len(text), 2)))
    y = y_mid + size * 0.36
    return (f'<text class="k" x="{_n(x)}" y="{_n(y)}" font-size="{_n(size)}" text-anchor="{anchor}" fill="{p["fg"]}" '
            f'stroke="{p["bg"]}" stroke-width="{_n(size * 0.12)}" stroke-linejoin="round" paint-order="stroke">{escape(text)}</text>')


def category(item: dict) -> str:
    """Haberin konu etiketi (ör. EĞİTİM, SAĞLIK, ŞİRKETLER, GÜNDEM)."""
    return topic(item)[1]


def cover_svg(item: dict, variant: str = "wide", word: str | None = None, label: str | None = None) -> str:
    seed = int(hashlib.sha1(item["id"].encode()).hexdigest(), 16)
    r = random.Random(seed)
    p = PALETTES[seed % len(PALETTES)]
    template = TEMPLATES[(seed // 7) % len(TEMPLATES)]
    auto_word, auto_label = topic(item)
    word, label = word or auto_word, label or auto_label
    head = '<svg class="cover" xmlns="http://www.w3.org/2000/svg" aria-hidden="true" focusable="false" '

    if variant == "mini":
        W = H = 400
        shapes = template(r, p, W, H)
        return (f'{head}viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid slice">'
                f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/>{shapes}'
                f'{_keyword(word, W / 2, H / 2, 330, 150, p, "middle")}</svg>')

    W, H = 1200, 675
    bx, by, bw, bh = 480, 0, 720, 675  # şekil alanı: sağ taraf, kapağın üst/alt/sağ kenarına kadar
    shapes = template(r, p, bw, bh)
    label_w = len(label) * 19.5 + 48
    mark = (f'<g transform="translate(56 600)" fill="none" stroke="{p["fg"]}" stroke-width="4" stroke-linecap="round">'
            f'<circle cx="14" cy="14" r="5" fill="{p["fg"]}" stroke="none"/>'
            f'<path d="M6 6a11 11 0 0 0 0 16M22 6a11 11 0 0 1 0 16M0 0a19 19 0 0 0 0 28M28 0a19 19 0 0 1 0 28"/></g>'
            f'<text class="b" x="100" y="624" font-size="24" fill="{p["fg"]}">SİNYAL</text>')
    return (f'{head}viewBox="0 0 {W} {H}" preserveAspectRatio="xMinYMid slice">'
            f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/>'
            f'<svg x="{bx}" y="{by}" width="{bw}" height="{bh}" viewBox="0 0 {bw} {bh}" overflow="hidden">{shapes}</svg>'
            f'<rect x="56" y="48" width="{_n(label_w)}" height="56" rx="10" fill="{p["lbg"]}"/>'
            f'<text class="l" x="80" y="86" font-size="26" fill="{p["lfg"]}">{escape(label)}</text>'
            f'{_keyword(word, 56, H / 2 + 10, 640, 190, p)}'
            f'{mark}</svg>')
