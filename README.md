# Kurumsal PDKS (Personel Devam Kontrol Sistemi)

Belediye bünyesindeki personellerin giriş-çıkış, vardiya, izin ve mesai takibini yapmak için Flask ve PostgreSQL ile geliştirilmiş web tabanlı takip uygulamasıdır. Staj 1 kapsamında geliştirilmiştir.

## Temel Özellikler

- **Yönetim Paneli (Dashboard):** Aktif personel sayısı, günlük giriş yapanlar, izinli personeller, geç giriş / erken çıkış / fazla mesai istatistikleri ve birim bazlı personel dağılımı.
- **Birim ve Personel Yönetimi:** Müdürlük/birim tanımlama, detaylı personel kaydı, otomatik QR kod üretimi ve toplu yaka kartı yazdırma ekranı. Silme işlemlerinde geçmiş hareket verilerini korumak için pasife alma (soft delete) yöntemi kullanılır.
- **Vardiya ve İzin Takibi:** Gündüz ve gece vardiyası tanımlama, 15 dakikalık çıkış toleransı ile fazla mesai hesabı, tarih aralığına göre izin ve mazeret kayıtları.
- **Cihaz Yönetimi:** Turnike ve okuyucu cihazların IP/MAC doğrulaması ile kaydedilmesi ve sistem üzerinden anlık ping testi ile çevrimiçi durum kontrolü.
- **Sanal Turnike ve Donanım API'si:** Web kamerası üzerinden QR kod okutarak giriş-çıkış simülasyonu yapma ve geçiş anında kanıt fotoğrafı kaydetme. `/api/kart_okut` uç noktası `X-API-KEY` başlığı ile korunur ve art arda yanlış okutmaları önlemek için 30 saniyelik bekleme (cooldown) süresi uygular.
- **Raporlama:** Tarih ve personel bazlı filtreleme, toplam çalışma saati hesabı ve sonuçları CSV (Excel uyumlu) formatında dışa aktarma.

## Kullanılan Teknolojiler

- **Backend:** Python, Flask, Flask-SQLAlchemy
- **Veritabanı:** PostgreSQL (`psycopg2`)
- **Arayüz:** HTML5, CSS3, Bootstrap, JavaScript
- **Diğer:** `qrcode`, `python-dotenv`

## Kurulum

1. Depoyu klonlayın ve proje dizinine geçin:
   ```bash
   git clone [https://github.com/Esratorun/PDKS_Sistemi.git](https://github.com/Esratorun/PDKS_Sistemi.git)
   cd PDKS_Sistemi
## Not
Eğitim ve staj amaçlı geliştirilmiş örnek bir personel takip sistemidir.
