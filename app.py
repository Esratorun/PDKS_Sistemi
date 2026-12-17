import secrets
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file, jsonify, Response, send_from_directory
from models import db, Birim, Personel, Cihaz, Hareket, Vardiya, Izin
from guvenlik import esit, koru
import qrcode
import io
import re
import subprocess
import platform
import os
import base64
from datetime import datetime, date, time, timedelta
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY') or secrets.token_hex(32)
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024
koru(app)

app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Kanıt fotoğrafları static/ dışında tutulur; yalnızca giriş yapan yönetici görebilir.
UPLOAD_FOLDER = os.path.join(app.root_path, 'kanit_fotograflari')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
_eski = os.path.join(app.root_path, 'static', 'uploads')
if os.path.isdir(_eski):
    for _ad in os.listdir(_eski):
        if _ad.startswith('kanit_'):
            os.replace(os.path.join(_eski, _ad), os.path.join(UPLOAD_FOLDER, _ad))

db.init_app(app)

with app.app_context():
    db.create_all()


def _csv_hucre(deger):
    # Excel'in formül olarak çalıştırmasını engeller
    metin = str(deger).replace(';', ',').replace('\r', ' ').replace('\n', ' ')
    return "'" + metin if metin.startswith(('=', '+', '-', '@', '\t')) and metin != '-' else metin


@app.route('/kanit/<path:ad>')
def kanit(ad):
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    return send_from_directory(UPLOAD_FOLDER, ad)


# --- GİRİŞ VE ÇIKIŞ İŞLEMLERİ ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        kullanici_adi = request.form.get('kullanici_adi')
        sifre = request.form.get('sifre')

        if esit(kullanici_adi, os.getenv('ADMIN_USER')) and esit(sifre, os.getenv('ADMIN_PASSWORD')):
            session['logged_in'] = True
            return redirect(url_for('index'))
        else:
            return render_template('login.html', hata="Hatalı kullanıcı adı veya şifre!")

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    return redirect(url_for('login'))


# --- ANA SAYFA (DASHBOARD) ---
@app.route('/')
def index():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    toplam_personel = Personel.query.filter_by(is_active=True).count()
    bugun_baslangic = datetime.combine(date.today(), datetime.min.time())

    bugunku_hareketler = Hareket.query.filter(Hareket.islem_zamani >= bugun_baslangic).all()
    bugun_giren_idler = set([h.personel_id for h in bugunku_hareketler])
    bugun_giris = len(bugun_giren_idler)

    bugunun_tarihi = date.today()
    izinli_personel = Izin.query.filter(
        Izin.baslangic_tarihi <= bugunun_tarihi,
        Izin.bitis_tarihi >= bugunun_tarihi,
        Izin.is_active == True
    ).count()

    gec_giris_sayisi = 0
    erken_cikis_sayisi = 0
    gec_cikis_sayisi = 0

    for pid in bugun_giren_idler:
        personel = Personel.query.get(pid)
        if personel and personel.vardiya:
            m_bas = personel.vardiya.baslangic_saati
            m_bit = personel.vardiya.bitis_saati
        else:
            m_bas = time(8, 30, 0)
            m_bit = time(17, 30, 0)

        gece_vardiyasi = True if m_bit < m_bas else False

        gunluk_okutmalar = Hareket.query.filter(
            Hareket.personel_id == pid,
            Hareket.islem_zamani >= bugun_baslangic
        ).order_by(Hareket.islem_zamani.asc()).all()

        giris_hareketleri = [h for h in gunluk_okutmalar if
                             "giriş" in str(h.cihaz.cihaz_adi).replace("İ", "i").replace("I", "ı").lower() or
                             "giris" in str(h.cihaz.cihaz_adi).replace("İ", "i").replace("I", "ı").lower() or
                             "giriş" in str(h.cihaz.konum).replace("İ", "i").replace("I", "ı").lower() or
                             "giris" in str(h.cihaz.konum).replace("İ", "i").replace("I", "ı").lower()]

        cikis_hareketleri = [h for h in gunluk_okutmalar if
                             "çıkış" in str(h.cihaz.cihaz_adi).replace("İ", "i").replace("I", "ı").lower() or
                             "cikis" in str(h.cihaz.cihaz_adi).replace("İ", "i").replace("I", "ı").lower() or
                             "çıkış" in str(h.cihaz.konum).replace("İ", "i").replace("I", "ı").lower() or
                             "cikis" in str(h.cihaz.konum).replace("İ", "i").replace("I", "ı").lower()]

        if len(giris_hareketleri) > 0:
            ilk_giris_saati = giris_hareketleri[0].islem_zamani.time()
            if ilk_giris_saati > m_bas:
                gec_giris_sayisi += 1

        if len(cikis_hareketleri) > 0:
            son_cikis_saati = cikis_hareketleri[-1].islem_zamani.time()
            m_bit_dakika = m_bit.hour * 60 + m_bit.minute
            cikis_dakika = son_cikis_saati.hour * 60 + son_cikis_saati.minute
            fark_dakika = cikis_dakika - m_bit_dakika

            if gece_vardiyasi:
                if son_cikis_saati < m_bit or son_cikis_saati > m_bas:
                    erken_cikis_sayisi += 1
                elif son_cikis_saati > m_bit and son_cikis_saati < m_bas:
                    if fark_dakika > 15:  # 15 dakika tolerans
                        gec_cikis_sayisi += 1
            else:
                if son_cikis_saati < m_bit:
                    erken_cikis_sayisi += 1
                elif son_cikis_saati > m_bit:
                    if fark_dakika > 15:  # 15 dakika tolerans
                        gec_cikis_sayisi += 1

    son_hareketler = Hareket.query.order_by(Hareket.islem_zamani.desc()).limit(5).all()
    for h in son_hareketler:
        saat = h.islem_zamani.time()
        cihaz_metin = (str(h.cihaz.cihaz_adi) + " " + str(h.cihaz.konum)).replace("İ", "i").replace("I", "ı").lower()

        if h.personel.vardiya:
            m_bas = h.personel.vardiya.baslangic_saati
            m_bit = h.personel.vardiya.bitis_saati
        else:
            m_bas = time(8, 30, 0)
            m_bit = time(17, 30, 0)

        gece_vardiyasi = True if m_bit < m_bas else False

        if "giriş" in cihaz_metin or "giris" in cihaz_metin:
            if saat > m_bas:
                h.durum_metni = "Geç Giriş"
                h.durum_renk = "danger"
            else:
                h.durum_metni = "Zamanında Giriş"
                h.durum_renk = "success"
        elif "çıkış" in cihaz_metin or "cikis" in cihaz_metin:
            m_bit_dakika = m_bit.hour * 60 + m_bit.minute
            cikis_dakika = saat.hour * 60 + saat.minute
            fark_dakika = cikis_dakika - m_bit_dakika

            if gece_vardiyasi:
                if saat < m_bit or saat > m_bas:
                    h.durum_metni = "Erken Çıkış"
                    h.durum_renk = "warning"
                else:
                    if 0 <= fark_dakika <= 15:
                        h.durum_metni = "Zamanında Çıkış"
                        h.durum_renk = "success"
                    elif fark_dakika > 15:
                        h.durum_metni = "Geç Çıkış (Fazla Mesai)"
                        h.durum_renk = "info"
                    else:
                        h.durum_metni = "Zamanında Çıkış"
                        h.durum_renk = "success"
            else:
                if saat < m_bit:
                    h.durum_metni = "Erken Çıkış"
                    h.durum_renk = "warning"
                elif saat > m_bit:
                    if fark_dakika <= 15:
                        h.durum_metni = "Zamanında Çıkış"
                        h.durum_renk = "success"
                    else:
                        h.durum_metni = "Geç Çıkış (Fazla Mesai)"
                        h.durum_renk = "info"
                else:
                    h.durum_metni = "Zamanında Çıkış"
                    h.durum_renk = "success"
        else:
            h.durum_metni = "Başarılı"
            h.durum_renk = "secondary"

    aktif_birimler = Birim.query.filter_by(is_active=True).all()
    birim_adlari = []
    birim_personel_sayilari = []

    for b in aktif_birimler:
        birim_adlari.append(b.birim_adi)
        sayi = Personel.query.filter_by(birim_id=b.id, is_active=True).count()
        birim_personel_sayilari.append(sayi)

    return render_template('index.html',
                           t_personel=toplam_personel,
                           b_giris=bugun_giris,
                           i_personel=izinli_personel,
                           g_giris=gec_giris_sayisi,
                           e_cikis=erken_cikis_sayisi,
                           gc_cikis=gec_cikis_sayisi,
                           son_hareketler=son_hareketler,
                           birim_adlari=birim_adlari,
                           birim_personel_sayilari=birim_personel_sayilari)


# --- BİRİM YÖNETİMİ ---
@app.route('/birimler', methods=['GET', 'POST'])
def birimler():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    if request.method == 'POST':
        yeni_birim_adi = request.form.get('birim_adi')
        if yeni_birim_adi:
            mevcut_birim = Birim.query.filter_by(birim_adi=yeni_birim_adi, is_active=True).first()
            if mevcut_birim:
                flash(f"'{yeni_birim_adi}' zaten sistemde kayıtlı!", "warning")
            else:
                yeni_birim = Birim(birim_adi=yeni_birim_adi)
                db.session.add(yeni_birim)
                db.session.commit()
                flash(f"'{yeni_birim_adi}' başarıyla eklendi.", "success")
            return redirect(url_for('birimler'))

    aktif_birimler = Birim.query.filter_by(is_active=True).order_by(Birim.id.asc()).all()
    return render_template('birimler.html', birimler=aktif_birimler)


@app.route('/birim_guncelle/<int:id>', methods=['POST'])
def birim_guncelle(id):
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    birim = Birim.query.get_or_404(id)
    yeni_ad = request.form.get('birim_adi')
    if yeni_ad:
        eski_ad = birim.birim_adi
        birim.birim_adi = yeni_ad
        db.session.commit()
        flash(f"'{eski_ad}' birimi, '{yeni_ad}' olarak güncellendi.", "info")

    return redirect(url_for('birimler'))


@app.route('/birim_sil/<int:id>', methods=['POST'])
def birim_sil(id):
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    birim = Birim.query.get_or_404(id)
    silinen_ad = birim.birim_adi
    birim.is_active = False
    db.session.commit()
    flash(f"'{silinen_ad}' birimi sistemden silindi.", "danger")
    return redirect(url_for('birimler'))


# --- VARDİYA YÖNETİMİ ---
@app.route('/vardiyalar', methods=['GET', 'POST'])
def vardiyalar():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    if request.method == 'POST':
        vardiya_adi = request.form.get('vardiya_adi')
        bas_saat = request.form.get('baslangic_saati')
        bit_saat = request.form.get('bitis_saati')

        if vardiya_adi and bas_saat and bit_saat:
            baslangic_obj = datetime.strptime(bas_saat, '%H:%M').time()
            bitis_obj = datetime.strptime(bit_saat, '%H:%M').time()

            yeni_vardiya = Vardiya(vardiya_adi=vardiya_adi, baslangic_saati=baslangic_obj, bitis_saati=bitis_obj)
            db.session.add(yeni_vardiya)
            db.session.commit()
            flash(f"'{vardiya_adi}' vardiyası başarıyla eklendi.", "success")
        return redirect(url_for('vardiyalar'))

    aktif_vardiyalar = Vardiya.query.filter_by(is_active=True).order_by(Vardiya.id.asc()).all()
    return render_template('vardiyalar.html', vardiyalar=aktif_vardiyalar)


@app.route('/vardiya_sil/<int:id>', methods=['POST'])
def vardiya_sil(id):
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    vardiya = Vardiya.query.get_or_404(id)
    silinen_ad = vardiya.vardiya_adi
    vardiya.is_active = False
    db.session.commit()
    flash(f"'{silinen_ad}' vardiyası sistemden silindi.", "danger")
    return redirect(url_for('vardiyalar'))


# --- PERSONEL YÖNETİMİ ---
@app.route('/personeller', methods=['GET', 'POST'])
def personeller():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    if request.method == 'POST':
        tc_no = request.form.get('tc_no')
        ad_soyad = request.form.get('ad_soyad')
        unvan = request.form.get('unvan')
        gorevi = request.form.get('gorevi')
        telefon = request.form.get('telefon')
        eposta = request.form.get('eposta')
        birim_id = request.form.get('birim_id')
        vardiya_id = request.form.get('vardiya_id')

        if not re.match(r'^\d{11}$', tc_no):
            flash("TC Kimlik Numarası sadece rakamlardan oluşmalı ve tam 11 hane olmalıdır!", "danger")
            return redirect(url_for('personeller'))

        if telefon and not re.match(r'^[0-9\s]{10,15}$', telefon):
            flash("Geçersiz telefon numarası formatı girdiniz!", "danger")
            return redirect(url_for('personeller'))

        mevcut_personel = Personel.query.filter_by(tc_no=tc_no, is_active=True).first()
        if mevcut_personel:
            flash(f"Bu TC kimlik numarasına ({tc_no}) sahip aktif bir personel zaten var!", "warning")
        else:
            qr_veri = f"AKSU-PDKS-{secrets.token_urlsafe(16)}"  # tahmin edilemez, TC içermez
            yeni_personel = Personel(
                tc_no=tc_no, ad_soyad=ad_soyad, unvan=unvan, gorevi=gorevi,
                telefon=telefon, eposta=eposta, birim_id=birim_id, vardiya_id=vardiya_id or None,
                qr_kod_verisi=qr_veri
            )
            db.session.add(yeni_personel)
            db.session.commit()
            flash(f"'{ad_soyad}' isimli personel başarıyla eklendi.", "success")

        return redirect(url_for('personeller'))

    aktif_personeller = Personel.query.filter_by(is_active=True).order_by(Personel.id.asc()).all()
    aktif_birimler = Birim.query.filter_by(is_active=True).all()
    aktif_vardiyalar = Vardiya.query.filter_by(is_active=True).all()
    return render_template('personeller.html', personeller=aktif_personeller, birimler=aktif_birimler,
                           vardiyalar=aktif_vardiyalar)


@app.route('/personel_guncelle/<int:id>', methods=['POST'])
def personel_guncelle(id):
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    personel = Personel.query.get_or_404(id)
    personel.ad_soyad = request.form.get('ad_soyad')
    personel.birim_id = request.form.get('birim_id')
    personel.vardiya_id = request.form.get('vardiya_id') or None
    personel.unvan = request.form.get('unvan')
    personel.gorevi = request.form.get('gorevi')
    personel.telefon = request.form.get('telefon')
    personel.eposta = request.form.get('eposta')

    yeni_qr_veri = request.form.get('qr_kod_verisi')
    if yeni_qr_veri:
        personel.qr_kod_verisi = yeni_qr_veri

    db.session.commit()
    flash(f"'{personel.ad_soyad}' isimli personelin bilgileri başarıyla güncellendi.", "info")
    return redirect(url_for('personeller'))


@app.route('/personel_sil/<int:id>', methods=['POST'])
def personel_sil(id):
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    personel = Personel.query.get_or_404(id)
    silinen_ad = personel.ad_soyad
    personel.is_active = False
    db.session.commit()
    flash(f"'{silinen_ad}' isimli personel sistemden silindi.", "danger")
    return redirect(url_for('personeller'))


@app.route('/personel_qr/<int:id>')
def personel_qr(id):
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    personel = Personel.query.get_or_404(id)
    qr = qrcode.QRCode(version=1, box_size=4, border=1)
    qr.add_data(personel.qr_kod_verisi)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    img_io = io.BytesIO()
    img.save(img_io, 'PNG')
    img_io.seek(0)
    return send_file(img_io, mimetype='image/png')


# --- CİHAZ YÖNETİMİ ---
@app.route('/cihazlar', methods=['GET', 'POST'])
def cihazlar():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    if request.method == 'POST':
        cihaz_adi = request.form.get('cihaz_adi')
        cihaz_tipi = request.form.get('cihaz_tipi')
        ip_adresi = request.form.get('ip_adresi')
        mac_adresi = request.form.get('mac_adresi')
        konum = request.form.get('konum')

        ip_sablonu = r'^(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)$'
        if not re.match(ip_sablonu, ip_adresi):
            flash("Geçersiz bir IP adresi formatı girdiniz!", "danger")
            return redirect(url_for('cihazlar'))

        mac_sablonu = r'^([0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})$'
        if not re.match(mac_sablonu, mac_adresi):
            flash("Geçersiz MAC adresi formatı girdiniz!", "danger")
            return redirect(url_for('cihazlar'))

        mevcut_cihaz = Cihaz.query.filter((Cihaz.ip_adresi == ip_adresi) | (Cihaz.mac_adresi == mac_adresi)).filter_by(
            is_active=True).first()
        if mevcut_cihaz:
            flash("Bu IP veya MAC adresine sahip aktif bir cihaz zaten var!", "warning")
        else:
            yeni_cihaz = Cihaz(cihaz_adi=cihaz_adi, cihaz_tipi=cihaz_tipi, ip_adresi=ip_adresi, mac_adresi=mac_adresi,
                               konum=konum)
            db.session.add(yeni_cihaz)
            db.session.commit()
            flash(f"'{cihaz_adi}' başarıyla sisteme tanımlandı.", "success")

        return redirect(url_for('cihazlar'))

    aktif_cihazlar = Cihaz.query.filter_by(is_active=True).order_by(Cihaz.id.asc()).all()
    return render_template('cihazlar.html', cihazlar=aktif_cihazlar)


@app.route('/cihaz_sil/<int:id>', methods=['POST'])
def cihaz_sil(id):
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    cihaz = Cihaz.query.get_or_404(id)
    silinen_ad = cihaz.cihaz_adi
    cihaz.is_active = False
    db.session.commit()
    flash(f"'{silinen_ad}' sistemden kaldırıldı.", "danger")
    return redirect(url_for('cihazlar'))


@app.route('/cihaz_ping/<int:id>')
def cihaz_ping(id):
    if not session.get('logged_in'):
        return jsonify({'error': 'Yetkisiz erişim'}), 401

    cihaz = Cihaz.query.get_or_404(id)
    ip = cihaz.ip_adresi

    param = '-n' if platform.system().lower() == 'windows' else '-c'
    timeout_param = '-w' if platform.system().lower() == 'windows' else '-W'
    timeout_val = '1000' if platform.system().lower() == 'windows' else '1'

    command = ['ping', param, '1', timeout_param, timeout_val, ip]

    try:
        response = subprocess.call(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if response == 0:
            return jsonify({'durum': 'cevrimici'})
        else:
            return jsonify({'durum': 'cevrimdisi'})
    except Exception:
        return jsonify({'durum': 'cevrimdisi'})


# --- PDKS API (DONANIMDAN VERİ ALMA NOKTASI VE GÜVENLİK KATMANI) ---
@app.route('/api/kart_okut', methods=['POST'])
def api_kart_okut():
    # 1. API GÜVENLİK KONTROLÜ
    api_key = request.headers.get('X-API-KEY')
    # Donanım cihazı anahtarla, web turnikesi ise yönetici oturumuyla doğrulanır.
    if not (session.get('logged_in') or esit(api_key, os.getenv('PDKS_API_KEY'))):
        return jsonify({'durum': 'hata', 'mesaj': 'Yetkisiz donanım erişimi reddedildi!'}), 401

    # 2. Veri İşleme
    veri = request.get_json()
    if not veri:
        return jsonify({'durum': 'hata', 'mesaj': 'Geçersiz veri formatı'}), 400

    qr_veri = veri.get('qr_veri')
    cihaz_ip = veri.get('cihaz_ip')
    foto_base64 = veri.get('foto_base64')

    cihaz = Cihaz.query.filter_by(ip_adresi=cihaz_ip, is_active=True).first()
    if not cihaz:
        return jsonify({'durum': 'hata', 'mesaj': 'Tanımsız veya pasif cihaz tespiti!'}), 403

    personel = Personel.query.filter_by(qr_kod_verisi=qr_veri, is_active=True).first()
    if not personel:
        return jsonify({'durum': 'hata', 'mesaj': 'Geçersiz veya yetkisiz kart!'}), 401

    # YENİ EKLENEN: 30 Saniye Cooldown Kontrolü (Spam Engeli)
    son_hareket = Hareket.query.filter_by(personel_id=personel.id).order_by(Hareket.islem_zamani.desc()).first()
    if son_hareket:
        gecen_sure = (datetime.now() - son_hareket.islem_zamani).total_seconds()
        if gecen_sure < 30:
            return jsonify({'durum': 'hata', 'mesaj': 'Çok hızlı okutma yapıldı! Lütfen bekleyin.'}), 400

    # 3. Görsel Kanıtı (Base64) Çözüp Kaydetme
    foto_dosya_adi = None
    if foto_base64:
        try:
            if ',' in foto_base64:
                foto_base64 = foto_base64.split(',')[1]

            foto_data = base64.b64decode(foto_base64)
            if not foto_data.startswith((b'\xff\xd8\xff', b'\x89PNG')):
                raise ValueError('Gecersiz resim')
            zaman_damgasi = datetime.now().strftime("%Y%m%d_%H%M%S")
            foto_dosya_adi = f"kanit_{personel.id}_{zaman_damgasi}.jpg"
            dosya_yolu = os.path.join(UPLOAD_FOLDER, foto_dosya_adi)

            with open(dosya_yolu, "wb") as f:
                f.write(foto_data)
        except Exception as e:
            print("Kanıt fotoğrafı kaydedilemedi:", e)

    yeni_hareket = Hareket(personel_id=personel.id, cihaz_id=cihaz.id, kanit_foto=foto_dosya_adi)
    db.session.add(yeni_hareket)
    db.session.commit()

    return jsonify({
        'durum': 'basarili',
        'mesaj': 'Gecis Onaylandi',
        'ad_soyad': personel.ad_soyad
    }), 200


# --- HAREKET DÖKÜMÜ (LOG İZLEME EKRANI) ---
@app.route('/hareketler')
def hareketler():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    hareket_listesi = Hareket.query.order_by(Hareket.islem_zamani.desc()).all()

    for h in hareket_listesi:
        saat = h.islem_zamani.time()
        cihaz_adi = str(h.cihaz.cihaz_adi).replace("İ", "i").replace("I", "ı").lower()
        konum = str(h.cihaz.konum).replace("İ", "i").replace("I", "ı").lower()
        cihaz_metin = cihaz_adi + " " + konum

        if h.personel.vardiya:
            m_bas = h.personel.vardiya.baslangic_saati
            m_bit = h.personel.vardiya.bitis_saati
        else:
            m_bas = time(8, 30, 0)
            m_bit = time(17, 30, 0)

        gece_vardiyasi = True if m_bit < m_bas else False

        if "giriş" in cihaz_metin or "giris" in cihaz_metin:
            if saat > m_bas:
                h.durum_metni = "Geç Giriş"
            else:
                h.durum_metni = "Zamanında Giriş"
        elif "çıkış" in cihaz_metin or "cikis" in cihaz_metin:
            m_bit_dakika = m_bit.hour * 60 + m_bit.minute
            cikis_dakika = saat.hour * 60 + saat.minute
            fark_dakika = cikis_dakika - m_bit_dakika

            if gece_vardiyasi:
                if saat < m_bit or saat > m_bas:
                    h.durum_metni = "Erken Çıkış"
                else:
                    if 0 <= fark_dakika <= 15:
                        h.durum_metni = "Zamanında Çıkış"
                    elif fark_dakika > 15:
                        h.durum_metni = "Geç Çıkış (Fazla Mesai)"
                    else:
                        h.durum_metni = "Zamanında Çıkış"
            else:
                if saat < m_bit:
                    h.durum_metni = "Erken Çıkış"
                elif saat > m_bit:
                    if fark_dakika <= 15:
                        h.durum_metni = "Zamanında Çıkış"
                    else:
                        h.durum_metni = "Geç Çıkış (Fazla Mesai)"
                else:
                    h.durum_metni = "Zamanında Çıkış"
        else:
            h.durum_metni = "Başarılı"

    return render_template('hareketler.html', hareketler=hareket_listesi)


# --- SANAL TURNİKE (WEB KAMERA İLE QR OKUMA) ---
@app.route('/sanal_turnike')
def sanal_turnike():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    aktif_cihazlar = Cihaz.query.filter_by(is_active=True).all()
    return render_template('sanal_turnike.html', cihazlar=aktif_cihazlar)


# --- RAPORLAR MODÜLÜ (DİNAMİK VARDİYA DESTEKLİ) ---
@app.route('/raporlar', methods=['GET', 'POST'])
def raporlar():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    personeller = Personel.query.filter_by(is_active=True).all()
    hareket_listesi = []

    bugun = date.today()
    baslangic = request.form.get('baslangic_tarihi') or bugun.replace(day=1).strftime('%Y-%m-%d')
    bitis = request.form.get('bitis_tarihi') or bugun.strftime('%Y-%m-%d')
    secilen_personel_id = request.form.get('personel_id')

    baslangic_date = datetime.strptime(baslangic, '%Y-%m-%d')
    bitis_date = datetime.strptime(bitis, '%Y-%m-%d').replace(hour=23, minute=59, second=59)

    sorgu = Hareket.query.filter(
        Hareket.islem_zamani >= baslangic_date,
        Hareket.islem_zamani <= bitis_date
    )

    if secilen_personel_id and secilen_personel_id != 'all':
        sorgu = sorgu.filter(Hareket.personel_id == secilen_personel_id)

    hareket_listesi = sorgu.order_by(Hareket.islem_zamani.asc()).all()

    toplam_gec_giris = 0
    toplam_erken_cikis = 0
    toplam_mesai_dakika = 0

    gunluk_kayitlar = {}

    for h in hareket_listesi:
        saat = h.islem_zamani.time()
        gun = h.islem_zamani.date()
        pid = h.personel_id

        if h.personel.vardiya:
            m_bas = h.personel.vardiya.baslangic_saati
            m_bit = h.personel.vardiya.bitis_saati
        else:
            m_bas = time(8, 30, 0)
            m_bit = time(17, 30, 0)

        gece_vardiyasi = True if m_bit < m_bas else False

        # YENİ: Gece Vardiyası Gün Bölünmesi Hatası Çözümü
        if gece_vardiyasi and saat < m_bas:
            gun = gun - timedelta(days=1)

        anahtar = (gun, pid)

        if anahtar not in gunluk_kayitlar:
            gunluk_kayitlar[anahtar] = {'girisler': [], 'cikislar': [], 'personel': h.personel}

        cihaz_metin = (str(h.cihaz.cihaz_adi) + " " + str(h.cihaz.konum)).replace("İ", "i").replace("I", "ı").lower()
        if "giriş" in cihaz_metin or "giris" in cihaz_metin:
            gunluk_kayitlar[anahtar]['girisler'].append(h.islem_zamani)
            h.durum_metni = "Geç Giriş" if saat > m_bas else "Zamanında Giriş"
        elif "çıkış" in cihaz_metin or "cikis" in cihaz_metin:
            gunluk_kayitlar[anahtar]['cikislar'].append(h.islem_zamani)
            m_bit_dakika = m_bit.hour * 60 + m_bit.minute
            cikis_dakika = saat.hour * 60 + saat.minute
            fark_dakika = cikis_dakika - m_bit_dakika

            if gece_vardiyasi:
                if saat < m_bit or saat > m_bas:
                    h.durum_metni = "Erken Çıkış"
                else:
                    if 0 <= fark_dakika <= 15:
                        h.durum_metni = "Zamanında Çıkış"
                    elif fark_dakika > 15:
                        h.durum_metni = "Geç Çıkış (Fazla Mesai)"
                    else:
                        h.durum_metni = "Zamanında Çıkış"
            else:
                if saat < m_bit:
                    h.durum_metni = "Erken Çıkış"
                elif saat > m_bit:
                    if fark_dakika <= 15:
                        h.durum_metni = "Zamanında Çıkış"
                    else:
                        h.durum_metni = "Geç Çıkış (Fazla Mesai)"
                else:
                    h.durum_metni = "Zamanında Çıkış"
        else:
            h.durum_metni = "Başarılı"

    for anahtar, kayit in gunluk_kayitlar.items():
        personel = kayit['personel']
        if personel.vardiya:
            m_bas = personel.vardiya.baslangic_saati
            m_bit = personel.vardiya.bitis_saati
        else:
            m_bas = time(8, 30, 0)
            m_bit = time(17, 30, 0)

        gece_vardiyasi = True if m_bit < m_bas else False

        if kayit['girisler']:
            ilk_giris = min(kayit['girisler'])
            if ilk_giris.time() > m_bas:
                toplam_gec_giris += 1

        if kayit['cikislar']:
            son_cikis = max(kayit['cikislar'])
            if gece_vardiyasi:
                if son_cikis.time() < m_bit or son_cikis.time() > m_bas:
                    toplam_erken_cikis += 1
            else:
                if son_cikis.time() < m_bit:
                    toplam_erken_cikis += 1

        if kayit['girisler'] and kayit['cikislar']:
            ilk_giris = min(kayit['girisler'])
            son_cikis = max(kayit['cikislar'])
            fark = son_cikis - ilk_giris
            toplam_mesai_dakika += fark.total_seconds() / 60

    toplam_mesai_saat = round(toplam_mesai_dakika / 60, 1)

    toplam_izin_gunu = 0
    if secilen_personel_id and secilen_personel_id != 'all':
        izinler = Izin.query.filter(
            Izin.personel_id == secilen_personel_id,
            Izin.baslangic_tarihi <= bitis_date.date(),
            Izin.bitis_tarihi >= baslangic_date.date(),
            Izin.is_active == True
        ).all()

        for izn in izinler:
            k_bas = max(izn.baslangic_tarihi, baslangic_date.date())
            k_bit = min(izn.bitis_tarihi, bitis_date.date())

            fark = (k_bit - k_bas).days + 1
            if fark > 0:
                toplam_izin_gunu += fark

    istatistikler = {
        'gec_giris_gun': toplam_gec_giris,
        'erken_cikis_gun': toplam_erken_cikis,
        'toplam_saat': toplam_mesai_saat,
        'izinli_gun': toplam_izin_gunu
    }

    hareket_listesi.reverse()

    return render_template('raporlar.html',
                           hareketler=hareket_listesi,
                           personeller=personeller,
                           baslangic=baslangic,
                           bitis=bitis,
                           secilen_personel=secilen_personel_id,
                           istatistikler=istatistikler)


# --- EXCEL (CSV) RAPOR İNDİRME (DİNAMİK VARDİYA DESTEKLİ) ---
@app.route('/rapor_indir', methods=['POST'])
def rapor_indir():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    bugun = date.today()
    baslangic = request.form.get('baslangic_tarihi') or bugun.replace(day=1).strftime('%Y-%m-%d')
    bitis = request.form.get('bitis_tarihi') or bugun.strftime('%Y-%m-%d')
    secilen_personel_id = request.form.get('personel_id')

    baslangic_date = datetime.strptime(baslangic, '%Y-%m-%d')
    bitis_date = datetime.strptime(bitis, '%Y-%m-%d').replace(hour=23, minute=59, second=59)

    sorgu = Hareket.query.filter(
        Hareket.islem_zamani >= baslangic_date,
        Hareket.islem_zamani <= bitis_date
    )

    if secilen_personel_id and secilen_personel_id != 'all':
        sorgu = sorgu.filter(Hareket.personel_id == secilen_personel_id)

    hareket_listesi = sorgu.order_by(Hareket.islem_zamani.asc()).all()

    csv_data = '\ufeff'
    csv_data += 'Tarih / Saat;Personel Adi;Birim;Gecis Yapilan Cihaz;Durum\n'

    for h in hareket_listesi:
        saat = h.islem_zamani.time()
        cihaz_adi = str(h.cihaz.cihaz_adi).replace("İ", "i").replace("I", "ı").lower()
        konum = str(h.cihaz.konum).replace("İ", "i").replace("I", "ı").lower()
        cihaz_metin = cihaz_adi + " " + konum

        if h.personel.vardiya:
            m_bas = h.personel.vardiya.baslangic_saati
            m_bit = h.personel.vardiya.bitis_saati
        else:
            m_bas = time(8, 30, 0)
            m_bit = time(17, 30, 0)

        gece_vardiyasi = True if m_bit < m_bas else False

        if "giriş" in cihaz_metin or "giris" in cihaz_metin:
            durum = "Gec Giris" if saat > m_bas else "Zamaninda Giris"
        elif "çıkış" in cihaz_metin or "cikis" in cihaz_metin:
            m_bit_dakika = m_bit.hour * 60 + m_bit.minute
            cikis_dakika = saat.hour * 60 + saat.minute
            fark_dakika = cikis_dakika - m_bit_dakika

            if gece_vardiyasi:
                if saat < m_bit or saat > m_bas:
                    durum = "Erken Cikis"
                else:
                    if 0 <= fark_dakika <= 15:
                        durum = "Zamaninda Cikis"
                    elif fark_dakika > 15:
                        durum = "Gec Cikis (Fazla Mesai)"
                    else:
                        durum = "Zamaninda Cikis"
            else:
                if saat < m_bit:
                    durum = "Erken Cikis"
                elif saat > m_bit:
                    if fark_dakika <= 15:
                        durum = "Zamaninda Cikis"
                    else:
                        durum = "Gec Cikis (Fazla Mesai)"
                else:
                    durum = "Zamaninda Cikis"
        else:
            durum = "Basarili"

        tarih_saat = h.islem_zamani.strftime('%d.%m.%Y - %H:%M:%S')
        personel_adi = h.personel.ad_soyad
        birim = h.personel.birim.birim_adi if h.personel.birim else '-'
        cihaz = h.cihaz.cihaz_adi

        csv_data += ";".join(_csv_hucre(x) for x in (tarih_saat, personel_adi, birim, cihaz, durum)) + "\n"

    return Response(csv_data, mimetype='text/csv',
                    headers={"Content-Disposition": "attachment; filename=PDKS_Aylik_Rapor.csv"})


# --- TOPLU KİMLİK KARTI YAZDIRMA MODÜLÜ ---
@app.route('/kimlik_kartlari')
def kimlik_kartlari():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    aktif_personeller = Personel.query.filter_by(is_active=True).order_by(Personel.ad_soyad.asc()).all()
    return render_template('kimlik_kartlari.html', personeller=aktif_personeller)


# --- İZİN VE MAZERET YÖNETİMİ ---
@app.route('/izinler', methods=['GET', 'POST'])
def izinler():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    if request.method == 'POST':
        personel_id = request.form.get('personel_id')
        izin_turu = request.form.get('izin_turu')
        baslangic = request.form.get('baslangic_tarihi')
        bitis = request.form.get('bitis_tarihi')
        aciklama = request.form.get('aciklama')

        if personel_id and baslangic and bitis:
            bas_tarih = datetime.strptime(baslangic, '%Y-%m-%d').date()
            bit_tarih = datetime.strptime(bitis, '%Y-%m-%d').date()

            if bit_tarih < bas_tarih:
                flash("Bitiş tarihi, başlangıç tarihinden önce olamaz!", "danger")
                return redirect(url_for('izinler'))

            yeni_izin = Izin(
                personel_id=personel_id,
                izin_turu=izin_turu,
                baslangic_tarihi=bas_tarih,
                bitis_tarihi=bit_tarih,
                aciklama=aciklama
            )
            db.session.add(yeni_izin)
            db.session.commit()
            flash("İzin kaydı başarıyla oluşturuldu.", "success")
            return redirect(url_for('izinler'))

    aktif_izinler = Izin.query.filter_by(is_active=True).order_by(Izin.baslangic_tarihi.desc()).all()
    aktif_personeller = Personel.query.filter_by(is_active=True).order_by(Personel.ad_soyad.asc()).all()

    return render_template('izinler.html', izinler=aktif_izinler, personeller=aktif_personeller)


@app.route('/izin_sil/<int:id>', methods=['POST'])
def izin_sil(id):
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    izin = Izin.query.get_or_404(id)
    izin.is_active = False  # Soft delete
    db.session.commit()
    flash("İzin kaydı sistemden iptal edildi.", "info")
    return redirect(url_for('izinler'))


if __name__ == '__main__':
    app.run(debug=os.getenv('FLASK_DEBUG') == '1')