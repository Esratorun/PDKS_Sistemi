"""Ortak güvenlik yardımcıları."""
import hmac
import time
from collections import defaultdict
from urllib.parse import urlsplit

from flask import abort, request

_denemeler = defaultdict(list)


def esit(gelen, beklenen):
    """Beklenen değer tanımlı değilse her zaman False döner."""
    if not gelen or not beklenen:
        return False
    return hmac.compare_digest(str(gelen).encode(), str(beklenen).encode())


def koru(app, giris_uclari=("/login",), sinir=10, pencere=300):
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    @app.before_request
    def _kontrol():
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return
        kaynak = request.headers.get("Origin") or request.headers.get("Referer")
        if kaynak and urlsplit(kaynak).netloc != request.host:
            abort(403)  # başka siteden gönderilen istek (CSRF)
        if request.path in giris_uclari:
            simdi = time.time()
            liste = _denemeler[(request.remote_addr, request.path)]
            liste[:] = [t for t in liste if simdi - t < pencere]
            if len(liste) >= sinir:
                abort(429)
            liste.append(simdi)

    @app.after_request
    def _basliklar(cevap):
        cevap.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        cevap.headers.setdefault("X-Content-Type-Options", "nosniff")
        return cevap
