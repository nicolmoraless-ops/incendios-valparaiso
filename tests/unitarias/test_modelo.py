"""Pruebas unitarias del dataset, el entrenamiento y la interpretabilidad del modelo."""
import joblib
import numpy as np

import train
from explicar import RECOMENDACIONES, predecir


def test_dataset_sintetico_reproducible():  # CP-01
    X1, y1 = train.generar_dataset(n=500)
    X2, y2 = train.generar_dataset(n=500)
    assert X1.shape == (500, 6)
    assert np.array_equal(X1, X2) and np.array_equal(y1, y2)
    assert set(y1) <= set(train.CLASES)


def test_regla_30_30_30_etiqueta_extremo():  # CP-02
    X, y = train.generar_dataset(n=5000)
    mascara = (X[:, 0] > 30) & (X[:, 1] < 30) & (X[:, 2] > 30)
    assert mascara.any()
    assert (y[mascara] == "EXTREMO").all()


def test_metricas_superan_umbral_minimo(modelo_entrenado):  # CP-03
    _, _, m = modelo_entrenado
    assert m["accuracy"] >= 0.80
    assert m["f1_macro"] >= 0.75
    assert set(m["por_clase"]) == set(train.CLASES)
    assert len(m["matriz_confusion"]["valores"]) == 4


def test_artefacto_contiene_referencia_y_version(modelo_entrenado):  # CP-04
    salida, _, _ = modelo_entrenado
    paquete = joblib.load(salida / "modelo.joblib")
    assert paquete["version"] == train.VERSION
    assert set(paquete["referencia"]) == set(train.FEATURES)


def test_prediccion_extrema_y_explicacion(modelo_entrenado):  # CP-05
    _, modelo, m = modelo_entrenado
    r = predecir(modelo, train.FEATURES, m["referencia"],
                 {"temperatura": 36, "humedad": 15, "viento": 45, "dias_sin_lluvia": 60,
                  "ndvi": 0.5, "pendiente": 20})
    assert r["nivel"] == "EXTREMO"
    assert abs(sum(r["probabilidades"].values()) - 1) < 0.01
    assert len(r["explicacion"]) == 6
    contribs = [abs(c["contribucion"]) for c in r["explicacion"]]
    assert contribs == sorted(contribs, reverse=True)  # ordenadas por importancia
    assert r["recomendacion"] == RECOMENDACIONES["EXTREMO"]


def test_prediccion_condiciones_humedas_es_baja(modelo_entrenado):  # CP-06
    _, modelo, m = modelo_entrenado
    r = predecir(modelo, train.FEATURES, m["referencia"],
                 {"temperatura": 14, "humedad": 85, "viento": 5, "dias_sin_lluvia": 1,
                  "ndvi": 0.5, "pendiente": 10})
    assert r["nivel"] == "BAJO"
