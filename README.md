# Sistema de apoyo a la prevención y clasificación de riesgo de incendios forestales — Región de Valparaíso

Proyecto ITY1102 · Arquitectura de Sistemas de Inteligencia Artificial · Duoc UC · Equipo 4
(Simón Cáceres, Nicolás Morales, Nicolás Jerez) · Entrega final integrada (EP1 + EP2 + EP3).

Un analista elige una comuna en el mapa. El sistema obtiene el **clima real** (Open-Meteo), lo
combina con variables del territorio (NDVI y pendiente, en PostGIS) y un **modelo de IA**
(Random Forest, también desplegado en **AWS SageMaker**) clasifica el riesgo en BAJO, MEDIO, ALTO o
EXTREMO. La respuesta **explica qué variables pesaron** e incluye una **recomendación operativa**.
Si el riesgo es ALTO o EXTREMO, un evento viaja por **RabbitMQ** hasta el worker, que registra una
alerta para las brigadas. Todo es observable en **Grafana/Prometheus** y **CloudWatch**.

> **Enlaces**: ver [`LINKS_PROYECTO.md`](LINKS_PROYECTO.md). Videos: [Pitch](https://www.youtube.com/watch?v=vwoUBDYMvjI) · [Manual de usuario](https://www.youtube.com/watch?v=5-JAnow_xo0) · [Cápsula técnica](https://www.youtube.com/watch?v=5_DzMhrQa6g).
> **Datos**: el dataset de entrenamiento es **sintético** (regla 30-30-30 de CONAF). Ver [`data/`](data/) y [`model/`](model/).

## Arquitectura

```
Usuario ─HTTPS─▶ Caddy (TLS) ─▶ Nginx (least_conn, rate limit, CSP) ─▶ API ×2 (FastAPI, JWT/RBAC)
                                                                        │   │   │   │
                         Open-Meteo ◀── caché Redis (TTL 600 s) ◀───────┘   │   │   └─▶ PostgreSQL + PostGIS
                                                                            │   │
              Servicio IA (X-Internal-Key) ─▶ AWS SageMaker endpoint ◀──────┘   └─▶ RabbitMQ (exchange topic "riesgo")
              (fallback: modelo local)                                              └─▶ cola "alertas" ─▶ Worker ─▶ alertas
Prometheus ◀── /metrics (api, ia, worker, rabbitmq) ──▶ Grafana  ·  Logs de contenedores ─▶ CloudWatch Logs
```

Diagramas C4 (contexto, contenedores, componentes), despliegue y secuencia: [`docs/diagramas/`](docs/diagramas/).

| Patrón | Dónde |
|---|---|
| Microservicios | API, IA, worker y frontend con imagen y ciclo de vida propios |
| API Gateway | La API es la única entrada; la IA solo acepta tráfico interno |
| Event-Driven / Pub-Sub | RabbitMQ: exchange topic `riesgo`, cola durable `alertas`, DLQ `alertas.dlq`, ack manual |
| Cache-aside | Clima en Redis con TTL de 10 min |
| Alta disponibilidad | 2 réplicas de API, health checks, `proxy_next_upstream`, fallback SageMaker → modelo local |

## Tecnologías
Python 3.12 · FastAPI · scikit-learn · PostgreSQL 16 + PostGIS · Redis 7 · RabbitMQ 3.13 · Nginx ·
Caddy · Leaflet · Prometheus · Grafana · Docker Compose · Kubernetes (manifiestos) · AWS EC2,
SageMaker, S3, CloudWatch · GitHub Actions · pytest · Locust.

## Estructura

```
src/            api/ (FastAPI) · ia/ (train.py, inference.py SageMaker, explicar.py) · worker/ · frontend/
model/          ficha del modelo y métricas (el binario se regenera de forma reproducible)
data/           dataset sintético de entrenamiento (CSV) y su descripción
tests/          unitarias/ · integracion/ · funcionales/ · carga/ (Locust)
deployment/     nginx/ · monitoring/ (Prometheus, Grafana, alertas) · db/ · k8s/ · aws/ (EC2, SageMaker, CloudWatch)
docs/           diagramas/ · arquitectura/ · evidencias/ (casos de prueba, resultados, capturas)
videos/ · presentacion_capsula/      cápsulas y PPT de apoyo
.github/workflows/ci-cd.yml          pipeline build → test → deploy
```

## Ejecución local

Requisitos: Docker Desktop (8 GB de RAM recomendados).

```bash
cp .env.example .env          # y reemplazar TODOS los valores cambiar-*
docker compose up -d --build  # la primera vez tarda 5-10 min (entrena el modelo en el build)
docker compose ps             # todos los servicios "healthy"/"running"
```

| Servicio | URL |
|---|---|
| Aplicación (mapa, consulta, dashboard) | http://localhost:8080 — usuarios `analista` y `admin` (claves en `.env`) |
| API · Swagger/OpenAPI | http://localhost:8080/api/docs |
| Grafana (dashboard aprovisionado) | http://localhost:3000 — usuario `admin`, clave `GRAFANA_PASSWORD` |
| Prometheus | http://localhost:9090 |
| RabbitMQ (consola) | http://localhost:15672 — usuario `incendios`, clave `RABBITMQ_PASSWORD` |

### Variables de entorno (`.env`, nunca se versiona)

| Variable | Uso |
|---|---|
| `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, `RABBITMQ_PASSWORD` | Credenciales de datos y mensajería |
| `JWT_SECRET` | Firma de los tokens (HS256) |
| `INTERNAL_API_KEY` | Autenticación API → servicio IA |
| `ADMIN_PASSWORD`, `ANALISTA_PASSWORD`, `GRAFANA_PASSWORD` | Usuarios de demostración |
| `MODELO_BACKEND` / `SAGEMAKER_ENDPOINT` / `AWS_REGION` | `local` o `sagemaker` y endpoint a usar |
| `DOMINIO` | Solo en AWS: dominio para el certificado HTTPS |

### Consumo de la API (curl)

```bash
TOKEN=$(curl -s -X POST http://localhost:8080/api/v1/auth/login -d "username=analista&password=$ANALISTA_PASSWORD" | jq -r .access_token)
curl -s -X POST http://localhost:8080/api/v1/riesgo -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
     -d '{"comuna":"Quilpue"}'                       # clima real (Open-Meteo)
curl -s -X POST http://localhost:8080/api/v1/riesgo -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
     -d '{"comuna":"Quilpue","variables":{"temperatura":33,"humedad":20,"viento":38,"dias_sin_lluvia":45}}'
```

| Endpoint | Rol | Descripción |
|---|---|---|
| `POST /api/v1/auth/login` | público (10/min por IP) | Entrega JWT de 30 min |
| `POST /api/v1/riesgo` | analista, admin | Clasifica una comuna (clima real o variables manuales) con explicación |
| `GET /api/v1/comunas` · `/consultas` · `/resumen` · `/modelo` | autenticado | Datos del mapa, historial, dashboard y métricas del modelo |
| `GET /api/v1/alertas` | admin | Alertas generadas por el worker |
| `GET /health` · `/ready` · `/metrics` | interno | Liveness, readiness y Prometheus |

## Pruebas
27 casos automatizados (catálogo y resultados en [`docs/evidencias/casos_de_prueba.md`](docs/evidencias/casos_de_prueba.md)).

```bash
python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt    # en Linux: .venv/bin/pip
pytest tests/unitarias tests/integracion -v
pytest tests/funcionales -v                                  # con el sistema levantado (BASE_URL)
locust -f tests/carga/locustfile.py --headless -u 40 -r 5 -t 3m --host http://localhost:8080 --csv docs/evidencias/locust/local
```

## CI/CD
`.github/workflows/ci-cd.yml`: **calidad** (ruff + pruebas unitarias/integración) → **build-e2e**
(construye las imágenes, levanta los 11 contenedores y ejecuta las pruebas funcionales) → **deploy**
(en *push* a `main`, por SSH a EC2: `git pull` + `docker compose up --wait`, verificación HTTPS y
rollback al commit anterior si falla). El deploy se habilita con la variable `DEPLOY_ENABLED=true` y
los secretos `EC2_HOST` y `EC2_SSH_KEY` del repositorio.

## Despliegue utilizado: servidor Linux propio
Sin acceso a una cuenta AWS al cierre, la demostración usa un **notebook del equipo con Ubuntu (16 GB)**:
`git clone` + `bash deployment/servidor/instalar.sh` (instala Docker, genera `.env` con claves aleatorias y levanta todo).
Acceso HTTPS público opcional con Cloudflare Tunnel (`cloudflared tunnel --url http://localhost:8080`).

## Despliegue en AWS (preparado, no ejecutado)
Guía paso a paso para AWS Academy: [`deployment/aws/README.md`](deployment/aws/README.md).
EC2 (t3.medium) con Docker Compose + Caddy (HTTPS Let's Encrypt) · modelo en **SageMaker** (Training
Job + endpoint) · logs, métricas y alarmas en **CloudWatch** · manifiestos de **Kubernetes** para EKS en
[`deployment/k8s/`](deployment/k8s/) (diseño de producción).

## Estado real

| Componente | Implementado | Probado | Propuesto |
|---|---|---|---|
| Flujo completo login → clima → IA → PostGIS → RabbitMQ → alerta | ✅ | ✅ local, CI | |
| Interpretabilidad (contribución por variable) y recomendación | ✅ | ✅ | |
| 2 réplicas de API + balanceo + failover | ✅ | ✅ | |
| Seguridad: JWT, RBAC, bcrypt, clave interna, rate limiting, CSP | ✅ | ✅ | |
| HTTPS (Caddy + Let's Encrypt) y logs en CloudWatch | ✅ (scripts) | ❌ no ejecutado: sin acceso a cuenta AWS | |
| Modelo en SageMaker (Training Job + endpoint + fallback) | ✅ (scripts) | fallback local ✅ · SageMaker ❌ no ejecutado | |
| CI/CD GitHub Actions | ✅ | ✅ (calidad y build-e2e en verde) | |
| EKS multi-AZ, RDS/ElastiCache/Amazon MQ administrados, WAF | | | ✅ (diseño EP2, `deployment/k8s/`) |
| Datos históricos reales de CONAF/DMC | | | ✅ (hoy: dataset sintético) |
