# Guiones · Entrega final 01/12 · Equipo 4

Equipo de la demo: **notebook Ubuntu de 16 GB del equipo** (servidor portátil). Instalación única: `bash deployment/servidor/instalar.sh`.
En Ubuntu no hay Docker Desktop: basta con `docker compose up -d` dentro de la carpeta.

Preparación común (antes de grabar o presentar):
1. Abrir Docker Desktop y esperar "Engine running".
2. En PowerShell, dentro de la carpeta del proyecto: `docker compose up -d` y luego `docker compose ps` (todo *healthy*).
3. Dejar abiertas estas pestañas: **App** `http://localhost:8080` · **Swagger** `http://localhost:8080/api/docs` ·
   **Grafana** `http://localhost:3000` (dashboard "Riesgo de incendios – Operación del sistema") ·
   **RabbitMQ** `http://localhost:15672` · **GitHub** (repositorio y pestaña *Actions*).
4. Contraseñas: en el archivo `.env` (no mostrarlo en pantalla).
5. Para que Grafana tenga datos, unos minutos antes:
   `.venv\Scripts\locust -f tests/carga/locustfile.py --headless -u 30 -r 5 -t 10m --host http://localhost:8080`
6. Grabación: Win + Alt + R (Xbox Game Bar), OBS o la grabación de Teams/Zoom. Micrófono probado.

---

## 1. Pitch ejecutivo (máximo 2:00) · audiencia: mandante, no técnica

| Tiempo | Qué se ve | Qué se dice |
|---|---|---|
| 0:00–0:20 | Mapa de la app | "Cada verano, la Región de Valparaíso enfrenta incendios forestales que llegan a las ciudades. Hoy, decidir dónde prevenir obliga a revisar por separado el clima, la vegetación y el terreno." |
| 0:20–0:45 | Consulta de una comuna | "Creamos un sistema que, en segundos, clasifica el riesgo de cada comuna en bajo, medio, alto o extremo, usando el clima real del momento y un modelo de inteligencia artificial." |
| 0:45–1:10 | Panel "¿Por qué este resultado?" y recomendación | "No es una caja negra: explica qué pesó más, por ejemplo la humedad baja, y recomienda qué hacer: reforzar patrullajes o activar el protocolo preventivo." |
| 1:10–1:30 | Panel de alertas | "Si el riesgo es alto o extremo, el sistema genera una alerta automática para los jefes de brigada." |
| 1:30–1:50 | Panel de situación | "Beneficia a CONAF, a SENAPRED y a los municipios: menos tiempo analizando datos, decisiones más rápidas y trazables." |
| 1:50–2:00 | Logo / cierre | "El siguiente paso es entrenarlo con datos históricos reales de CONAF y llevarlo a la nube para toda la región." |

---

## 2. Cápsula técnica integrada (8–10 min) · PPT breve + evidencia real

Usar `presentacion_capsula/PPT_Capsula_Tecnica.pdf` como hilo y **alternar** con el sistema real.
Cada integrante presenta al menos un bloque.

| # | Tiempo | Diapositiva / pantalla | Puntos clave |
|---|---|---|---|
| 1 | 0:00–0:45 | PPT: problema y objetivos | Caso, mandante, objetivos; datos sintéticos declarados. |
| 2 | 0:45–2:00 | PPT: C4 contenedores + diagrama de patrones | Microservicios, API Gateway, Event-Driven con **RabbitMQ**, cache-aside, alta disponibilidad. Cambio EP2→EP3: Redis Streams → RabbitMQ. |
| 3 | 2:00–3:00 | Terminal: `docker compose ps` · GitHub (estructura, Dockerfiles, `deployment/aws`) | 11 contenedores, balanceo Nginx con 2 réplicas. **AWS: scripts de EC2, SageMaker y CloudWatch listos pero no ejecutados por falta de acceso a una cuenta AWS** (decirlo con claridad). Justificar SageMaker: rendimiento, costo, flexibilidad. |
| 4 | 3:00–4:15 | `data/` + `model/README.md` + app (sección "Modelo en uso") | Dataset de 20 000 filas, variables, Random Forest con 150 árboles, accuracy 0,87, F1 macro 0,82, recall de EXTREMO 0,65 (limitación). Interpretabilidad: contribución por variable. |
| 5 | 4:15–5:30 | **Swagger**: Authorize → POST /api/v1/riesgo → Execute | Request/response JSON, códigos 200/401/403/404/422, flujo API → IA → PostgreSQL → RabbitMQ → worker. Mostrar la cola en la consola de RabbitMQ. |
| 6 | 5:30–6:30 | Terminal: `.venv\Scripts\pytest tests -v` (o la pestaña Actions en verde) | 27 casos: unitarias, integración, funcionales, interoperabilidad. CI: lint → pruebas → build → e2e. |
| 7 | 6:30–7:30 | Grafana durante la carga · `docs/evidencias/locust/local_stats.csv` | p50 56 ms, p95 73 ms, p99 100 ms, 23 RPS, 0 % de errores (**medición local**). CPU/RAM por servicio. |
| 8 | 7:30–8:30 | App: 401 sin token, analista → 403 en alertas; 429 en login; cabeceras en DevTools | JWT, RBAC, bcrypt, rate limiting, CSP; HTTPS configurado con Caddy para AWS (no verificado en local). |
| 9 | 8:30–9:30 | PPT: tabla Implementado / Probado / Pendiente + costos | Costos estimados (prototipo ≈ USD 78/mes; producción EP2 USD 945/mes), RPO/RTO, optimizaciones. |

---

## 3. Manual de usuario (3–5 min) · audiencia: usuario final

| Tiempo | Pantalla | Narración |
|---|---|---|
| 0:00–0:30 | Pantalla de login | "Para entrar, abra la dirección del sistema e ingrese su usuario y contraseña. Hay dos perfiles: analista, que consulta el riesgo, y administrador, que además ve las alertas." |
| 0:30–1:15 | Pantalla principal | "A la izquierda está el mapa de las comunas; el color indica el último nivel calculado. Abajo, el panel de situación resume las consultas y la cantidad de riesgos extremos del día." |
| 1:15–2:15 | Consulta | "Elija una comuna en la lista o haga clic en el mapa y presione **Calcular riesgo**. El sistema obtiene el clima actual automáticamente. Para simular un escenario, marque *Ingresar variables manualmente*." |
| 2:15–3:15 | Resultado | "Arriba ve el nivel y la confianza. La recomendación indica qué hacer. Las barras muestran la probabilidad de cada nivel, y '¿Por qué este resultado?' lista las variables que más influyeron: rojo aumenta el riesgo y verde lo reduce." |
| 3:15–3:45 | Historial y alertas | "El historial guarda cada consulta. Si inicia sesión como administrador, verá las alertas de riesgo alto o extremo." |
| 3:45–4:30 | Mensajes de error | "*Credenciales inválidas*: revise usuario y clave. *Demasiados intentos*: espere un minuto. *Sesión expirada*: vuelva a ingresar (dura 30 minutos). *Fuente meteorológica no disponible*: use las variables manuales." |
| 4:30–5:00 | Cierre | "Limitaciones: el sistema apoya la decisión, no reemplaza el criterio experto; el modelo se entrenó con datos simulados y cubre 10 comunas." |

---

## 4. Presentación al mandante · 01/12 (15 min, sin PowerPoint)

| Bloque | Tiempo | Quién | Contenido |
|---|---|---|---|
| Pitch | 2 min | Integrante 1 | Igual al video del pitch, en vivo. |
| Demo | ~10 min | Los tres | 1) Login como analista → consulta con clima real (Quilpué) → explicación y recomendación. 2) Simulación de un escenario extremo (manual: 33 °C, 20 %, 38 km/h, 45 días) → EXTREMO. 3) Login como admin → la alerta aparece (RabbitMQ → worker). 4) Historial y panel de situación. 5) Swagger: el mismo cálculo por la API. 6) Grafana con carga: balanceo entre api-1 y api-2, latencia. 7) Resiliencia: `docker compose stop api-1` → sigue respondiendo; `docker compose start api-1`. |
| Resultados y cierre | 3 min | Integrante 3 | Logros (flujo completo, 27 pruebas, carga sin errores), limitaciones (datos sintéticos, AWS no ejecutado por falta de cuenta, servidor único), recomendaciones y continuidad. |

Plan de contingencia: si falla Internet, usar variables manuales (todo funciona sin Open-Meteo, salvo el mapa base). Si falla el equipo, mostrar la cápsula técnica.

### Preguntas probables
| Pregunta | Respuesta corta |
|---|---|
| ¿Por qué RabbitMQ y no Kafka? | Menos de 50 eventos/s; RabbitMQ entrega DLQ y ack con menos operación y costo. |
| ¿Por qué SageMaker? | AIaaS administrado: Training Jobs, endpoint con auto-scaling, métricas de modelo; el contrato JSON permite cambiar de modelo sin tocar la API. |
| ¿Qué pasa si SageMaker cae? | El servicio IA responde con el modelo local (fallback) y lo registra como métrica. |
| ¿El modelo sirve en la realidad? | Aún no: está entrenado con datos sintéticos; hay que reentrenarlo con históricos de CONAF. |
| ¿Por qué no se desplegó en AWS? | No hubo acceso a una cuenta (AWS Academy sin acceso y tarjeta rechazada). Como alternativa lo desplegamos en un servidor Linux propio (notebook Ubuntu, 16 GB) con el mismo Docker Compose; los scripts de AWS están listos y son reproducibles. |
| ¿Cómo se interpreta un resultado? | Por contribución: cada variable se reemplaza por su valor típico y se mide cuánto cambia la probabilidad. |
| ¿Cómo escala? | Réplicas de la API tras el balanceador (HPA en EKS) y auto-scaling del endpoint; medido: 23 RPS sin errores en un solo equipo. |
