# Catálogo de casos de prueba

27 casos automatizados con **pytest**: 10 unitarios, 5 de integración y 12 funcionales, de
interoperabilidad y de seguridad. Además hay una prueba de carga con **Locust** y un pipeline
de CI que ejecuta todo en cada *push* (`.github/workflows/ci-cd.yml`).

Ejecutar:
- Unitarias e integración (sin servicios externos): `pytest tests/unitarias tests/integracion -v`
- Funcionales contra el sistema levantado: `BASE_URL=http://localhost:8080 pytest tests/funcionales -v`
  En AWS se usa `BASE_URL=https://<dominio>`.

| ID | Tipo | Caso | Entrada | Resultado esperado | Archivo |
|---|---|---|---|---|---|
| CP-01 | Unitaria | Dataset sintético reproducible | `generar_dataset(500)` dos veces | Mismas filas y etiquetas; 6 variables | `tests/unitarias/test_modelo.py` |
| CP-02 | Unitaria | Regla 30-30-30 etiqueta EXTREMO | T>30, HR<30, viento>30 | Todas las filas = EXTREMO | `test_modelo.py` |
| CP-03 | Unitaria | Métricas mínimas del modelo | Entrenamiento 80/20 | Accuracy ≥ 0,80 y F1 macro ≥ 0,75; 4 clases | `test_modelo.py` |
| CP-04 | Unitaria | Artefacto versionado | `modelo.joblib` | Contiene versión y valores de referencia | `test_modelo.py` |
| CP-05 | Unitaria | Predicción extrema + explicación | 36 °C, 15 %, 45 km/h, 60 días | EXTREMO; probabilidades suman 1; 6 factores ordenados; recomendación | `test_modelo.py` |
| CP-06 | Unitaria | Condiciones húmedas | 14 °C, 85 %, 5 km/h, 1 día | BAJO | `test_modelo.py` |
| CP-07 | Unitaria | JWT válido | `crear_token` | `sub`, `rol` y expiración de 30 min | `tests/unitarias/test_auth.py` |
| CP-08 | Unitaria | JWT vencido o alterado | Token expirado / firma inválida | HTTP 401 | `test_auth.py` |
| CP-09 | Unitaria | RBAC | Rol analista en operación de admin | HTTP 403; admin permitido | `test_auth.py` |
| CP-10 | Unitaria | Contraseñas con bcrypt | Hash de una clave | No contiene la clave; verificación correcta | `test_auth.py` |
| CP-11 | Integración | Servicio IA con clave interna | POST `/v1/predict` + `X-Internal-Key` | 200 con nivel, probabilidades y explicación | `tests/integracion/test_servicio_ia.py` |
| CP-12 | Integración (seguridad) | Servicio IA sin clave o con clave falsa | POST `/v1/predict` | 401 | `test_servicio_ia.py` |
| CP-13 | Integración | Validación de rangos físicos | humedad = 150 | 422 | `test_servicio_ia.py` |
| CP-14 | Integración (interoperabilidad) | Contrato OpenAPI y métricas | GET `/openapi.json`, `/metrics` | Rutas publicadas; métricas Prometheus | `test_servicio_ia.py` |
| CP-15 | Integración | Metadatos del modelo | GET `/v1/modelo` | Accuracy, métricas por clase, dataset sintético declarado | `test_servicio_ia.py` |
| CP-16 | Funcional (seguridad) | Login válido e inválido | analista / clave incorrecta | JWT / 401 | `tests/funcionales/test_flujo_e2e.py` |
| CP-17 | Funcional (seguridad) | Endpoint protegido sin token | GET `/api/v1/comunas` | 401 | `test_flujo_e2e.py` |
| CP-18 | Funcional (seguridad) | RBAC de alertas | analista y admin en `/alertas` | 403 / 200 | `test_flujo_e2e.py` |
| CP-19 | Funcional (E2E) | Flujo completo y persistencia | POST `/riesgo` Quilpué (variables extremas) | 200, EXTREMO, explicación; aparece en el historial (PostgreSQL) | `test_flujo_e2e.py` |
| CP-20 | Funcional | Comuna inexistente | "Atlantis" | 404 | `test_flujo_e2e.py` |
| CP-21 | Funcional | Validación de entrada en la API | humedad = 180 | 422 | `test_flujo_e2e.py` |
| CP-22 | Interoperabilidad asíncrona | API → RabbitMQ → worker → BD | Consulta EXTREMO en Limache | La alerta aparece en `/alertas` en ≤ 10 s | `test_flujo_e2e.py` |
| CP-23 | Interoperabilidad externa | Clima real | POST `/riesgo` Valparaíso sin variables | Fuente `open-meteo` | `test_flujo_e2e.py` |
| CP-24 | Funcional (disponibilidad) | Balanceo entre réplicas | 12 solicitudes | Responden api-1 y api-2 (`X-Instancia`) | `test_flujo_e2e.py` |
| CP-25 | Funcional (documentación) | Swagger/OpenAPI publicado | `/api/docs`, `/api/openapi.json` | 200 y rutas principales | `test_flujo_e2e.py` |
| CP-26 | Seguridad | Cabeceras y HTTPS | GET `/` (y `http://` en AWS) | CSP, X-Frame-Options, nosniff; en AWS: HSTS y redirección 301/308 a HTTPS | `test_flujo_e2e.py` |
| CP-27 | Seguridad | Rate limiting del login | 12 intentos seguidos | Aparece 429 | `test_flujo_e2e.py` |
| CARGA | Rendimiento | Carga sostenida | Locust: 40 usuarios, 2–3 min | p50/p95/p99, RPS y % de error medidos | `tests/carga/locustfile.py` |

## Resultados

| Ejecución | Entorno | Resultado | Evidencia |
|---|---|---|---|
| Unitarias + integración | Local (Windows, Python 3.12) | **15/15 aprobadas** | `pruebas/junit-unit-integracion.xml`, `pruebas/salida-unit-integracion.txt` |
| Funcionales | Local (Docker Compose, 11 contenedores) | **12/12 aprobadas** | `pruebas/junit-funcionales-local.xml`, `pruebas/salida-funcionales-local.txt` |
| Carga | Local (Docker Compose) | 2 726 solicitudes, **0 % error**, p95 73 ms | `locust/local_stats.csv` |
| Funcionales | HTTPS público (Cloudflare Tunnel → equipo local) | **12/12 aprobadas** (incluye HSTS y redirección 301) | `pruebas/junit-funcionales-tunel-https.xml` |
| Carga | HTTPS público (Cloudflare Tunnel) | 1 955 solicitudes, **0 % error**, p95 130 ms | `locust/tunel_stats.csv` |
| Funcionales | AWS (HTTPS) | No ejecutado: sin acceso a una cuenta AWS al cierre | — |
| Carga | AWS (HTTPS) | No ejecutado: sin acceso a una cuenta AWS al cierre | — |
| CI (GitHub Actions) | ubuntu-latest | **Aprobado** (lint, 15 unitarias/integración, build y 12 funcionales) | Pestaña Actions, artefactos `reporte-*` |
