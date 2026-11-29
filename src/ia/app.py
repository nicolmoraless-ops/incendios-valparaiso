"""Servicio de inferencia IA: clasifica el nivel de riesgo de incendio forestal.

Servicio interno (no expuesto a Internet): exige la cabecera X-Internal-Key.
Backend configurable con MODELO_BACKEND:
  - local      → modelo embebido en la imagen (entrenado en el build).
  - sagemaker  → invoca el endpoint de AWS SageMaker (SAGEMAKER_ENDPOINT); si el endpoint
                 falla, responde con el modelo local (fallback) y lo deja registrado.
"""
import hmac
import json
import logging
import os
import time
from pathlib import Path

import joblib
from fastapi import FastAPI, Header, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field

from explicar import predecir

RUTA_MODELO = Path(os.getenv("MODEL_PATH", "modelo/modelo.joblib"))
INTERNAL_KEY = os.environ["INTERNAL_API_KEY"]
BACKEND = os.getenv("MODELO_BACKEND", "local").lower()
ENDPOINT = os.getenv("SAGEMAKER_ENDPOINT", "")
REGION = os.getenv("AWS_REGION", "us-east-1")

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("ia")

paquete = joblib.load(RUTA_MODELO)
MODELO, FEATURES, VERSION = paquete["modelo"], paquete["features"], paquete["version"]
REFERENCIA = paquete["referencia"]
METRICAS = json.loads((RUTA_MODELO.parent / "metricas.json").read_text(encoding="utf-8"))

INFERENCIAS = Counter("ia_inferencias_total", "Inferencias realizadas", ["nivel", "backend"])
DURACION = Histogram("ia_inferencia_duracion_segundos", "Duración de la inferencia", ["backend"],
                     buckets=(0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.25, 0.5, 1, 2))
RECHAZOS = Counter("ia_solicitudes_rechazadas_total", "Solicitudes sin clave interna válida")
FALLBACKS = Counter("ia_fallback_local_total", "Inferencias resueltas localmente por falla de SageMaker")
Gauge("ia_backend_sagemaker", "1 si el backend configurado es SageMaker").set(1 if BACKEND == "sagemaker" else 0)

_sm = None
if BACKEND == "sagemaker":
    import boto3
    from botocore.config import Config
    _sm = boto3.client("sagemaker-runtime", region_name=REGION,
                       config=Config(connect_timeout=2, read_timeout=4, retries={"max_attempts": 2}))

app = FastAPI(title="Servicio IA - Riesgo de incendio", version=VERSION)


class Features(BaseModel):
    temperatura: float = Field(ge=-10, le=50)
    humedad: float = Field(ge=0, le=100)
    viento: float = Field(ge=0, le=150)
    dias_sin_lluvia: int = Field(ge=0, le=365)
    ndvi: float = Field(ge=-1, le=1)
    pendiente: float = Field(ge=0, le=90)


@app.get("/health")
def health():
    return {"status": "ok", "modelo": VERSION, "backend": BACKEND}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/v1/modelo")
def info_modelo(x_internal_key: str | None = Header(default=None)):
    _verificar(x_internal_key)
    return METRICAS | {"backend": BACKEND, "endpoint_sagemaker": ENDPOINT or None}


@app.post("/v1/predict")
def predecir_riesgo(f: Features, x_internal_key: str | None = Header(default=None)):
    _verificar(x_internal_key)
    valores = f.model_dump()
    inicio = time.perf_counter()
    backend = BACKEND
    if BACKEND == "sagemaker":
        try:
            r = _sm.invoke_endpoint(EndpointName=ENDPOINT, ContentType="application/json",
                                    Accept="application/json", Body=json.dumps(valores))
            res = json.loads(r["Body"].read())
        except Exception as e:  # noqa: BLE001 - resiliencia: se degrada al modelo local
            FALLBACKS.inc()
            log.warning(json.dumps({"servicio": "ia", "msg": "fallback a modelo local", "error": str(e)}))
            backend = "local (fallback)"
            res = _local(valores)
    else:
        res = _local(valores)
    dur = time.perf_counter() - inicio
    DURACION.labels(backend.split()[0]).observe(dur)
    INFERENCIAS.labels(res["nivel"], backend.split()[0]).inc()
    log.info(json.dumps({"servicio": "ia", "nivel_riesgo": res["nivel"], "backend": backend,
                         "duracion_ms": round(dur * 1000, 2)}))
    return res | {"backend": backend, "latencia_ms": round(dur * 1000, 2)}


def _local(valores: dict) -> dict:
    return predecir(MODELO, FEATURES, REFERENCIA, valores) | {"modelo_version": VERSION}


def _verificar(clave: str | None):
    if not clave or not hmac.compare_digest(clave, INTERNAL_KEY):
        RECHAZOS.inc()
        raise HTTPException(401, "Clave interna inválida")
