"""Pruebas funcionales, de interoperabilidad y de seguridad contra el sistema desplegado.

Se ejecutan contra BASE_URL (por defecto http://localhost:8080; en AWS la URL HTTPS).
Las contraseñas se leen de variables de entorno o del archivo .env local (nunca del código).
"""
import os
import time
from pathlib import Path

import httpx
import pytest

BASE = os.getenv("BASE_URL", "http://localhost:8080").rstrip("/")
API = f"{BASE}/api/v1"
EXTREMO = {"temperatura": 36, "humedad": 15, "viento": 45, "dias_sin_lluvia": 60}


def _secreto(nombre):
    if os.getenv(nombre):
        return os.environ[nombre]
    env = Path(__file__).resolve().parents[2] / ".env"
    for linea in env.read_text(encoding="utf-8").splitlines() if env.exists() else []:
        if linea.startswith(nombre + "="):
            return linea.split("=", 1)[1]
    pytest.skip(f"Falta {nombre}")


@pytest.fixture(scope="module")
def http():
    try:
        httpx.get(f"{API}/health", timeout=5, verify=True).raise_for_status()
    except httpx.HTTPError:
        pytest.skip(f"Sistema no disponible en {BASE}")
    with httpx.Client(timeout=20) as c:
        yield c


def _token(http, usuario, var):
    r = http.post(f"{API}/auth/login", data={"username": usuario, "password": _secreto(var)})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def analista(http):
    return _token(http, "analista", "ANALISTA_PASSWORD")


@pytest.fixture(scope="module")
def admin(http):
    return _token(http, "admin", "ADMIN_PASSWORD")


def test_login_valido_e_invalido(http, analista):  # CP-16
    assert analista["Authorization"].startswith("Bearer ")
    r = http.post(f"{API}/auth/login", data={"username": "analista", "password": "incorrecta"})
    assert r.status_code == 401


def test_endpoint_protegido_sin_token(http):  # CP-17
    assert http.get(f"{API}/comunas").status_code == 401


def test_rbac_alertas_solo_admin(http, analista, admin):  # CP-18
    assert http.get(f"{API}/alertas", headers=analista).status_code == 403
    assert http.get(f"{API}/alertas", headers=admin).status_code == 200


def test_flujo_completo_prediccion_y_persistencia(http, analista):  # CP-19
    r = http.post(f"{API}/riesgo", headers=analista, json={"comuna": "Quilpué", "variables": EXTREMO})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["nivel"] == "EXTREMO" and 0 < d["confianza"] <= 1
    assert len(d["explicacion"]) == 6 and d["recomendacion"]
    ids = [c["id"] for c in http.get(f"{API}/consultas?limite=20", headers=analista).json()]
    assert d["consulta_id"] in ids  # quedó persistida en PostgreSQL


def test_comuna_inexistente_404(http, analista):  # CP-20
    r = http.post(f"{API}/riesgo", headers=analista, json={"comuna": "Atlantis", "variables": EXTREMO})
    assert r.status_code == 404


def test_validacion_de_entrada_422(http, analista):  # CP-21
    r = http.post(f"{API}/riesgo", headers=analista,
                  json={"comuna": "Quilpué", "variables": EXTREMO | {"humedad": 180}})
    assert r.status_code == 422


def test_evento_rabbitmq_genera_alerta(http, analista, admin):  # CP-22 interoperabilidad asíncrona
    d = http.post(f"{API}/riesgo", headers=analista,
                  json={"comuna": "Limache", "variables": EXTREMO}).json()
    for _ in range(20):
        ids = [a["consulta_id"] for a in http.get(f"{API}/alertas?limite=50", headers=admin).json()]
        if d["consulta_id"] in ids:
            return
        time.sleep(0.5)
    pytest.fail("El worker no registró la alerta a partir del evento de RabbitMQ")


def test_clima_real_open_meteo(http, analista):  # CP-23
    r = http.post(f"{API}/riesgo", headers=analista, json={"comuna": "Valparaíso"})
    if r.status_code == 503:
        pytest.skip("Open-Meteo no disponible desde este entorno")
    assert r.status_code == 200
    assert r.json()["fuente_clima"].startswith("open-meteo")


def test_balanceo_entre_replicas(http, analista):  # CP-24
    instancias = {http.get(f"{API}/comunas", headers=analista).headers.get("X-Instancia") for _ in range(12)}
    assert len(instancias) >= 2, instancias


def test_swagger_openapi_publicado(http):  # CP-25
    assert http.get(f"{BASE}/api/docs").status_code == 200
    rutas = http.get(f"{BASE}/api/openapi.json").json()["paths"]
    assert {"/api/v1/riesgo", "/api/v1/auth/login", "/api/v1/modelo"} <= rutas.keys()


def test_cabeceras_de_seguridad(http):  # CP-26
    h = http.get(f"{BASE}/").headers
    assert "default-src 'self'" in h["content-security-policy"]
    assert h["x-frame-options"] == "DENY" and h["x-content-type-options"] == "nosniff"
    if BASE.startswith("https://"):
        assert "max-age" in h.get("strict-transport-security", "")
        r = httpx.get(BASE.replace("https://", "http://"), follow_redirects=False, timeout=10)
        assert r.status_code in (301, 308)  # HTTP se redirige a HTTPS


def test_rate_limiting_login_429(http):  # CP-27 (al final: bloquea el login ~1 min)
    codigos = [http.post(f"{API}/auth/login", data={"username": "x", "password": "y"}).status_code
               for _ in range(12)]
    assert 429 in codigos
