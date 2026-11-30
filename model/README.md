# Modelo de IA · Clasificador de riesgo de incendio forestal (rf-1.1.0)

| Campo | Valor |
|---|---|
| Tipo | Clasificación supervisada multiclase: BAJO / MEDIO / ALTO / EXTREMO |
| Algoritmo | `RandomForestClassifier` (scikit-learn 1.5.2 en local; 1.2-1 en el contenedor SageMaker) |
| Hiperparámetros | 150 árboles, profundidad máx. 12, `min_samples_leaf=3`, `class_weight="balanced"`, semilla 42 |
| Variables (6) | temperatura (°C), humedad (%), viento (km/h), días sin lluvia, NDVI, pendiente (°) |
| Dataset | **Sintético**, 20 000 filas ([`data/dataset_incendios_sintetico.csv`](../data/dataset_incendios_sintetico.csv)), etiquetas por índice heurístico + regla 30-30-30 de CONAF |
| Partición | 80/20 estratificada + validación cruzada de 5 pliegues sobre el entrenamiento |
| Código | [`src/ia/train.py`](../src/ia/train.py) (mismo script en Docker y en el SageMaker Training Job) |
| Métricas completas | [`metricas.json`](metricas.json) |

## Resultados (conjunto de prueba, n = 4 000)

| Métrica | Valor |
|---|---|
| Accuracy | 0,870 |
| Precision macro | 0,839 |
| Recall macro | 0,813 |
| F1 macro | 0,824 |
| F1 macro, validación cruzada (k = 5) | 0,831 ± 0,011 |

| Clase | Precision | Recall | F1 | Soporte |
|---|---|---|---|---|
| BAJO | 0,90 | 0,89 | 0,90 | 1 309 |
| MEDIO | 0,88 | 0,87 | 0,88 | 2 022 |
| ALTO | 0,77 | 0,83 | 0,80 | 600 |
| EXTREMO | 0,80 | 0,65 | 0,72 | 69 |

Matriz de confusión (filas = real, columnas = predicho; orden BAJO, MEDIO, ALTO, EXTREMO):

```
[[1167  142    0    0]
 [ 125 1768  129    0]
 [   0   89  500   11]
 [   0    0   24   45]]
```

Importancia de variables (Gini): humedad 0,34 · temperatura 0,34 · viento 0,15 · días sin lluvia 0,09 · pendiente 0,04 · NDVI 0,03.

## Validación reforzada (respuesta a la retroalimentación de EP2)
`python src/ia/validacion.py` → [`validacion.json`](validacion.json)

| Modelo (misma partición de prueba) | Accuracy | F1 macro | Recall EXTREMO |
|---|---|---|---|
| Clase mayoritaria | 0,506 | 0,168 | 0,000 |
| Regla 30-30-30 pura (sin ML) | 0,507 | 0,208 | 0,087 |
| Regresión logística | 0,807 | 0,765 | 0,899 |
| **Random Forest (elegido)** | **0,870** | **0,824** | 0,652 |

- **Validación externa** (10 000 filas, semilla 2026, nunca vistas): accuracy 0,866 y F1 macro 0,821; el modelo generaliza.
- **Robustez**: con ruido de ±5 % en las entradas se mantiene el 95 % de las predicciones.
- **Hallazgo**: la regresión logística detecta mejor los días EXTREMO. Próximo paso: ajustar el umbral o combinar modelos.

## Interpretabilidad
Cada predicción incluye la **contribución de cada variable**: se reemplaza la variable por su valor
de referencia (mediana del entrenamiento) y se mide cuánto cambia la probabilidad del nivel
predicho ([`src/ia/explicar.py`](../src/ia/explicar.py)). La interfaz muestra los 4 factores principales
y una recomendación operativa por nivel.

## Limitaciones
- El dataset es **sintético**: las métricas miden qué tan bien el modelo aprende la regla con que se
  generaron las etiquetas, **no** su capacidad de predecir incendios reales.
- La clase EXTREMO tiene pocos ejemplos (1,7 %) y el recall más bajo (0,65). Es la principal
  oportunidad de mejora: más datos de eventos extremos y ajuste del umbral por costo de error.
- NDVI y pendiente por comuna son valores de referencia estimados, no mediciones satelitales.

## Cómo obtener el modelo
No se versiona el binario: se **regenera de forma reproducible** (semilla fija).
- Local/Docker: `docker compose build ia` (etapa de entrenamiento del Dockerfile).
- Manual: `python src/ia/train.py --salida modelo --datos data`.
- AWS SageMaker: `python deployment/aws/sagemaker_modelo.py desplegar` (el artefacto `model.tar.gz` queda en S3).
