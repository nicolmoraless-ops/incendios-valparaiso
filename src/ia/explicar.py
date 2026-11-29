"""Interpretabilidad local de cada predicción (compartido por el servicio IA y el endpoint SageMaker).

Método: para la clase predicha, se reemplaza cada variable por su valor de referencia
(mediana del entrenamiento) y se mide cuánto cambia la probabilidad. Una contribución
positiva indica que el valor observado empuja hacia ese nivel de riesgo.
Las 7 evaluaciones se hacen en una sola llamada a predict_proba (latencia de milisegundos).
"""
from __future__ import annotations

import numpy as np

ETIQUETAS = {
    "temperatura": ("Temperatura", "°C"), "humedad": ("Humedad relativa", "%"),
    "viento": ("Viento", "km/h"), "dias_sin_lluvia": ("Días sin lluvia", "días"),
    "ndvi": ("Vegetación (NDVI)", ""), "pendiente": ("Pendiente", "°"),
}

RECOMENDACIONES = {
    "BAJO": "Vigilancia rutinaria. Sin restricciones adicionales.",
    "MEDIO": "Reforzar la vigilancia y difundir medidas de prevención a la comunidad.",
    "ALTO": "Prohibir quemas, aumentar patrullajes y alistar brigadas en la comuna.",
    "EXTREMO": "Activar protocolo preventivo: brigadas en alerta, restricción de actividades "
               "de riesgo y coordinación con SENAPRED y el municipio.",
}


def predecir(modelo, features: list[str], referencia: dict, valores: dict) -> dict:
    x = np.array([valores[f] for f in features], dtype=float)
    filas = [x]
    for i, f in enumerate(features):
        alt = x.copy()
        alt[i] = referencia[f]
        filas.append(alt)
    proba = modelo.predict_proba(np.vstack(filas))
    clases = [str(c) for c in modelo.classes_]
    idx = int(proba[0].argmax())
    nivel = clases[idx]

    contribuciones = []
    for i, f in enumerate(features):
        delta = float(proba[0, idx] - proba[i + 1, idx])
        nombre, unidad = ETIQUETAS.get(f, (f, ""))
        efecto = "aumenta" if delta >= 0 else "reduce"
        contribuciones.append({
            "variable": f, "valor": valores[f], "referencia": referencia[f],
            "contribucion": round(delta, 3),
            "texto": f"{nombre} {valores[f]:g}{(' ' + unidad) if unidad else ''} "
                     f"(referencia {referencia[f]:g}) {efecto} la probabilidad de {nivel} "
                     f"en {abs(delta) * 100:.0f} puntos",
        })
    contribuciones.sort(key=lambda c: abs(c["contribucion"]), reverse=True)

    return {
        "nivel": nivel,
        "probabilidades": {c: round(float(p), 3) for c, p in zip(clases, proba[0])},
        "confianza": round(float(proba[0, idx]), 3),
        "explicacion": contribuciones,
        "recomendacion": RECOMENDACIONES.get(nivel, ""),
    }
