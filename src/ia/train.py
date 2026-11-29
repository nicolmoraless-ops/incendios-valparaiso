"""Entrena el clasificador de riesgo de incendio forestal (BAJO / MEDIO / ALTO / EXTREMO).

IMPORTANTE: el dataset es SINTÉTICO. Las etiquetas se generan con un índice
heurístico inspirado en la regla 30-30-30 usada por CONAF (temperatura > 30 °C,
humedad < 30 %, viento > 30 km/h). Debe reemplazarse por datos históricos
reales (CONAF + estaciones meteorológicas) antes de cualquier uso operativo.

El mismo script se usa en tres contextos:
  - Docker (etapa de build del servicio IA):   python train.py
  - AWS SageMaker Training Job (contenedor SKLearn): lee el canal `train`
    (SM_CHANNEL_TRAIN) y guarda el modelo en SM_MODEL_DIR.
  - Exportar el dataset de entrenamiento:       python train.py --exportar-dataset data/dataset.csv
"""
from __future__ import annotations  # el contenedor SKLearn de SageMaker usa Python < 3.10

import argparse
import csv
import json
import os
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import cross_val_score, train_test_split

FEATURES = ["temperatura", "humedad", "viento", "dias_sin_lluvia", "ndvi", "pendiente"]
CLASES = ["BAJO", "MEDIO", "ALTO", "EXTREMO"]
VERSION = "rf-1.1.0"
SEMILLA = 42
HIPERPARAMETROS = {"n_estimators": 150, "max_depth": 12, "min_samples_leaf": 3,
                   "class_weight": "balanced", "random_state": SEMILLA}


def generar_dataset(n: int = 20000, semilla: int = SEMILLA):
    rng = np.random.default_rng(semilla)
    temp = rng.normal(24, 7, n).clip(0, 45)
    hum = rng.normal(55, 18, n).clip(5, 100)
    viento = rng.gamma(2.5, 7, n).clip(0, 90)
    dias = rng.integers(0, 120, n)
    ndvi = rng.uniform(0.1, 0.8, n)
    pend = rng.uniform(0, 35, n)

    indice = (
        0.30 * np.clip((temp - 15) / 20, 0, 1)
        + 0.30 * np.clip((60 - hum) / 50, 0, 1)
        + 0.20 * np.clip(viento / 40, 0, 1)
        + 0.12 * np.clip(dias / 60, 0, 1)
        + 0.04 * np.clip(ndvi / 0.8, 0, 1)
        + 0.04 * np.clip(pend / 30, 0, 1)
        + rng.normal(0, 0.03, n)  # ruido de observación
    )
    nivel = np.select([indice < 0.35, indice < 0.55, indice < 0.72],
                      ["BAJO", "MEDIO", "ALTO"], "EXTREMO").astype("<U8")
    nivel[(temp > 30) & (hum < 30) & (viento > 30)] = "EXTREMO"  # regla 30-30-30

    X = np.column_stack([temp, hum, viento, dias, ndvi, pend]).round(2)
    return X, nivel


def exportar_csv(ruta: Path, X, y):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(FEATURES + ["nivel"])
        w.writerows([*fila, etiqueta] for fila, etiqueta in zip(X.tolist(), y.tolist()))


def leer_csv(ruta: Path):
    with ruta.open(encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    X = np.array([[float(r[c]) for c in FEATURES] for r in filas])
    y = np.array([r["nivel"] for r in filas])
    return X, y


def cargar_datos(dir_canal: str | None):
    """Usa el CSV del canal de SageMaker si existe; si no, genera el dataset sintético."""
    if dir_canal and Path(dir_canal).exists():
        csvs = sorted(Path(dir_canal).glob("*.csv"))
        if csvs:
            return leer_csv(csvs[0]), f"csv:{csvs[0].name}"
    return generar_dataset(), "sintetico-generado"


def entrenar(X, y, origen: str):
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, stratify=y, random_state=SEMILLA)
    modelo = RandomForestClassifier(n_jobs=-1, **HIPERPARAMETROS)
    cv = cross_val_score(modelo, X_tr, y_tr, cv=5, scoring="f1_macro", n_jobs=-1)
    modelo.fit(X_tr, y_tr)
    pred = modelo.predict(X_te)

    reporte = classification_report(y_te, pred, labels=CLASES, output_dict=True, zero_division=0)
    metricas = {
        "version": VERSION,
        "dataset": {"origen": origen, "sintetico": True, "filas": int(len(y)),
                    "entrenamiento": int(len(y_tr)), "prueba": int(len(y_te)),
                    "distribucion": {c: int((y == c).sum()) for c in CLASES}},
        "algoritmo": "RandomForestClassifier (scikit-learn)",
        "hiperparametros": HIPERPARAMETROS,
        "accuracy": round(float(accuracy_score(y_te, pred)), 4),
        "f1_macro": round(float(f1_score(y_te, pred, average="macro")), 4),
        "precision_macro": round(reporte["macro avg"]["precision"], 4),
        "recall_macro": round(reporte["macro avg"]["recall"], 4),
        "validacion_cruzada_f1_macro": {"k": 5, "media": round(float(cv.mean()), 4),
                                        "desviacion": round(float(cv.std()), 4)},
        "por_clase": {c: {"precision": round(reporte[c]["precision"], 4),
                          "recall": round(reporte[c]["recall"], 4),
                          "f1": round(reporte[c]["f1-score"], 4),
                          "soporte": int(reporte[c]["support"])} for c in CLASES},
        "matriz_confusion": {"etiquetas": CLASES,
                             "valores": confusion_matrix(y_te, pred, labels=CLASES).tolist()},
        "importancia_variables": {f: round(float(v), 4) for f, v in
                                  zip(FEATURES, modelo.feature_importances_)},
        # Valores de referencia (mediana del entrenamiento) usados para explicar cada predicción.
        "referencia": {f: round(float(v), 3) for f, v in zip(FEATURES, np.median(X_tr, axis=0))},
    }
    return modelo, metricas


def guardar(modelo, metricas, salida: Path):
    salida.mkdir(parents=True, exist_ok=True)
    joblib.dump({"modelo": modelo, "features": FEATURES, "version": VERSION,
                 "referencia": metricas["referencia"]}, salida / "modelo.joblib", compress=3)
    (salida / "metricas.json").write_text(json.dumps(metricas, indent=2, ensure_ascii=False),
                                          encoding="utf-8")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--exportar-dataset", type=Path, help="Solo genera el CSV sintético y termina")
    p.add_argument("--salida", type=Path, default=Path(os.getenv("SM_MODEL_DIR", "modelo")))
    p.add_argument("--datos", default=os.getenv("SM_CHANNEL_TRAIN"))
    a, _ = p.parse_known_args()  # SageMaker agrega argumentos propios

    if a.exportar_dataset:
        X, y = generar_dataset()
        exportar_csv(a.exportar_dataset, X, y)
        print(f"[dataset] {len(y)} filas -> {a.exportar_dataset}")
        return

    (X, y), origen = cargar_datos(a.datos)
    modelo, metricas = entrenar(X, y, origen)
    guardar(modelo, metricas, a.salida)
    print(f"[train] {VERSION} origen={origen} accuracy={metricas['accuracy']} "
          f"f1_macro={metricas['f1_macro']} cv_f1={metricas['validacion_cruzada_f1_macro']['media']}")


if __name__ == "__main__":
    main()
