# Sinyal · Yapay Zekâ Haberleri

> Yapay zekâ gündemi. Gürültüsüz.

Türk basınından yapay zekâ haberlerini **her saat otomatik olarak** toplayan ve yayınlayan site.
Sunucu gerekmez: GitHub Actions haberleri çeker, GitHub Pages siteyi ücretsiz yayınlar.

## Nasıl çalışır?

1. `.github/workflows/update.yml` her saat çalışır.
2. `scripts/fetch_news.py`, `feeds.json` içindeki RSS kaynaklarını okur. Genel teknoloji/haber sitelerinden yalnızca yapay zekâ ile ilgili haberleri alır, tekrar eden haberleri ayıklar ve `data/news.json` dosyasına kaydeder (son 21 gün, en fazla 500 haber). `feeds.json`'dan çıkarılan bir kaynağın eski haberleri de bir sonraki çalışmada silinir.
3. `scripts/build_site.py`, `site/` klasöründeki şablonlardan ana sayfayı ve **her haber için ayrı bir sayfa** üretir, GitHub Pages'e yükler.

Ana sayfada son 48 saatin öne çıkan haberleri, arama ve kaynak filtresi vardır. Bir habere tıklayınca Sinyal'deki haber sayfası açılır (`.../haber/<başlık>-<kimlik>/`): büyük görsel, başlık, yayıncının RSS akışında paylaştığı özet, en altta kaynak bağlantısı, önceki/sonraki haber ve “İlgili haberler”.

> Haber sayfasında yayıncının RSS'te paylaştığı **özet** gösterilir (en fazla ~700 karakter). Bazı akışlar haberin tamamını da gönderir; telif nedeniyle bu metin bilinçli olarak sitede yayınlanmaz.

## Öğrencilerle paylaşma

- Ana sayfa: `https://ozdmrysn.github.io/sinyal/`
- Belirli bir konu: `.../?ara=eğitim`
- Tek kaynak: `.../?kaynak=webrazzi`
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
