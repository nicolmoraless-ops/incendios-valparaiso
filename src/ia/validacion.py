"""Validación reforzada del modelo (respuesta a la retroalimentación de EP2).

1. Comparación con modelos de referencia (baselines) sobre la misma partición de prueba:
   clase mayoritaria, regla 30-30-30 pura y regresión logística.
2. Validación externa: el modelo final se evalúa en un dataset independiente generado
   con otra semilla (nunca visto durante el entrenamiento ni la validación cruzada).
3. Robustez: sensibilidad de la predicción ante ruido de ±5 % en las variables de entrada.

Uso: python src/ia/validacion.py  →  model/validacion.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import train

RAIZ = Path(__file__).resolve().parents[2]


def evaluar(y_real, y_pred):
    return {"accuracy": round(float(accuracy_score(y_real, y_pred)), 4),
            "f1_macro": round(float(f1_score(y_real, y_pred, average="macro")), 4),
            "recall_extremo": round(float(recall_score(y_real, y_pred, labels=["EXTREMO"], average="macro",
                                                       zero_division=0)), 4)}


def regla_30_30_30(X):
    return np.where((X[:, 0] > 30) & (X[:, 1] < 30) & (X[:, 2] > 30), "EXTREMO", "MEDIO")


def main():
    X, y = train.generar_dataset()
    # misma partición que train.entrenar(): las métricas son comparables entre modelos
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, stratify=y, random_state=train.SEMILLA)
    rf, _ = train.entrenar(X, y, "sintetico-generado")

    modelos = {
        "Clase mayoritaria (DummyClassifier)": DummyClassifier(strategy="most_frequent").fit(X_tr, y_tr),
        "Regresión logística (estandarizada)": make_pipeline(StandardScaler(), LogisticRegression(
            max_iter=2000, class_weight="balanced")).fit(X_tr, y_tr),
    }
    comparacion = {nombre: evaluar(y_te, m.predict(X_te)) for nombre, m in modelos.items()}
    comparacion["Regla 30-30-30 pura (sin ML)"] = evaluar(y_te, regla_30_30_30(X_te))
    comparacion["Random Forest (modelo elegido)"] = evaluar(y_te, rf.predict(X_te))

    X_ext, y_ext = train.generar_dataset(n=10000, semilla=2026)  # semilla distinta: datos no vistos
    externa = evaluar(y_ext, rf.predict(X_ext)) | {"filas": 10000, "semilla": 2026}

    rng = np.random.default_rng(7)
    base = rf.predict(X_te)
    ruido = rf.predict(X_te * rng.uniform(0.95, 1.05, X_te.shape))
    robustez = {"perturbacion": "±5 % uniforme en cada variable",
                "predicciones_sin_cambio": round(float((base == ruido).mean()), 4)}

    salida = {"comparacion_baselines": comparacion, "validacion_externa": externa, "robustez": robustez}
    (RAIZ / "model" / "validacion.json").write_text(json.dumps(salida, indent=2, ensure_ascii=False),
                                                    encoding="utf-8")
    print(json.dumps(salida, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
