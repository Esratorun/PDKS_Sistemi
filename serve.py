from waitress import serve
from app import app
from whitenoise import WhiteNoise
import socket
import os

# Uygulamanın statik dosyalarını WhiteNoise ile sunmasını sağlıyoruz
app.wsgi_app = WhiteNoise(app.wsgi_app, root=os.path.join(app.root_path, 'static'), prefix='static/')


def get_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))
        IP = s.getsockname()[0]
    except Exception:
        IP = '127.0.0.1'
    finally:
        s.close()
    return IP


if __name__ == '__main__':
    yerel_ip = get_ip()
    print("======================================================")
    print(" P.D.K.S CANLI SUNUCU BAŞLATILDI (ÜRETİM ORTAMI) ")
    print("======================================================")
    print(f" Sisteme şu adresten erişebilirsiniz: http://{yerel_ip}:8080")
    print("======================================================")

    serve(app, host='0.0.0.0', port=8080)