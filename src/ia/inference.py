"""Handlers de inferencia para el endpoint de AWS SageMaker (contenedor SKLearn administrado).

SageMaker carga el artefacto model.tar.gz (modelo.joblib + metricas.json) producido por
el Training Job y expone POST /invocations. Contrato de entrada/salida: JSON igual al del
servicio IA local, de modo que el resto del sistema no depende de dónde corre el modelo.
"""
from __future__ import annotations

import json
import os

import joblib

from explicar import predecir

CAMPOS = ["temperatura", "humedad", "viento", "dias_sin_lluvia", "ndvi", "pendiente"]


def model_fn(model_dir):
    paquete = joblib.load(os.path.join(model_dir, "modelo.joblib"))
    return paquete


def input_fn(cuerpo, content_type="application/json"):
    if content_type != "application/json":
        raise ValueError(f"Content-Type no soportado: {content_type}")
    datos = json.loads(cuerpo)
    faltantes = [c for c in CAMPOS if c not in datos]
    if faltantes:
        raise ValueError(f"Faltan variables: {faltantes}")
    return {c: float(datos[c]) for c in CAMPOS}


def predict_fn(valores, paquete):
    resultado = predecir(paquete["modelo"], paquete["features"], paquete["referencia"], valores)
    resultado["modelo_version"] = paquete["version"]
    resultado["backend"] = "sagemaker"
    return resultado


def output_fn(resultado, accept="application/json"):
    return json.dumps(resultado, ensure_ascii=False), "application/json"
