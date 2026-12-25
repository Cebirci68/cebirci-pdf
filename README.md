# Cebirci PDF

**Linux** ve **Windows** için hızlı, sade, açık kaynaklı PDF görüntüleyici, düzenleyici ve birebir Word (`.docx`) / Excel (`.xlsx`) dönüştürücü.

---

## Öne Çıkan Özellikler

### Okuma ve Gezinme
- **Çoklu Sekme & Kalıcı Durum**: Açtığınız her PDF'in son kaldığınız sayfasını, yakınlaştırma oranını, görünümünü ve yer imlerini hatırlar.
- **Karakter Hassasiyetinde Metin Seçimi**: Karakter düzeyinde metin seçme, çift tıkla kelime / üçlü tıkla satır seçimi, sağ tık menüsünden `Kopyala (Ctrl+C)` ve `Vurgula`.
- **Ekran Görüntüsü (Snapshot) Aracı**: Sayfadan seçtiğiniz alanı `240 DPI` çözünürlükle anında panoya kopyalar veya PNG olarak kaydeder.
- **Görünüm & Okuma Filtreleri**: Sürekli, Tek Sayfa ve Çift Sayfa düzenleri; Normal, Sepya ve Gece okuma filtreleri; Sunum Modu (`F5`) ve Tam Ekran (`F11`).

### Profesyonel PDF Düzenleme (`Ctrl+E`)
- **Cerrahi Metin Düzenleme**: Tablo çizgilerini ve renkli kutu arka planlarını bozmadan yalnızca harfleri siler; Türkçe **Sans / Serif / Mono** font aileleri, kalın, italik, altı çizili ve hizalama desteği sunar.
- **Bul ve Değiştir (`Ctrl+H`)**: Eşleşen metinlerin kendi yazı tipini, boyutunu ve rengini koruyarak tek tek veya tüm belgede değiştirir.
- **Evrensel Nesne Seçici**: Metin, resim, şekil, vurgu, kalem çizimi ve yapışkan notları seçme, taşıma, boyutlandırma ve silme (`Del`).
- **Resim, İmza ve Kaşe Araçları**: `Ctrl+V` ile panodan doğrudan resim/ekran görüntüsü yapıştırma, 90° döndürme, çoğaltma (`Ctrl+D`), yumuşatılmış ıslak imza pedi (kalıcı kayıt) ve hazır Türkçe kaşeler (*ONAYLANDI, ASLI GİBİDİR, İNCELENDİ, ÖNEMLİ, TASLAK, GİZLİ*).
- **Sayfa Yönetimi & Ek Araçlar**: Sayfa sürükle-bırak sıralama, birleştirme, ayırma, döndürme, kırpma, beyazlatma, kalıcı karartma, filigran ve sayfa numarası ekleme.

### Birebir Görünüm Koruyan Word (`.docx`) & Excel (`.xlsx`) Dönüştürme
- **Birebir Orijinal Görünüm (`exact`)**: Sayfa boyutu, sütunlar, tablolar, vektörel şekiller ve konumları koruyarak düzenlenebilir Word belgesi oluşturur (`1 PDF sayfası = 1 Word sayfası`).
- **Akıcı Belge Düzeni (`flow`)**: Düz metin ağırlıklı belgeler için standart kayan Word paragrafları üretir.
- **Excel (`.xlsx`) Aktarımı**: Tabloları, birleşik hücreleri, kenarlıkları, renkleri ve gömülü resimleri uzamsal ızgara ile Excel'e aktarır.

### Otomatik Güncelleme Denetimi
- Açılışta veya **Diğer İşlemler → Güncellemeleri Denetle...** menüsünden `versions.json` üzerinden yeni sürümü kontrol eder.

---

## Kurulum

### Windows (64-bit)
1. [Son Sürüm Sayfasından](https://github.com/Cebirci68/cebirci-pdf/releases/latest) **`Cebirci-PDF-Setup.exe`** dosyasını indirin.
2. Kurulum sihirbazını çalıştırıp kurun (yönetici izni gerektirmez).

### Linux (Evrensel — Ubuntu, Pardus, Debian, Fedora, Arch, CachyOS, Mint, openSUSE)
Tek komutla kurmak için uçbirimde çalıştırın (root / `sudo` gerekmez, Python 3.10+ yeterlidir):

```bash
curl -fsSL https://github.com/Cebirci68/cebirci-pdf/releases/download/cebirci-pdf/Cebirci-PDF-Kur.sh | bash
```

Veya [Release sayfasından](https://github.com/Cebirci68/cebirci-pdf/releases/latest) `Cebirci-PDF-Kur.sh` dosyasını indirip çalıştırın:

```bash
chmod +x Cebirci-PDF-Kur.sh
./Cebirci-PDF-Kur.sh
```

Kaldırmak için:
```bash
./Cebirci-PDF-Kur.sh --kaldir
```

---

## Kaynak Koddan Çalıştırma

```bash
git clone https://github.com/Cebirci68/cebirci-pdf.git
cd cebirci-pdf
python3 -m venv .venv
.venv/bin/pip install PyQt6 pymupdf python-docx openpyxl pillow
.venv/bin/python run.py
```

---

## Lisans

Bu proje **GNU Affero General Public License v3.0 (AGPL-3.0)** ile lisanslanmıştır. Ayrıntılar için [LICENSE](LICENSE) ve kullanılan açık kaynak kütüphaneler için [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) dosyalarına bakın.
