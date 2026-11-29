# Sinyal · Yapay Zekâ Haberleri

> Yapay zekâ gündemi. Gürültüsüz.

Türk basınından yapay zekâ haberlerini **her saat otomatik olarak** toplayan ve yayınlayan site.
Sunucu gerekmez: GitHub Actions haberleri çeker, GitHub Pages siteyi ücretsiz yayınlar.

## Nasıl çalışır?

1. `.github/workflows/update.yml` her saat çalışır.
2. `scripts/fetch_news.py`, `feeds.json` içindeki RSS kaynaklarını okur. Genel teknoloji/haber sitelerinden yalnızca yapay zekâ ile ilgili haberleri alır, tekrar eden haberleri ayıklar ve `data/news.json` dosyasına kaydeder (son 21 gün, en fazla 500 haber). `feeds.json`'dan çıkarılan bir kaynağın eski haberleri de bir sonraki çalışmada silinir.
3. `scripts/build_site.py`, `site/` klasöründeki şablonlardan ana sayfayı ve **her haber için ayrı bir sayfa** üretir, GitHub Pages'e yükler.

Ana sayfada son 48 saatin öne çıkan haberleri, arama ve **konu filtresi** (Eğitim, Sağlık, Hukuk…) vardır. Sitede yalnızca Gemini ile kendi cümlelerimizle yazılmış haberler gösterilir; yayıncı adları kartlarda yer almaz. Bir habere tıklayınca Sinyal'deki haber sayfası açılır (`.../haber/<başlık>-<kimlik>/`): kapak, başlık, Türkçe metin, “Öne çıkanlar”, “Sözlük”, en altta küçük bir kaynak satırı, önceki/sonraki haber ve “İlgili haberler”.

> Gemini anahtarı tanımlıysa haber sayfasında yapay zekânın kendi cümleleriyle yazdığı Türkçe metin, değilse (ya da o haber henüz işlenmediyse) yayıncının RSS'te paylaştığı **özet** gösterilir. Kaynak sitelerin haber metni telif nedeniyle hiçbir zaman olduğu gibi yayınlanmaz.

## Yapay zekâ ile Türkçe metin (Gemini)

`GEMINI_API_KEY` tanımlıysa `scripts/rewrite_news.py` her saat yeni haberleri işler: kaynak sayfadaki metni okur ve
Google Gemini'ye haberi **kendi cümleleriyle** Türkçe yazdırır (3-5 paragraf), ayrıca “Öne çıkanlar” ve “Sözlük”
üretir. Kaynak metin yalnızca girdi olarak kullanılır; sitede yayınlanmaz, depoya kaydedilmez. Kaynaktan birebir
kopyalanmış cümleler içeren sonuçlar otomatik reddedilir. Yapay zekânın “yapay zekâyla ilgisiz” bulduğu haberler
sitede gösterilmez.

- **Anahtarı ekleme:** GitHub'da depo → Settings → Secrets and variables → Actions → New repository secret →
  Name: `GEMINI_API_KEY`. Anahtarı sohbete, koda ya da bir dosyaya yazmayın.
- **Model:** varsayılan olarak anahtarın erişebildiği en yeni *Flash-Lite* modeli seçilir (ücretsiz katmanda günlük
  kotası en yüksek aile). Değiştirmek için Settings → Secrets and variables → Actions → **Variables** sekmesine `GEMINI_MODEL` ekleyin.
- Her çalışmada en fazla 30 haber işlenir; kota dolarsa kalanlar bir sonraki saate kalır. Sayfası GitHub sunucularına kapalı olan siteler (ör. ShiftDelete) yayıncı özetiyle gösterilir.

## Kapak görselleri

Sitede yayıncıların fotoğrafları kullanılmaz. Her haberin kapağı `scripts/covers.py` tarafından **yapay zekâ
kullanılmadan, kodla** (SVG) çizilir: 6 renk paleti × 7 şekil düzeni (sinyal dalgaları, piksel ızgarası, yörüngeler,
ses çubukları, çapraz bantlar, Bauhaus şekilleri, sinir ağı) + haberin konusuna göre büyük bir anahtar kelime
(OpenAI, NVIDIA, ROBOT, EĞİTİM…) ve kategori etiketi. Kapak haberin kimliğinden türetildiği için her haber kendine
özgü ve hep aynı kapağı alır. Renkler `PALETTES`, konu kelimeleri `ENTITIES` ve `TOPICS` listelerinden değiştirilebilir.

### Bağlantı önizlemeleri

`scripts/render_og.py`, kapakların PNG hâlini sunucudaki Google Chrome ile çizer (Playwright). Böylece WhatsApp,
Telegram, X gibi uygulamalarda paylaşılan Sinyal bağlantıları kendi kapağımızla görünür. Ana sayfa için de ayrı bir
“Sinyal” kapağı üretilir. Chrome bulunamazsa adım atlanır, site önizleme resmi olmadan yayınlanır.

## Öğrencilerle paylaşma

- Ana sayfa: `https://ozdmrysn.github.io/sinyal/`
- Belirli bir konu: `.../?ara=eğitim`
- Tek konu: `.../?konu=egitim` (ya da `saglik`, `hukuk`, `guvenlik`…)
- Tek bir haber: haber sayfasındaki **“Bağlantıyı kopyala”** (telefonda **“Paylaş”**) düğmesi.

## Sık yapılan değişiklikler

| Ne yapmak istiyorsunuz? | Nereyi değiştirin? |
|---|---|
| Kaynak eklemek / çıkarmak | `feeds.json` (her satır bir RSS kaynağı) |
| Genel bir siteden yalnızca YZ haberlerini almak | kaynağa `"filter": true` ekleyin |
| Güncelleme sıklığı | `.github/workflows/update.yml` içindeki `cron` satırı |
| Saklanan haber sayısı / gün | `scripts/fetch_news.py` içindeki `MAX_ITEMS`, `MAX_AGE_DAYS` |
| Ana sayfa metinleri | `site/index.html` |
| Haber sayfası düzeni | `site/article.html` |
| Renkler, yazı tipleri, düzen | `site/style.css` (en üstteki `:root` renkleri) |
| “İlgili haberler” sayısı | `scripts/build_site.py` içindeki `RELATED_COUNT` |

Değişikliği GitHub'a gönderdiğiniz anda site yeniden oluşturulur. Hemen güncellemek için:
**Actions → “Haberleri güncelle ve yayınla” → Run workflow**.

## Bilgisayarınızda denemek

```bash
pip install -r requirements.txt
python scripts/fetch_news.py
python scripts/build_site.py
python -m http.server 8765 --directory _site
```

Ardından tarayıcıda `http://localhost:8765` adresini açın.

## Notlar

- Bir kaynak geçici olarak hata verirse diğerleri etkilenmez; bir sonraki saatte tekrar denenir.
- Arşivden düşen (21 günden eski) bir haberin bağlantısı açılırsa “Bu haber artık burada değil” sayfası gösterilir.
- Özetlerin ve görsellerin hakları ilgili yayıncılara aittir; her haber sayfasında kaynağa bağlantı verilir.
