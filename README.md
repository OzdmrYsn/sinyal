# Sinyal · Yapay Zekâ Haberleri

> Yapay zekâ gündemi. Gürültüsüz.

Türkiye'den ve dünyadan yapay zekâ haberlerini **her saat otomatik olarak** toplayan ve tek bir sayfada yayınlayan site.
Sunucu gerekmez: GitHub Actions haberleri çeker, GitHub Pages siteyi ücretsiz yayınlar.

## Nasıl çalışır?

1. `.github/workflows/update.yml` her saat çalışır.
2. `scripts/fetch_news.py`, `feeds.json` içindeki RSS kaynaklarını okur. Genel teknoloji sitelerinden yalnızca yapay zeka ile ilgili haberleri alır, tekrar eden haberleri ayıklar ve `data/news.json` dosyasına kaydeder (son 21 gün, en fazla 500 haber).
3. `scripts/build_site.py`, `site/` klasöründeki şablondan sayfayı üretir ve GitHub Pages'e yükler.

Sayfada canlı haber bandı, son 48 saatin öne çıkan haberleri, arama, dil (Türkçe / İngilizce) ve kaynak filtreleri vardır. Arka plandaki sinir ağı animasyonu, cihazda “hareketi azalt” ayarı açıksa durur. İngilizce haberlerde **“Türkçe oku”** bağlantısı haberi Google Çeviri ile açar.

## Öğrencilerle paylaşma

Filtreler adres çubuğuna yazılır, yani filtrelenmiş bir bağlantıyı doğrudan paylaşabilirsiniz:

- Yalnızca Türkçe haberler: `.../?dil=tr`
- Yalnızca İngilizce haberler: `.../?dil=en`
- Belirli bir konu: `.../?ara=eğitim`
- Tek kaynak: `.../?kaynak=webrazzi`
- Tek bir haber: habere tıklayınca açılan okuma panelindeki **“Bağlantıyı kopyala”** (telefonda **“Paylaş”**) düğmesi, haberi doğrudan Sinyal'in içinde açan bir bağlantı verir (`.../#h-…`).

## Okuma paneli

Habere tıklayınca kaynağa gitmek yerine Sinyal'in içinde bir okuma paneli açılır: görsel, başlık, yayıncının RSS akışında paylaştığı özet (en fazla ~700 karakter) ve kaynağa bağlantı. Bazı akışlar haberin tamamını da gönderir; telif nedeniyle panelde bilinçli olarak yalnızca yayıncının özet alanı gösterilir. Ctrl/Cmd + tık haberi doğrudan kaynağında açar. Panelde ← → tuşları önceki/sonraki habere geçer, Esc kapatır.

## Sık yapılan değişiklikler

| Ne yapmak istiyorsunuz? | Nereyi değiştirin? |
|---|---|
| Kaynak eklemek / çıkarmak | `feeds.json` (her satır bir RSS kaynağı) |
| Genel bir teknoloji sitesinden yalnızca YZ haberlerini almak | kaynağa `"filter": true` ekleyin |
| Güncelleme sıklığı | `.github/workflows/update.yml` içindeki `cron` satırı |
| Saklanan haber sayısı / gün | `scripts/fetch_news.py` içindeki `MAX_ITEMS`, `MAX_AGE_DAYS` |
| Site adı, başlık, açıklama | `site/index.html` |
| Renkler, yazı tipleri, düzen | `site/style.css` (en üstteki `:root` renkleri) |
| Animasyonlar | `site/app.js` |
| Google Haberler'de izin verilen yayıncılar | `feeds.json` içindeki `"allow"` listesi |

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

- Bir kaynak geçici olarak hata verirse (ör. çok fazla istek) diğerleri etkilenmez; bir sonraki saatte tekrar denenir.
- Sayfada yalnızca başlık, kısa özet ve kaynağa bağlantı gösterilir; haberlerin hakları ilgili yayıncılara aittir.
