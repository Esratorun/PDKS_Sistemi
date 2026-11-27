from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()


class Birim(db.Model):
    __tablename__ = 'birimler'

    id = db.Column(db.Integer, primary_key=True)
    birim_adi = db.Column(db.String(100), nullable=False)
    olusturulma_tarihi = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)

    personeller = db.relationship('Personel', backref='birim', lazy=True)


class Vardiya(db.Model):
    __tablename__ = 'vardiyalar'

    id = db.Column(db.Integer, primary_key=True)
    vardiya_adi = db.Column(db.String(100), nullable=False)
    baslangic_saati = db.Column(db.Time, nullable=False)
    bitis_saati = db.Column(db.Time, nullable=False)
    is_active = db.Column(db.Boolean, default=True)

    personeller = db.relationship('Personel', backref='vardiya', lazy=True)


class Personel(db.Model):
    __tablename__ = 'personeller'

    id = db.Column(db.Integer, primary_key=True)
    tc_no = db.Column(db.String(11), unique=True, nullable=False)
    ad_soyad = db.Column(db.String(100), nullable=False)
    unvan = db.Column(db.String(100))
    gorevi = db.Column(db.String(100))
    telefon = db.Column(db.String(11))
    eposta = db.Column(db.String(100))
    qr_kod_verisi = db.Column(db.String(255), unique=True, nullable=False)
    is_active = db.Column(db.Boolean, default=True)

    vardiya_id = db.Column(db.Integer, db.ForeignKey('vardiyalar.id'), nullable=True)
    birim_id = db.Column(db.Integer, db.ForeignKey('birimler.id'))

    loglar = db.relationship('GirisCikis', backref='personel_kayit', lazy=True)


class GirisCikis(db.Model):
    __tablename__ = 'giris_cikis'

    id = db.Column(db.Integer, primary_key=True)
    personel_id = db.Column(db.Integer, db.ForeignKey('personeller.id'))
    tarih = db.Column(db.Date, default=datetime.utcnow)
    giris_saati = db.Column(db.DateTime)
    cikis_saati = db.Column(db.DateTime)
    toplam_sure = db.Column(db.Float)


class Cihaz(db.Model):
    __tablename__ = 'cihazlar'

    id = db.Column(db.Integer, primary_key=True)
    cihaz_adi = db.Column(db.String(100), nullable=False)
    cihaz_tipi = db.Column(db.String(50), nullable=False)
    ip_adresi = db.Column(db.String(15), nullable=False, unique=True)
    mac_adresi = db.Column(db.String(17), nullable=False, unique=True)
    konum = db.Column(db.String(200))
    is_active = db.Column(db.Boolean, default=True)


# --- HAREKET (GİRİŞ/ÇIKIŞ LOGLARI) MODELİ ---
class Hareket(db.Model):
    __tablename__ = 'hareketler'

    id = db.Column(db.Integer, primary_key=True)
    personel_id = db.Column(db.Integer, db.ForeignKey('personeller.id'), nullable=False)
    cihaz_id = db.Column(db.Integer, db.ForeignKey('cihazlar.id'), nullable=False)
    islem_zamani = db.Column(db.DateTime, default=datetime.now)

    # YENİ EKLENEN SÜTUN: Kameradan çekilen fotoğrafın dosya adı
    kanit_foto = db.Column(db.String(255), nullable=True)

    personel = db.relationship('Personel', backref=db.backref('hareketler', lazy=True))
    cihaz = db.relationship('Cihaz', backref=db.backref('hareketler', lazy=True))


class Izin(db.Model):
    __tablename__ = 'izinler'

    id = db.Column(db.Integer, primary_key=True)
    personel_id = db.Column(db.Integer, db.ForeignKey('personeller.id'), nullable=False)
    izin_turu = db.Column(db.String(50), nullable=False)
    baslangic_tarihi = db.Column(db.Date, nullable=False)
    bitis_tarihi = db.Column(db.Date, nullable=False)
    aciklama = db.Column(db.String(250), nullable=True)
    is_active = db.Column(db.Boolean, default=True)

    personel = db.relationship('Personel', backref=db.backref('izinler', lazy=True))