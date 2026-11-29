"""Pruebas de integración del servicio IA vía HTTP (FastAPI TestClient + modelo real)."""
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import RAIZ, cargar_modulo

CLAVE = {"X-Internal-Key": os.environ["INTERNAL_API_KEY"]}
EXTREMO = {"temperatura": 36, "humedad": 15, "viento": 45, "dias_sin_lluvia": 60, "ndvi": 0.5, "pendiente": 20}


@pytest.fixture(scope="module")
def cliente(modelo_entrenado):
    salida, _, _ = modelo_entrenado
    os.environ["MODEL_PATH"] = str(Path(salida) / "modelo.joblib")
    os.environ["MODELO_BACKEND"] = "local"
    servicio = cargar_modulo("servicio_ia", RAIZ / "src" / "ia" / "app.py")
    return TestClient(servicio.app)


def test_predict_con_clave_interna_responde_nivel_y_explicacion(cliente):  # CP-11
    r = cliente.post("/v1/predict", json=EXTREMO, headers=CLAVE)
    assert r.status_code == 200
    d = r.json()
    assert d["nivel"] == "EXTREMO" and d["backend"] == "local"
    assert {"probabilidades", "explicacion", "recomendacion", "modelo_version"} <= d.keys()


def test_predict_sin_clave_interna_es_rechazado(cliente):  # CP-12
    assert cliente.post("/v1/predict", json=EXTREMO).status_code == 401
    assert cliente.post("/v1/predict", json=EXTREMO, headers={"X-Internal-Key": "falsa"}).status_code == 401


def test_predict_valida_rangos_fisicos(cliente):  # CP-13
    r = cliente.post("/v1/predict", json=EXTREMO | {"humedad": 150}, headers=CLAVE)
    assert r.status_code == 422


def test_contrato_openapi_y_metricas_prometheus(cliente):  # CP-14
    rutas = cliente.get("/openapi.json").json()["paths"]
    assert "/v1/predict" in rutas and "/v1/modelo" in rutas
    assert "ia_inferencias_total" in cliente.get("/metrics").text


def test_info_modelo_expone_metricas(cliente):  # CP-15
    d = cliente.get("/v1/modelo", headers=CLAVE).json()
    assert d["accuracy"] > 0.8 and "por_clase" in d and d["dataset"]["sintetico"] is True
