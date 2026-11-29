"""Prueba de carga con Locust.

Uso (sin interfaz):
  locust -f tests/carga/locustfile.py --headless -u 40 -r 5 -t 3m \
         --host http://localhost:8080 --csv docs/evidencias/locust/local
El token se obtiene una sola vez (el login tiene rate limiting de 10/min por IP).
Mezcla de tráfico: 70 % consultas con variables manuales (simulación), 10 % clima real
(Open-Meteo con caché), 20 % lecturas (historial, comunas, resumen).
"""
import os
import random
from pathlib import Path

from locust import HttpUser, between, events, task

COMUNAS = ["Valparaíso", "Viña del Mar", "Quilpué", "Villa Alemana", "Concón",
           "Quillota", "Limache", "Casablanca", "San Antonio", "Los Andes"]
CABECERAS = {}


def _clave():
    if os.getenv("ANALISTA_PASSWORD"):
        return os.environ["ANALISTA_PASSWORD"]
    env = Path(__file__).resolve().parents[2] / ".env"
    return next(x.split("=", 1)[1] for x in env.read_text(encoding="utf-8").splitlines()
                if x.startswith("ANALISTA_PASSWORD="))


@events.test_start.add_listener
def obtener_token(environment, **_):
    import httpx
    r = httpx.post(f"{environment.host}/api/v1/auth/login",
                   data={"username": "analista", "password": _clave()}, timeout=20)
    r.raise_for_status()
    CABECERAS["Authorization"] = f"Bearer {r.json()['access_token']}"


class Analista(HttpUser):
    wait_time = between(1, 3)

    @task(7)
    def riesgo_manual(self):
        variables = {"temperatura": round(random.uniform(10, 40), 1), "humedad": random.randint(10, 90),
                     "viento": random.randint(0, 60), "dias_sin_lluvia": random.randint(0, 90)}
        self.client.post("/api/v1/riesgo", headers=CABECERAS, name="POST /api/v1/riesgo (manual)",
                         json={"comuna": random.choice(COMUNAS), "variables": variables})

    @task(1)
    def riesgo_clima_real(self):
        self.client.post("/api/v1/riesgo", headers=CABECERAS, name="POST /api/v1/riesgo (clima real)",
                         json={"comuna": random.choice(COMUNAS)})

    @task(2)
    def lecturas(self):
        self.client.get("/api/v1/consultas?limite=10", headers=CABECERAS, name="GET /api/v1/consultas")
        self.client.get("/api/v1/resumen", headers=CABECERAS, name="GET /api/v1/resumen")
