import psycopg2

try:
    # Veritabanına Flask olmadan, doğrudan en alt seviyeden bağlanıyoruz
    conn = psycopg2.connect(
        dbname="pdks_db",
        user="postgres",
        password="***SILINDI***",
        host="localhost",
        port="5432"
    )
    cur = conn.cursor()

    # Sütunu zorla ekleme komutu (Eğer yoksa ekler, varsa hata vermez)
    cur.execute("ALTER TABLE hareketler ADD COLUMN IF NOT EXISTS kanit_foto VARCHAR(255);")
    conn.commit()

    print("BÜYÜK BAŞARI! 'kanit_foto' sütunu veritabanına zorla eklendi.")

    cur.close()
    conn.close()
except Exception as e:
    print("Bir hata oluştu:", e)