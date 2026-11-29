# Dataset de entrenamiento

`dataset_incendios_sintetico.csv` · 20 000 filas · **datos sintéticos** (no son mediciones reales).

| Columna | Descripción | Rango |
|---|---|---|
| temperatura | Temperatura del aire (°C) | 0 – 45 |
| humedad | Humedad relativa (%) | 5 – 100 |
| viento | Velocidad del viento (km/h) | 0 – 90 |
| dias_sin_lluvia | Días consecutivos sin precipitación ≥ 1 mm | 0 – 119 |
| ndvi | Índice de vegetación | 0,1 – 0,8 |
| pendiente | Pendiente del terreno (°) | 0 – 35 |
| nivel | Etiqueta: BAJO, MEDIO, ALTO, EXTREMO | — |

## Preparación
Generado con `python src/ia/train.py --exportar-dataset data/dataset_incendios_sintetico.csv`
(semilla 42, reproducible). Las etiquetas salen de un índice ponderado de las seis variables con ruido
gaussiano, y se fuerza EXTREMO cuando se cumple la **regla 30-30-30 de CONAF** (T > 30 °C, HR < 30 %,
viento > 30 km/h). Distribución: BAJO 32,7 % · MEDIO 50,5 % · ALTO 15,0 % · EXTREMO 1,7 %.

## En operación
En producción el modelo recibe **clima real** de Open-Meteo (temperatura, humedad y viento actuales;
días sin lluvia calculados con la precipitación de los últimos 30 días). NDVI y pendiente por comuna
están en `deployment/db/init.sql`. Para uso real debe reentrenarse con históricos de CONAF y de la DMC.
