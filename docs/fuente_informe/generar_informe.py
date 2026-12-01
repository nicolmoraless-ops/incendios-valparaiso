"""Genera el Informe Técnico Final Integrado (EP1+EP2+EP3, arc42) sobre la plantilla oficial.

Uso:  python docs/fuente_informe/generar_informe.py
Salida: docs/Informe_Tecnico_Final.docx (luego Word actualiza el índice y exporta el PDF).
Los resultados medidos en AWS se leen de docs/evidencias/aws_resultados.json si existe; si no,
el informe los marca explícitamente como pendientes (no se inventan métricas).
"""
import json
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

RAIZ = Path(__file__).resolve().parents[2]
PLANTILLA = RAIZ / "docs" / "fuente_informe" / "plantilla.docx"
SALIDA = RAIZ / "docs" / "Informe_Tecnico_Final.docx"
DIAG = RAIZ / "docs" / "diagramas"
EVID = RAIZ / "docs" / "evidencias"
M = json.loads((RAIZ / "model" / "metricas.json").read_text(encoding="utf-8"))
V = json.loads((RAIZ / "model" / "validacion.json").read_text(encoding="utf-8"))
AWS = json.loads((EVID / "aws_resultados.json").read_text(encoding="utf-8")) if (EVID / "aws_resultados.json").exists() else {}
SM = json.loads((EVID / "sagemaker.json").read_text(encoding="utf-8")) if (EVID / "sagemaker.json").exists() else {}
REPO = "https://github.com/nicolmoraless-ops/incendios-valparaiso"


AWS_EJECUTADO = bool(AWS)
SERV = 'Por no contar con acceso a AWS (sin AWS Academy activo en el equipo y con la tarjeta rechazada al verificar una cuenta personal), la solución se desplegó en un servidor propio: un notebook del equipo con Ubuntu Linux y 16 GB de RAM, con el mismo Docker Compose que se usaría en EC2 (script deployment/servidor/instalar.sh). Este servidor portátil es el que se usa en la demostración; además, el sistema se publicó por HTTPS con Cloudflare Tunnel para las pruebas desde Internet.'
NOEJ = "No ejecutado: sin acceso a una cuenta AWS al cierre (script listo en deployment/aws)"


def aws(clave, defecto="no medido: el despliegue en AWS no se ejecutó"):
    v = AWS
    for k in clave.split("."):
        v = v.get(k, {}) if isinstance(v, dict) else {}
    return v if v not in ({}, None, "") else defecto


def locust(prefijo):
    import csv
    f = EVID / "locust" / f"{prefijo}_stats.csv"
    if not f.exists():
        return None
    return list(csv.DictReader(open(f, encoding="utf-8")))


# ---------------------------------------------------------------- utilidades docx
def _celda_fondo(celda, color):
    tcPr = celda._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    tcPr.append(shd)


class Constructor:
    def __init__(self, doc):
        self.doc = doc

    def p(self, texto, negrita_inicial=None, cursiva=False, tam=None):
        par = self.doc.add_paragraph()
        if negrita_inicial:
            r = par.add_run(negrita_inicial)
            r.bold = True
        r = par.add_run(texto)
        r.italic = cursiva
        if tam:
            for run in par.runs:
                run.font.size = Pt(tam)
        par.paragraph_format.space_after = Pt(4)
        return par._p

    def viñetas(self, items):
        out = []
        for it in items:
            numerado = isinstance(it, str) and it[:1].isdigit() and it[1:3] in (". ", ".")
            par = self.doc.add_paragraph() if numerado else self.doc.add_paragraph(style="List Bullet")
            if numerado:
                par.paragraph_format.left_indent = Cm(0.6)
            if isinstance(it, tuple):
                par.add_run(it[0]).bold = True
                par.add_run(it[1])
            else:
                par.add_run(it)
            par.paragraph_format.space_after = Pt(1)
            out.append(par._p)
        return out

    def tabla(self, encabezados, filas, anchos=None, tam=8.5):
        t = self.doc.add_table(rows=1, cols=len(encabezados))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        trPr = t.rows[0]._tr.get_or_add_trPr()
        rep_hdr = OxmlElement("w:tblHeader")
        rep_hdr.set(qn("w:val"), "true")
        trPr.append(rep_hdr)  # repite el encabezado si la tabla cruza de página
        for i, h in enumerate(encabezados):
            c = t.rows[0].cells[i]
            c.text = ""
            r = c.paragraphs[0].add_run(h)
            r.bold = True
            r.font.size = Pt(tam)
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            _celda_fondo(c, "3B1F0E")
        for fila in filas:
            celdas = t.add_row().cells
            for i, v in enumerate(fila):
                celdas[i].text = ""
                r = celdas[i].paragraphs[0].add_run(str(v))
                r.font.size = Pt(tam)
        if anchos:
            for fila in t.rows:
                for i, w in enumerate(anchos):
                    fila.cells[i].width = Cm(w)
        return t._tbl

    def figura(self, ruta, titulo, ancho_cm=17.2):
        out = []
        par = self.doc.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if Path(ruta).exists():
            par.add_run().add_picture(str(ruta), width=Cm(ancho_cm))
        else:
            r = par.add_run(f"[Captura pendiente: {Path(ruta).name}]")
            r.italic = True
            r.font.color.rgb = RGBColor(0xB9, 0x1C, 0x1C)
        out.append(par._p)
        cap = self.doc.add_paragraph(style="Caption")
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.add_run(titulo)
        out.append(cap._p)
        return out


def bloques(c: Constructor):
    """Contenido por sección. Cada entrada: texto del placeholder → lista de elementos XML."""
    rep = M["por_clase"]
    loc = locust("local")
    agg = next((f for f in loc if f["Name"] == "Aggregated"), None) if loc else None
    loc_aws = locust("aws")
    dom = aws("dominio", "<dominio sslip.io>")
    B = {}

    # ---------------------------------------------------------------- 1
    B["1.1"] = [
        c.p("La Región de Valparaíso concentra incendios de interfaz urbano-forestal recurrentes en la temporada "
            "diciembre–marzo; el de febrero de 2024 en Viña del Mar, Quilpué y Villa Alemana fue uno de los más "
            "graves de la historia del país. Hoy las decisiones preventivas (restringir quemas, reforzar patrullajes, "
            "alistar brigadas) se toman revisando por separado el pronóstico, el estado de la vegetación y la "
            "topografía. Falta un indicador único, rápido, trazable y explicable por comuna."),
        c.p("El sistema clasifica el riesgo de incendio forestal de cada comuna en BAJO, MEDIO, ALTO o EXTREMO "
            "combinando clima en tiempo real (Open-Meteo) con variables territoriales (NDVI y pendiente). Explica "
            "qué variables pesaron en el resultado, recomienda una acción y, ante riesgo ALTO o EXTREMO, genera una "
            "alerta automática para las brigadas. Es un apoyo a la decisión: no reemplaza el juicio experto."),
        c.p("EP1: se corrigió la jerarquía de actores y roles del diagrama de contexto (analista de riesgo y "
            "administrador/jefe de brigada con permisos distintos).", negrita_inicial="Retroalimentación incorporada. "),
        c.p("EP2: la docente indicó (1) fortalecer la validación del modelo y (2) que el avance era insuficiente "
            "para completar la solución. Respuesta: (1) la validación pasó de un único accuracy a precision, recall y "
            "F1 por clase, matriz de confusión, validación cruzada de 5 pliegues, comparación contra tres modelos de "
            "referencia, validación externa sobre un dataset independiente y prueba de robustez (sección 10.4); "
            "(2) se completó la implementación de punta a punta: API, modelo con interpretabilidad, RabbitMQ, "
            "dashboard, seguridad, monitoreo, 27 pruebas automatizadas, prueba de carga, CI/CD y despliegue en un "
            "servidor, con la documentación arc42 de este informe."),
        c.p("EP3: se implementó la mensajería con RabbitMQ (requisito explícito de la evaluación, en reemplazo de "
            "Redis Streams usado en EP2) y se preparó el despliegue del modelo en AWS SageMaker."),
    ]
    B["1.2"] = [
        c.p("Objetivo general: entregar a los equipos de prevención un indicador de riesgo de incendio por comuna, "
            "calculado con IA a partir de datos actuales, explicable y disponible como servicio seguro en la nube."),
        *c.viñetas([
            ("OE1 · ", "Clasificar el riesgo en 4 niveles con un modelo de ML desplegado en una plataforma AIaaS (SageMaker)."),
            ("OE2 · ", "Exponer el resultado mediante una API REST documentada (OpenAPI) y un dashboard con mapa."),
            ("OE3 · ", "Hacer interpretable cada predicción (contribución por variable y recomendación operativa)."),
            ("OE4 · ", "Notificar de forma asíncrona los riesgos ALTO/EXTREMO mediante un bus de mensajes (RabbitMQ)."),
            ("OE5 · ", "Garantizar seguridad (autenticación, roles, HTTPS) y observabilidad (métricas, logs y alertas)."),
            ("OE6 · ", "Verificar la calidad con pruebas automatizadas, pruebas de carga y CI/CD."),
        ]),
        c.p("Metas no funcionales (objetivos, no resultados): p95 de /riesgo < 800 ms, errores 5xx < 1 %, "
            "disponibilidad 99,5 % mensual en el diseño de producción."),
    ]
    B["1.3"] = [c.tabla(["Actor", "Rol / interés", "Interacción con el sistema"], [
        ["Mandante (caso académico): unidad regional de prevención (CONAF / SENAPRED)", "Reducir la probabilidad y el impacto de incendios", "Define criterios de riesgo y usa los reportes"],
        ["Analista de riesgo (rol analista)", "Consultar el riesgo diario por comuna", "Mapa, consulta, explicación, historial"],
        ["Jefe de brigada / administrador (rol admin)", "Actuar ante riesgo ALTO/EXTREMO", "Lo anterior + panel de alertas"],
        ["Municipios y comunidad", "Beneficiarios de la prevención", "Indirecta (medidas preventivas)"],
        ["Equipo de operación TI", "Disponibilidad, seguridad y costos", "Grafana, CloudWatch, CI/CD"],
        ["Proveedores externos", "Datos y plataforma", "Open-Meteo (clima), OpenStreetMap (mapa), AWS"],
    ], [5.2, 5.2, 6.8])]
    B["1.4"] = [
        c.p("Incluido: 10 comunas de la región; login con roles; consulta con clima real o variables manuales "
            "(simulación); clasificación con explicación y recomendación; historial y panel de situación; alertas "
            "asíncronas; API REST con Swagger; monitoreo; pruebas y CI/CD; despliegue en AWS (EC2 + SageMaker) "
            + ("ejecutado." if AWS_EJECUTADO else "preparado en código pero no ejecutado (sin acceso a una cuenta AWS)."),
            negrita_inicial=""),
        c.p("Excluido de esta versión: notificaciones reales por SMS/correo (SNS), datos históricos reales de CONAF "
            "para entrenar, imágenes satelitales en línea (NDVI y pendiente son valores de referencia por comuna) "
            "y el despliegue multi-AZ de producción (queda documentado como diseño)."),
    ]
    # ---------------------------------------------------------------- 2
    B["2.1"] = [c.tabla(["Restricción", "Detalle", "Impacto en la arquitectura"], [
        ["Plataforma cloud", "AWS, región us-east-1 (cuenta usada para el despliegue)", "Servicios: EC2, SageMaker, S3, CloudWatch, IAM"],
        ["AIaaS", "AWS SageMaker exigido por la evaluación", "Training Job + endpoint con el contenedor administrado SKLearn"],
        ["Framework del contenedor", "SageMaker SKLearn 1.2-1 (Python 3.9)", "train.py/inference.py compatibles con Python ≥ 3.9 y scikit-learn 1.2"],
        ["Datos", "Sin acceso a históricos reales de incendios", "Dataset sintético declarado (regla 30-30-30); reemplazable sin cambiar la arquitectura"],
        ["Hardware", "Sin GPU; modelo tabular de 6 variables", "Inferencia en CPU (milisegundos)"],
        ["Mensajería", "RabbitMQ o Kafka exigido por EP3", "RabbitMQ (exchange topic + cola durable + DLQ)"],
        ["Clima", "API pública Open-Meteo, sin SLA", "Caché de 10 min y modo manual de variables"],
    ], [3.6, 6.2, 7.4])]
    B["2.2"] = [c.tabla(["Tipo", "Restricción", "Respuesta"], [
        ["Costos", "Presupuesto académico mínimo", "Prototipo en una EC2 t3.medium; endpoint SageMaker se elimina tras la evaluación"],
        ["Seguridad", "Sin secretos en el repositorio", ".env fuera de git, rol IAM de instancia, claves aleatorias en CI"],
        ["Privacidad", "No se procesan datos personales salvo usuario y rol", "Logs sin datos sensibles; contraseñas con bcrypt"],
        ["Acceso", "Solo personal autorizado", "JWT de 30 min y RBAC (analista / admin)"],
        ["Conectividad", "Dependencia de Internet para clima y mapa", "Degradación controlada: variables manuales"],
        ["Operación", "Equipo de 3 estudiantes, sin guardias 24/7", "Despliegue reproducible (Docker Compose + scripts), CI/CD y alertas"],
        ["Plazo", "Entrega final el 01-12-2026", "Alcance priorizado; producción multi-AZ queda como diseño"],
        ["Acceso a la nube", "Sin cuenta AWS operativa al cierre", "Despliegue en servidor Linux propio (notebook Ubuntu, 16 GB) con el mismo Docker Compose; scripts AWS listos"],
    ], [2.8, 6.0, 8.4])]
    # ---------------------------------------------------------------- 3
    B["3.1"] = [
        *c.figura(DIAG / "01-contexto.png", "Figura 1. C4 nivel 1 – Contexto del sistema (fuente: elaboración propia)."),
        c.p("Usuarios: analista y administrador. Sistemas externos: Open-Meteo (clima actual y lluvia de 30 días), "
            "OpenStreetMap (mapa base), AWS SageMaker (inferencia del modelo) y AWS CloudWatch (logs y métricas). "
            "SNS y la carga batch de históricos de CONAF quedan planificados."),
    ]
    B["3.2"] = [c.tabla(["Interfaz", "Dirección", "Protocolo / formato", "Uso"], [
        ["Navegador → aplicación", "Entrada", "HTTPS (TLS Let's Encrypt), JSON", "Login, consulta, dashboard"],
        ["Clientes API (Postman/curl)", "Entrada", "REST + JWT Bearer, OpenAPI 3", "Consumo empresarial del modelo"],
        ["Open-Meteo", "Salida", "HTTPS GET, JSON", "Temperatura, humedad, viento, precipitación 30 días"],
        ["AWS SageMaker", "Salida", "HTTPS + SigV4 (invoke_endpoint), JSON", "Predicción + explicación"],
        ["OpenStreetMap", "Salida (navegador)", "HTTPS, teselas PNG", "Mapa base"],
        ["CloudWatch Logs", "Salida", "Driver awslogs (HTTPS)", "Logs de los 12 contenedores"],
        ["GitHub Actions", "Entrada (operación)", "SSH", "Despliegue continuo"],
    ], [4.2, 2.8, 5.2, 5.0]),
        c.p("Flujo general: la comuna seleccionada → coordenadas y variables territoriales (PostGIS) → clima "
            "(caché o Open-Meteo) → 6 variables → modelo → nivel, probabilidades y explicación → persistencia → "
            "evento → alerta → visualización en mapa, historial y dashboard."),
    ]
    # ---------------------------------------------------------------- 4
    B["4.1"] = [
        c.p("Arquitectura de microservicios orientada a eventos: un API Gateway (FastAPI, 2 réplicas tras Nginx) "
            "orquesta la consulta; el servicio IA es un adaptador al endpoint de SageMaker con un modelo local de "
            "respaldo; RabbitMQ desacopla la generación de alertas; PostgreSQL/PostGIS persiste consultas "
            "georreferenciadas y Redis cachea el clima. Responde al problema porque entrega en menos de un segundo "
            "un resultado explicable, escala el cómputo de IA por separado (AIaaS) y no bloquea al usuario por "
            "tareas secundarias."),
    ]
    nota_aws = [] if AWS_EJECUTADO else [c.p(
        "Estado real: el Training Job, el endpoint, la configuración de CloudWatch y la infraestructura EC2 están "
        "implementados como scripts reproducibles (deployment/aws), pero no se ejecutaron porque al cierre el equipo no "
        "tuvo acceso a una cuenta AWS. El servicio IA funciona hoy con el backend local y conmuta a SageMaker solo con "
        "la variable MODELO_BACKEND=sagemaker; la ruta de fallback está probada.", negrita_inicial="")]
    B["4.2"] = [
        c.p(f"Modelo: RandomForestClassifier (scikit-learn), versión {M['version']}, 6 variables, 4 clases. "
            "Se eligió porque los datos son tabulares, entrena en minutos sin GPU, entrega probabilidades por clase "
            "y su comportamiento es explicable."),
        c.p("Plataforma AIaaS: AWS SageMaker. El mismo train.py se ejecuta en un Training Job (contenedor "
            "administrado SKLearn, ml.m5.large) que lee el dataset desde S3 y deja model.tar.gz en S3; un endpoint "
            "en tiempo real (ml.t2.medium, inference.py) responde con nivel, probabilidades y explicación. "
            "Estrategia de consumo: el servicio IA interno invoca el endpoint con el rol IAM de la instancia (sin "
            "claves) y, si falla, responde con el modelo local (fallback, contador ia_fallback_local_total)."),
        c.tabla(["Criterio", "Justificación de SageMaker (IE6)"], [
            ["Rendimiento", "Endpoint dedicado con auto-scaling 1–2 instancias por invocaciones; latencia del modelo en milisegundos (métrica ModelLatency en CloudWatch)."],
            ["Costo", "Training Job pagado por segundos (~5 min por entrenamiento); endpoint ml.t2.medium ≈ USD 0,056/h, o serverless con pago por uso; se apaga fuera de uso."],
            ["Flexibilidad", "Contrato JSON idéntico al modelo local: cambiar de algoritmo o versión no toca la API; despliegues versionados (model.tar.gz en S3)."],
            ["Operación", "Infraestructura administrada (parches, escalado, logs y métricas automáticas), evita mantener servidores de inferencia."],
        ], [3.2, 14.0]),
        *nota_aws,
    ]
    B["4.3"] = [c.tabla(["Patrón / principio", "Implementación real", "Aporte"], [
        ["Microservicios", "api, ia, worker, frontend con imagen y ciclo propios", "Escalado independiente; el modelo cambia sin redesplegar la API"],
        ["API Gateway", "La API es la única entrada; IA exige X-Internal-Key", "Seguridad y métricas centralizadas"],
        ["Event-Driven / Pub-Sub", "RabbitMQ: exchange topic riesgo, cola durable alertas, DLQ, ack manual", "La respuesta no espera la alerta; nuevos consumidores sin tocar la API"],
        ["Cache-aside", "Redis, clave clima:lat:lon, TTL 600 s", "Menor latencia y protección de la cuota externa"],
        ["Alta disponibilidad", "2 réplicas de API, health checks, proxy_next_upstream, fallback del modelo", "Tolerancia a la caída de una réplica o del endpoint"],
        ["Seguridad por diseño", "TLS, JWT+RBAC, bcrypt, rate limiting, CSP, contenedores no root", "Defensa en profundidad"],
        ["Observabilidad", "Prometheus/Grafana + CloudWatch + logs JSON con X-Request-ID", "Detección y trazabilidad de fallas"],
    ], [3.4, 7.4, 6.4])]
    B["4.4"] = [c.tabla(["Decisión", "Alternativa", "Motivo de descarte"], [
        ["RabbitMQ", "Kafka (Amazon MSK)", "< 50 eventos/s: Kafka está sobredimensionado y su costo mínimo es alto"],
        ["SageMaker endpoint", "Lambda con el modelo empaquetado", "SageMaker es el AIaaS exigido y entrega Training Jobs, versionado y métricas de modelo"],
        ["EC2 + Docker Compose (prototipo)", "EKS / ECS Fargate", "Costo y tiempo; los manifiestos de Kubernetes quedan listos para producción"],
        ["Random Forest en CPU", "Red neuronal con GPU", "Datos tabulares de 6 variables: la GPU no aporta y encarece"],
        ["PostgreSQL + PostGIS", "DynamoDB / MongoDB", "Consultas espaciales e integridad relacional"],
        ["Caddy + sslip.io (TLS)", "ALB + ACM con dominio propio", "Sin dominio en el prototipo; certificado real gratuito"],
    ], [4.0, 4.4, 8.8])]
    # ---------------------------------------------------------------- 5
    B["5.1"] = [*c.figura(DIAG / "02-contenedores.png", "Figura 2. C4 nivel 2 – Contenedores (fuente: elaboración propia).")]
    B["5.2"] = [*c.figura(DIAG / "03-componentes.png", "Figura 3. C4 nivel 3 – Componentes del API Gateway y del servicio IA (fuente: elaboración propia).")]
    B["5.3"] = [c.tabla(["Módulo (src/)", "Elementos de código", "Responsabilidad"], [
        ["api/app/main.py", "calcular_riesgo(), historial(), resumen(), info_modelo(), alertas()", "Endpoints REST y orquestación del flujo"],
        ["api/app/auth.py", "crear_token(), usuario_actual(), requiere_rol()", "JWT HS256 y RBAC"],
        ["api/app/clima.py", "obtener(lat, lon)", "Open-Meteo + cache-aside en Redis"],
        ["api/app/bus.py", "publicar(evento), disponible()", "Publicación AMQP con confirmaciones y reintento"],
        ["ia/app.py", "predecir_riesgo(), _local(), _verificar()", "Adaptador SageMaker, fallback y clave interna"],
        ["ia/explicar.py", "predecir(modelo, features, referencia, valores)", "Probabilidades, contribución por variable y recomendación"],
        ["ia/train.py · ia/inference.py", "generar_dataset(), entrenar(); model_fn/input_fn/predict_fn/output_fn", "Entrenamiento (Docker/SageMaker) e inferencia en el endpoint"],
        ["worker/worker.py", "declarar_topologia(), procesar(), al_recibir()", "Consumo de la cola, alertas, DLQ"],
    ], [3.8, 7.2, 6.2]),
        c.p("C4 nivel 4 (código) presentado como mapa de módulos: un diagrama de clases no aporta más porque el "
            "código es funcional y cada módulo tiene una responsabilidad única."),
    ]
    B["5.4"] = [
        c.p("Alta cohesión y bajo acoplamiento: la API no conoce el algoritmo (solo el contrato JSON del servicio "
            "IA); el worker solo conoce el formato del evento; los servicios no guardan estado (JWT), por lo que "
            "cualquier réplica atiende cualquier solicitud. La persistencia se concentra en PostgreSQL."),
        c.tabla(["Endpoint", "Rol", "Descripción"], [
            ["POST /api/v1/auth/login", "público (10/min por IP)", "JWT de 30 min"],
            ["POST /api/v1/riesgo", "analista, admin", "Clasificación con explicación y recomendación"],
            ["GET /api/v1/comunas · /consultas · /resumen · /modelo", "autenticado", "Mapa, historial, dashboard, métricas del modelo"],
            ["GET /api/v1/alertas", "admin", "Alertas generadas por el worker"],
            ["GET /health · /ready · /metrics", "interno", "Liveness, readiness, Prometheus"],
            ["GET /api/docs · /api/openapi.json", "público", "Documentación Swagger/OpenAPI"],
        ], [6.4, 3.6, 7.2]),
        *c.figura(EVID / "captura_swagger.jpg", "Figura 4b. Documentación OpenAPI/Swagger publicada en /api/docs.", 13),
    ]
    # ---------------------------------------------------------------- 6
    B["6.1"] = [*c.viñetas([
        "1. Dataset: data/dataset_incendios_sintetico.csv (20 000 filas, semilla 42) se sube a S3.",
        "2. Training Job SageMaker (ml.m5.large, contenedor SKLearn): partición 80/20 estratificada, validación cruzada de 5 pliegues, entrenamiento y métricas.",
        "3. Artefacto model.tar.gz (modelo.joblib + metricas.json con valores de referencia) versionado en S3; métricas del job en CloudWatch.",
        "4. El mismo train.py se ejecuta en la etapa de build del contenedor IA (modelo local de respaldo, reproducible).",
    ])]
    B["6.2"] = [*c.viñetas([
        "1. El usuario envía POST /api/v1/riesgo (HTTPS → Caddy → Nginx least_conn → api-1/api-2).",
        "2. La API valida el JWT y el rol (401/403) y los datos con Pydantic (422).",
        "3. Obtiene el clima: Redis (hit) u Open-Meteo (miss, SETEX 600 s); o usa las variables manuales.",
        "4. Agrega NDVI y pendiente de la comuna (PostGIS) y llama al servicio IA (X-Internal-Key).",
        "5. El servicio IA invoca el endpoint de SageMaker → nivel, probabilidades, confianza, explicación y recomendación.",
        "6. La API guarda la consulta con su geometría y publica riesgo.calculado.<nivel> en RabbitMQ.",
        "7. Responde al usuario; en paralelo, el worker consume el evento y, si es ALTO/EXTREMO, registra la alerta.",
    ])]
    B["6.3"] = [
        *c.figura(DIAG / "06-secuencia.png", "Figura 4. Diagrama de secuencia de una consulta de riesgo (fuente: elaboración propia)."),
        c.tabla(["Falla", "Tratamiento"], [
            ["Réplica de API caída", "Nginx reintenta en la otra réplica (proxy_next_upstream, max_fails=3)"],
            ["Open-Meteo no responde", "503 controlado: el usuario puede enviar variables manuales; la caché evita llamadas repetidas"],
            ["Endpoint SageMaker falla", "Reintento del SDK (2 intentos) y fallback al modelo local; métrica y alerta FallbackModeloLocal"],
            ["RabbitMQ no disponible", "La consulta se responde igual; evento no publicado queda en logs y en eventos_publicados_total{resultado=error}"],
            ["Error de BD en el worker", "nack con reencolado: el mensaje se reprocesa (at-least-once)"],
            ["Mensaje inválido", "nack sin reencolado → cola alertas.dlq (alerta MensajesEnColaMuerta)"],
        ], [4.6, 12.6]),
        c.p("Interoperabilidad: contratos JSON versionados (/v1) documentados con OpenAPI y validados en ambos "
            "extremos; eventos JSON en AMQP consumibles desde cualquier lenguaje. Pruebas CP-14, CP-22 y CP-23."),
    ]
    # ---------------------------------------------------------------- 7
    B["7.1"] = [
        *c.figura(DIAG / "07-despliegue-implementado.png", ("Figura 5. Despliegue implementado en AWS (fuente: elaboración propia)." if AWS_EJECUTADO else "Figura 5. Despliegue en AWS preparado en código (EC2 + SageMaker + CloudWatch); no ejecutado al cierre por falta de acceso a una cuenta AWS.")),
        c.tabla(["Recurso", "Configuración", "Estado"], [
            ["EC2", f"t3.medium (2 vCPU, 4 GiB, CPU sin GPU), Ubuntu 24.04, EBS gp3 30 GB cifrado, IP elástica → {dom}", aws("estado.ec2", NOEJ)],
            ["SageMaker Training", "ml.m5.large, contenedor sagemaker-scikit-learn:1.2-1", aws("estado.training", NOEJ)],
            ["SageMaker Endpoint", "incendios-riesgo-rf, ml.t2.medium, auto-scaling 1–2", aws("estado.endpoint", NOEJ)],
            ["S3", "Bucket por defecto de SageMaker: dataset y model.tar.gz", aws("estado.s3", NOEJ)],
            ["CloudWatch", "Log group /incendios-valparaiso/app, dashboard y 3 alarmas", aws("estado.cloudwatch", NOEJ)],
            ["IAM", "Rol de instancia y rol de ejecución SageMaker de mínimo privilegio", aws("estado.iam", NOEJ)],
        ], [3.0, 9.4, 4.8]),
        *([] if AWS_EJECUTADO else [c.p(SERV, negrita_inicial="Despliegue utilizado: ")]),
        c.p("El diseño de producción (EP2) se mantiene como evolución: EKS multi-AZ, ALB + WAF, RDS Multi-AZ, "
            "ElastiCache, Amazon MQ y Secrets Manager (Figura 6)."),
        *c.figura(DIAG / "05-despliegue.png", "Figura 6. Diseño de despliegue de producción multi-AZ (EP2, propuesto).", 15.5),
    ]
    B["7.2"] = [c.tabla(["Servicio", "Imagen / tecnología", "Health check", "Estado"], [
        ["caddy", "caddy:2.8 (TLS, HSTS, redirección HTTP→HTTPS)", "—", "Implementado"],
        ["lb", "nginx:1.27 (least_conn, rate limit 30 r/s API y 10 r/min login, CSP)", "GET /nginx-health", "Implementado y probado"],
        ["api-1, api-2", "Python 3.12 slim multi-stage, usuario no root", "/health, /ready", "Implementado y probado"],
        ["ia", "Python 3.12; etapa 1 entrena, etapa 2 sirve", "/health", "Implementado y probado"],
        ["worker", "Python 3.12 + pika", "proceso (restart)", "Implementado y probado"],
        ["rabbitmq / db / redis", "rabbitmq:3.13, postgis 16-3.4, redis 7.4", "diagnostics / pg_isready / PING", "Implementado y probado"],
        ["prometheus / grafana", "v2.54 / 11.2 (dashboard aprovisionado de 14 paneles)", "—", "Implementado y probado"],
    ], [3.0, 8.0, 3.4, 2.8]),
        c.p("Orquestación: Docker Compose en EC2 para el prototipo; manifiestos de Kubernetes listos para EKS "
            "(deployment/k8s: HPA 3–10 para la API, PDB, probes, NetworkPolicy, StatefulSet de RabbitMQ)."),
    ]
    B["7.3"] = [
        c.p("GitHub Actions (.github/workflows/ci-cd.yml) en cada push y pull request:"),
        *c.viñetas([
            ("calidad: ", "ruff (lint) + 15 pruebas unitarias y de integración con reporte JUnit."),
            ("build-e2e: ", "construye las imágenes, levanta los 11 contenedores con secretos efímeros (docker compose up --wait) y ejecuta las 12 pruebas funcionales."),
            ("deploy: ", "en push a main, por SSH a EC2: git pull + docker compose up --wait; verificación HTTPS del /health y rollback automático al commit anterior si falla."),
        ]),
        c.p(f"Evidencia: ejecución exitosa de calidad y build-e2e en {REPO}/actions (commit 4c40394). "
            "El modelo se reentrena de forma reproducible en el build y en el Training Job de SageMaker."),
    ]
    filas_costo = [
        ["EC2 t3.medium (24/7)", "USD 0,0416/h", "≈ USD 30,4"],
        ["EBS gp3 30 GB + IP elástica", "USD 0,08/GB-mes + USD 0,005/h", "≈ USD 6,1"],
        ["SageMaker endpoint ml.t2.medium (24/7)", "USD 0,056/h", "≈ USD 40,9"],
        ["SageMaker Training ml.m5.large (~5 min/semana)", "USD 0,115/h", "< USD 0,1"],
        ["S3 + CloudWatch Logs (~1 GB)", "", "≈ USD 0,6"],
        ["Total prototipo (estimado)", "", "≈ USD 78/mes (≈ USD 37 con endpoint serverless)"],
    ]
    B["7.4"] = [
        c.tabla(["Recurso (prototipo en AWS us-east-1, estimado)", "Precio de referencia", "Mes"], filas_costo, [7.6, 4.8, 4.8]),
        c.p(f"Gasto real de la ejecución en AWS: {aws('costo_real', 'no aplica: el despliegue en AWS no se ejecutó (el prototipo corrió en un equipo local sin costo de nube)')}. "
            "Diseño de producción multi-AZ (EP2, AWS Pricing Calculator): USD 945,51/mes on-demand, optimizable a ≈ USD 780."),
        c.p("Capacidad: la carga esperada es ~6 RPS sostenidos con picos de 50 RPS en temporada. Medición local "
            f"(Locust, 40 usuarios): {agg['Requests/s'][:5] if agg else '—'} RPS sin errores con p95 de "
            f"{agg['95%'] if agg else '—'} ms, por lo que una instancia cubre la carga sostenida; los picos se cubren "
            "escalando la API (HPA en EKS) y el endpoint (auto-scaling 1–2)."),
    ]
    # ---------------------------------------------------------------- 8
    B["8.1"] = [c.tabla(["Control", "Implementación", "Verificación"], [
        ["Autenticación", "JWT HS256 de 30 min; contraseñas bcrypt (costo 12)", "CP-07, CP-08, CP-10, CP-16, CP-17"],
        ["Autorización", "RBAC analista/admin; IA solo con X-Internal-Key (hmac.compare_digest)", "CP-09, CP-12, CP-18"],
        ["Cifrado en tránsito", "HTTPS con Let's Encrypt (Caddy), HSTS, redirección HTTP→HTTPS; SageMaker vía HTTPS + SigV4",
         "CP-26 en AWS" if AWS_EJECUTADO else "CP-26 aprobado sobre HTTPS público (Cloudflare Tunnel hacia el equipo local): HSTS y redirección 301 HTTP→HTTPS; Caddy + Let's Encrypt queda configurado para EC2"],
        ["Cifrado en reposo", "EBS cifrado; S3 con cifrado por defecto", "Configuración de infra.py" + ("" if AWS_EJECUTADO else " (no ejecutado)")],
        ["Secretos", ".env fuera del repositorio; rol IAM de instancia (sin claves en el servidor); secretos efímeros en CI", "Revisión del repositorio"],
        ["Rate limiting", "Nginx: 30 r/s por IP en la API y 10 r/min en el login (HTTP 429)", "CP-27"],
        ["Cabeceras", "CSP, X-Frame-Options DENY, nosniff, Referrer-Policy", "CP-26"],
        ["Superficie de red", "Security group: 443/80 públicos, 22 solo IP del equipo; Prometheus, RabbitMQ y BD sin puertos públicos", "infra.py, docker-compose.aws.yml"],
        ["Contenedores", "Imágenes slim multi-stage, usuario no root (UID 10001)", "Dockerfiles"],
    ], [3.0, 9.0, 5.2])]
    B["8.2"] = [
        c.p("Métricas de aplicación con Prometheus (scrape cada 10 s de api, ia, worker y RabbitMQ) y dashboard de "
            "Grafana aprovisionado con 14 paneles: servicios arriba, RPS por réplica, latencia p50/p95/p99, códigos "
            "HTTP (401/403/429), latencia de inferencia, clasificaciones por nivel, CPU y memoria por servicio, "
            "colas de RabbitMQ, eventos publicados/consumidos e inferencias por backend (local/SageMaker)."),
        c.p("Reglas de alerta: LatenciaP95Alta, TasaErrores5xx, ServicioCaido, RiesgoExtremoDetectado, "
            "ColaAlertasAcumulada, MensajesEnColaMuerta y FallbackModeloLocal. CloudWatch agrega logs centralizados "
            "de todos los contenedores, métricas de EC2 y del endpoint (Invocations, ModelLatency) y 3 alarmas. "
            "Trazabilidad: logs JSON con X-Request-ID propagado de Nginx a la API, al servicio IA y al evento."),
        *c.figura(EVID / "captura_grafana.jpg", "Figura 7. Dashboard de Grafana con datos reales durante una prueba de carga local (Locust, ~18 RPS).", 16),
    ]
    B["8.3"] = [c.p("PostgreSQL 16 + PostGIS: tablas comunas (geometría e índice GiST), usuarios, consultas (variables, "
                    "nivel, probabilidades, confianza, explicación, versión y backend del modelo, geometría) y alertas. "
                    "La API usa un pool de 2–10 conexiones; el worker inserta alertas con at-least-once. Integración "
                    "síncrona por REST/JSON y asíncrona por AMQP; los contratos se prueban en CI.")]
    B["8.4"] = [c.tabla(["Escenario", "Prototipo implementado", "Diseño de producción"], [
        ["Caída de una réplica de API", "Failover automático en Nginx (< 1 s)", "HPA + PDB en EKS"],
        ["Caída del endpoint SageMaker", "Fallback al modelo local", "Endpoint con 2+ instancias en AZ distintas"],
        ["Caída de la instancia EC2", "restart: unless-stopped; recreación con infra.py (RTO ≈ 15 min)", "Multi-AZ, RTO < 5 min"],
        ["Pérdida de datos", "Volúmenes en EBS; RPO = último snapshot manual", "RDS Multi-AZ (RPO ≈ 0), PITR 5 min, backup diario"],
        ["Disponibilidad objetivo", "No medida en periodo prolongado", "99,5 % mensual (objetivo)"],
    ], [4.2, 6.6, 6.4])]
    # ---------------------------------------------------------------- 9
    B["9.1"] = [c.tabla(["Decisión", "Razón", "Impacto"], [
        ["Cambiar Redis Streams → RabbitMQ", "Requisito de EP3 (middleware RabbitMQ/Kafka); DLQ y confirmaciones nativas", "Redis queda solo como caché; topología declarada por el worker"],
        ["Servicio IA como adaptador de SageMaker", "Desacopla la API de la plataforma de inferencia", "Cambio de modelo o plataforma sin tocar la API; fallback local"],
        ["Explicación por perturbación (mediana de referencia)", "Interpretabilidad local sin librerías pesadas, en 1 llamada", "El usuario ve por qué y qué hacer"],
        ["EC2 + Compose para el prototipo", "Costo y plazo", "Un solo servidor (no multi-AZ): riesgo aceptado y documentado"],
        ["Caddy + sslip.io", "TLS real sin dominio", "HTTPS verificable en la demo"],
        ["CI con pruebas e2e en Docker", "Detectar fallas de integración antes de desplegar", "Pipeline de ~6 min con 27 pruebas"],
    ], [4.6, 6.4, 6.2])]
    B["9.2"] = [c.tabla(["Componente", "Implementado", "Probado/validado", "Propuesto"], [
        ["Flujo completo login → clima → IA → PostGIS → RabbitMQ → alerta", "Sí", "Sí (local, CI)", ""],
        ["Interpretabilidad y recomendación", "Sí", "Sí (CP-05, CP-11, CP-19)", ""],
        ["2 réplicas + balanceo + failover", "Sí", "Sí (CP-24)", ""],
        ["Seguridad JWT/RBAC/bcrypt/rate limit/CSP", "Sí", "Sí (CP-07…CP-10, CP-16…CP-18, CP-26, CP-27)", ""],
        ["HTTPS público (demo)", "Sí (Cloudflare Tunnel)", "Sí (CP-26, carga 0 % error)", ""],
        ["HTTPS (Caddy) + CloudWatch en EC2", "Sí (scripts)", aws("validado.ec2", "No (sin cuenta AWS)"), ""],
        ["SageMaker Training Job + endpoint + fallback", "Sí", aws("validado.sagemaker", "No (sin cuenta AWS); fallback local probado"), ""],
        ["CI/CD GitHub Actions", "Sí", "Sí (calidad y build-e2e en verde)", "Deploy automático requiere secretos"],
        ["EKS multi-AZ, RDS, ElastiCache, Amazon MQ, WAF", "Manifiestos K8s", "No", "Sí"],
        ["Datos reales de CONAF/DMC, SNS", "No", "No", "Sí"],
    ], [6.6, 2.4, 5.2, 3.0])]
    # ---------------------------------------------------------------- 10
    B["10.1"] = [c.tabla(["ID", "Tipo", "Caso", "Esperado"], [
        ["CP-01–06", "Unitaria (modelo)", "Dataset reproducible, regla 30-30-30, métricas mínimas, artefacto, predicción extrema y húmeda", "Asserts de nivel, probabilidades y explicación"],
        ["CP-07–10", "Unitaria (seguridad)", "JWT válido, vencido/alterado, RBAC, bcrypt", "401 / 403 / hash seguro"],
        ["CP-11–15", "Integración (servicio IA)", "Predicción con/sin clave, rangos, OpenAPI y métricas, info del modelo", "200 / 401 / 422"],
        ["CP-16–18", "Funcional (seguridad)", "Login, endpoint sin token, alertas por rol", "JWT / 401 / 403"],
        ["CP-19", "E2E", "Consulta completa y persistencia en historial", "200, EXTREMO, en historial"],
        ["CP-20–21", "Funcional", "Comuna inexistente, variables fuera de rango", "404 / 422"],
        ["CP-22", "Interoperabilidad asíncrona", "API → RabbitMQ → worker → BD", "Alerta en ≤ 10 s"],
        ["CP-23", "Interoperabilidad externa", "Clima real Open-Meteo", "fuente open-meteo"],
        ["CP-24", "Disponibilidad", "Balanceo entre réplicas", "api-1 y api-2 responden"],
        ["CP-25–27", "Documentación y seguridad", "Swagger, cabeceras/HTTPS, rate limiting", "200 / CSP-HSTS / 429"],
    ], [1.8, 3.4, 7.6, 4.4]),
        c.p(f"Detalle completo de los 27 casos: {REPO}/blob/main/docs/evidencias/casos_de_prueba.md"),
    ]
    filas_pr = [
        ["Unitarias + integración", "Local (Python 3.12)", "15/15 aprobadas", "pruebas/junit-unit-integracion.xml"],
        ["Funcionales (12)", "Local, Docker Compose", "12/12 aprobadas", "pruebas/junit-funcionales-local.xml"],
        ["Pipeline completo", "GitHub Actions (ubuntu-latest)", "Aprobado (27/27)", "Pestaña Actions, artefactos reporte-*"],
        ["Funcionales sobre HTTPS público", "Equipo local expuesto con Cloudflare Tunnel", "12/12 aprobadas", "pruebas/junit-funcionales-tunel-https.xml"],
        ["Funcionales sobre HTTPS", "AWS EC2", aws("pruebas_aws", "No ejecutado (sin cuenta AWS)"), "—"],
    ]
    B["10.2"] = [c.tabla(["Suite", "Entorno", "Resultado", "Evidencia (docs/evidencias/)"], filas_pr, [3.6, 4.4, 3.6, 5.6])]
    fil_rend = []
    for nombre, filas in (("Local (Docker Desktop, Windows)", loc), ("Local vía HTTPS público (Cloudflare Tunnel, 30 usuarios)", locust("tunel")),
                          ("AWS EC2 t3.medium (HTTPS)", loc_aws)):
        a = next((f for f in filas if f["Name"] == "Aggregated"), None) if filas else None
        if a:
            n, fa = int(a["Request Count"]), int(a["Failure Count"])
            fil_rend.append([nombre, n, f"{100 * fa / max(n, 1):.2f} %", a["50%"], a["95%"], a["99%"], f"{float(a['Requests/s']):.1f}"])
        else:
            fil_rend.append([nombre, "no ejecutado (sin cuenta AWS)", "", "", "", "", ""])
    B["10.3"] = [
        c.tabla(["Entorno", "Solicitudes", "% error", "p50 (ms)", "p95 (ms)", "p99 (ms)", "RPS"], fil_rend, [5.0, 2.2, 1.8, 1.8, 1.8, 1.8, 1.6]),
        c.p("Herramienta: Locust 2.31, 40 usuarios concurrentes, rampa de 5 usuarios/s, 2–3 min; mezcla 70 % "
            "consultas con variables manuales, 10 % con clima real y 20 % lecturas. El token se obtiene una vez "
            "(el login tiene rate limiting). Por endpoint (local): POST /riesgo manual p50 58 ms y p95 76 ms; "
            "con clima real p95 98 ms y p99 510 ms (miss de caché hacia Open-Meteo); lecturas p95 ≤ 7 ms. "
            f"CPU/RAM: {aws('recursos', 'bajo ~18 RPS (docker stats): ia 7 % CPU y 157 MiB, cada API 4–5 % y ~60 MiB, RabbitMQ 171 MiB, PostgreSQL 86 MiB; total ≈ 0,74 GiB de RAM')}. "
            "A través de Internet (HTTPS por Cloudflare Tunnel) el p95 sube a 130 ms por el trayecto de red, también sin errores. "
            "Meta p95 < 800 ms: cumplida en ambas mediciones."),
    ]
    mc = M["matriz_confusion"]["valores"]
    B["10.4"] = [
        c.tabla(["Métrica (prueba, n = 4 000)", "Valor"], [
            ["Accuracy", f"{M['accuracy']:.3f}"], ["Precision macro", f"{M['precision_macro']:.3f}"],
            ["Recall macro", f"{M['recall_macro']:.3f}"], ["F1 macro", f"{M['f1_macro']:.3f}"],
            ["F1 macro validación cruzada (k = 5)", f"{M['validacion_cruzada_f1_macro']['media']:.3f} ± {M['validacion_cruzada_f1_macro']['desviacion']:.3f}"],
        ], [9.0, 8.2]),
        c.tabla(["Clase", "Precision", "Recall", "F1", "Soporte", "Matriz de confusión (fila real: BAJO, MEDIO, ALTO, EXTREMO)"],
                [[k, f"{rep[k]['precision']:.2f}", f"{rep[k]['recall']:.2f}", f"{rep[k]['f1']:.2f}", rep[k]["soporte"],
                  "  ".join(f"{v:>4}" for v in mc[i])] for i, k in enumerate(["BAJO", "MEDIO", "ALTO", "EXTREMO"])],
                [2.0, 1.8, 1.6, 1.4, 1.6, 8.8]),
        c.p("Dataset sintético de 20 000 filas; hiperparámetros: 150 árboles, profundidad 12, min_samples_leaf 3, "
            "class_weight balanced, semilla 42. Importancia de variables: humedad 0,34 · temperatura 0,34 · viento "
            "0,15 · días sin lluvia 0,09 · pendiente 0,04 · NDVI 0,03. Las métricas miden el aprendizaje de la regla "
            "con que se etiquetó el dataset, no la predicción de incendios reales."),
        c.p("Validación reforzada (respuesta a la retroalimentación de EP2, src/ia/validacion.py):", negrita_inicial=""),
        c.tabla(["Modelo (misma partición de prueba)", "Accuracy", "F1 macro", "Recall EXTREMO"],
                [[k, f"{v['accuracy']:.3f}", f"{v['f1_macro']:.3f}", f"{v['recall_extremo']:.3f}"]
                 for k, v in V["comparacion_baselines"].items()], [8.6, 2.8, 2.8, 3.0]),
        c.p(f"Validación externa (dataset independiente de {V['validacion_externa']['filas']} filas, semilla "
            f"{V['validacion_externa']['semilla']}, no visto en el entrenamiento): accuracy "
            f"{V['validacion_externa']['accuracy']:.3f}, F1 macro {V['validacion_externa']['f1_macro']:.3f}: el modelo "
            f"generaliza sin degradarse. Robustez: con ruido de ±5 % en las entradas se mantiene el "
            f"{V['robustez']['predicciones_sin_cambio'] * 100:.1f} % de las predicciones. Hallazgo: la regresión "
            "logística logra mayor recall en EXTREMO (0,90) a costa de menor accuracy y F1; como en prevención el "
            "falso negativo de un día extremo es el error más costoso, se registra como la principal oportunidad de "
            "optimización (ajuste del umbral de decisión o ensamble)."),
    ]
    B["10.5"] = [
        c.p("Cada respuesta incluye el nivel, la confianza, la probabilidad por nivel, los factores ordenados por "
            "contribución y una recomendación operativa. Ejemplo real (Quilpué, 33 °C, 20 % HR, 38 km/h, 45 días): "
            "EXTREMO con confianza 0,74; «Humedad relativa 20 % (referencia 55) aumenta la probabilidad de EXTREMO "
            "en 74 puntos»; recomendación: activar protocolo preventivo y coordinar con SENAPRED y el municipio. "
            "El mapa colorea cada comuna con su último nivel y el panel muestra la distribución de las últimas 24 h."),
        *c.figura(EVID / "captura_explicacion.jpg", "Figura 8. Resultado interpretable de una consulta (nivel, probabilidades, factores y recomendación).", 15),
    ]
    B["10.6"] = [*c.viñetas([
        ("Modelo: ", "recall de EXTREMO 0,65 frente a 0,90 de la regresión logística: ajustar el umbral de EXTREMO por costo de falso negativo o combinar ambos modelos, aumentar ejemplos extremos y reentrenar con datos reales."),
        ("Latencia: ", "el p99 con clima real (~510 ms) se debe a fallos de caché; precargar la caché de las 10 comunas cada 10 min."),
        ("Costo: ", "endpoint serverless o apagado fuera de horario; Savings Plans en EC2."),
        ("Disponibilidad: ", "pasar de una EC2 a EKS multi-AZ con RDS y Amazon MQ administrados (diseño EP2)."),
        ("Calidad: ", "agregar pruebas de contrato del endpoint SageMaker en CI y monitoreo de drift de las variables de entrada."),
    ])]
    # ---------------------------------------------------------------- 11
    B["11.1"] = [c.tabla(["Riesgo", "Prob. / impacto", "Mitigación"], [
        ["Modelo entrenado con datos sintéticos", "Alta / alto", "Declarado; uso solo como apoyo; plan de reentrenamiento con CONAF/DMC"],
        ["Falla de Open-Meteo", "Media / medio", "Caché de 10 min y variables manuales"],
        ["Falla o costo del endpoint SageMaker", "Media / medio", "Fallback local, alarma de latencia, eliminación del endpoint fuera de uso"],
        ["Servidor único (notebook Ubuntu en la demo; EC2 en el diseño)", "Media / alto", "Instalación en un comando (instalar.sh / infra.py), respaldo en video; diseño multi-AZ documentado"],
        ["Credenciales expuestas", "Baja / alto", ".env fuera de git, rol IAM, SSH restringido por IP"],
        ["Abuso de la API", "Media / medio", "Rate limiting, JWT, CSP"],
        ["Vencimiento del certificado o de la sesión AWS", "Baja / medio", "Renovación automática de Caddy; checklist previo a la demo"],
    ], [5.0, 3.0, 9.2])]
    B["11.2"] = [c.p("Limitaciones: datos sintéticos; NDVI y pendiente estimados por comuna; 10 comunas; un solo "
                     "servidor sin backups automáticos; notificaciones simuladas por log; disponibilidad no medida en un "
                     "periodo prolongado. Para uso productivo se requieren datos históricos reales validados por expertos, "
                     "despliegue multi-AZ con servicios administrados, backups, Secrets Manager y una evaluación formal "
                     "de seguridad.")]
    # ---------------------------------------------------------------- 12
    B["12.1"] = [c.tabla(["Término", "Definición"], [
        ["AIaaS", "IA como servicio: plataforma administrada para entrenar y servir modelos (SageMaker)"],
        ["AMQP / RabbitMQ", "Protocolo y broker de mensajería; exchange, cola, ack y DLQ"],
        ["arc42 / C4", "Plantilla de documentación de arquitectura / modelo de diagramas en 4 niveles"],
        ["Cache-aside", "Patrón: leer de caché y, si falta, consultar la fuente y guardar con TTL"],
        ["DLQ", "Cola de mensajes muertos: recibe eventos que no se pudieron procesar"],
        ["Endpoint", "URL de inferencia de SageMaker que responde predicciones"],
        ["JWT / RBAC", "Token firmado de sesión / control de acceso por roles"],
        ["NDVI", "Índice de vegetación de diferencia normalizada"],
        ["p50/p95/p99", "Percentiles de latencia: el 50/95/99 % de las solicitudes es más rápido que ese valor"],
        ["Random Forest", "Conjunto de árboles de decisión que vota la clase"],
        ["RPO / RTO", "Pérdida de datos tolerable / tiempo máximo de recuperación"],
        ["Regla 30-30-30", "Criterio de CONAF: >30 °C, <30 % humedad y >30 km/h de viento"],
        ["TLS / HSTS", "Cifrado en tránsito / obligación de usar HTTPS en el navegador"],
    ], [3.6, 13.6])]
    # ---------------------------------------------------------------- 13
    B["13.1"] = [c.p("Funciona y está probado: flujo completo con clima real, modelo con explicación, alertas por "
                     "RabbitMQ, API documentada, dashboard, seguridad y monitoreo; 27 pruebas automatizadas aprobadas en "
                     f"local y en CI; carga local de {agg['Request Count'] if agg else '—'} solicitudes con 0 % de error y "
                     f"p95 de {agg['95%'] if agg else '—'} ms. Modelo: accuracy {M['accuracy']:.2f}, F1 macro "
                     f"{M['f1_macro']:.2f}. Despliegue en AWS (EC2 + SageMaker + CloudWatch): "
                     f"{aws('resumen', 'scripts implementados pero no ejecutados porque el equipo no tuvo acceso a una cuenta AWS (AWS Academy sin acceso y tarjeta rechazada en una cuenta personal); como alternativa, el sistema completo se despliega en un servidor Linux propio (notebook Ubuntu de 16 GB) usado en la demostración, y se verificó por HTTPS público con Cloudflare Tunnel')}.")]
    B["13.2"] = [c.p("Para el mandante: un indicador diario y comparable entre comunas, explicado en lenguaje "
                     "operativo, con alertas automáticas y trazabilidad de cada decisión (quién consultó, con qué datos y "
                     "qué versión del modelo). Reduce el tiempo de análisis de varias fuentes a segundos y apoya la "
                     "priorización de patrullajes y brigadas en temporada.")]
    B["13.3"] = [*c.viñetas([
        "1. Reentrenar con históricos reales de incendios (CONAF) y clima (DMC); validar con expertos.",
        "2. Integrar NDVI satelital (Sentinel-2) y ampliar a todas las comunas de la región.",
        "3. Notificaciones reales con SNS (correo/SMS) a brigadas y municipios.",
        "4. Migrar a EKS multi-AZ con RDS, ElastiCache y Amazon MQ (diseño EP2) y monitoreo de drift del modelo.",
    ])]
    # ---------------------------------------------------------------- 14
    B["14.1"] = [*[c.p(r) for r in [
        "Amazon Web Services. (2024). Amazon SageMaker Developer Guide: Deploy models for real-time inference. https://docs.aws.amazon.com/sagemaker/latest/dg/realtime-endpoints.html",
        "Amazon Web Services. (2024). AWS Well-Architected Framework: Reliability pillar. https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/welcome.html",
        "Breiman, L. (2001). Random forests. Machine Learning, 45(1), 5–32. https://doi.org/10.1023/A:1010933404324",
        "Brown, S. (2018). The C4 model for visualising software architecture. Leanpub. https://c4model.com",
        "Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., … Duchesnay, É. (2011). Scikit-learn: Machine learning in Python. Journal of Machine Learning Research, 12, 2825–2830.",
        "Richardson, C. (2018). Microservices patterns: With examples in Java. Manning.",
        "Starke, G., & Hruschka, P. (2023). arc42 template for architecture documentation. https://arc42.org",
        "VMware. (2024). RabbitMQ documentation: Reliability guide. https://www.rabbitmq.com/docs/reliability",
        "Zippenfenig, P. (2023). Open-Meteo.com Weather API [Software]. Zenodo. https://doi.org/10.5281/zenodo.7970649",
    ]]]
    B["14.2"] = [c.p("El equipo utilizó herramientas de inteligencia artificial generativa como apoyo para orientarse y "
                     "guiarse en el desarrollo de este trabajo, en el cual inicialmente fue difícil definir por dónde "
                     "comenzar. Además, se utilizaron únicamente para comprobar si lo que se estaba desarrollando era "
                     "correcto y para redactar de forma más ordenada y clara las instrucciones.")]
    return B


ANEXO = [
    ("Aplicación final", "Servidor Ubuntu propio (demo) · local http://localhost:8080 · HTTPS por Cloudflare Tunnel", "Implementado y probado"),
    ("GitHub", REPO, "Implementado"),
    ("API / Swagger", "/api/docs · /api/openapi.json (en el servidor de la demo)", "Implementado y probado"),
    ("Monitoreo", "Grafana (puerto 3000) · capturas en docs/evidencias · CloudWatch: script no ejecutado", "Implementado y probado"),
    ("Pruebas", "docs/evidencias/casos_de_prueba.md · tests/", "Probado (27/27)"),
    ("CI/CD", f"{REPO}/actions", "Probado (calidad y build-e2e)"),
    ("Cápsula técnica", "https://www.youtube.com/watch?v=5_DzMhrQa6g", "Publicado"),
    ("Manual de usuario", "https://www.youtube.com/watch?v=5-JAnow_xo0", "Publicado"),
    ("Pitch", "https://www.youtube.com/watch?v=vwoUBDYMvjI", "Publicado"),
]


def main():
    doc = Document(PLANTILLA)
    c = Constructor(doc)

    # Portada
    portada = doc.tables[1]
    datos = {
        "Nombre del proyecto": "Sistema de apoyo a la prevención y clasificación de riesgo de incendios forestales en la Región de Valparaíso",
        "Equipo": "Equipo 4",
        "Integrantes": "Simón Cáceres · Nicolás Morales · Nicolás Jerez",
        "Mandante": "Caso académico: unidad regional de prevención de incendios forestales (CONAF / SENAPRED)",
        "Docente": "Elizabeth Alina Chicata",
        "Sede / sección": "Valparaíso / 001D",
        "Fecha": "01 de diciembre de 2026",
    }
    for fila in portada.rows:
        k = fila.cells[0].text.strip()
        if k in datos:
            celda = fila.cells[1]
            celda.paragraphs[0].text = ""
            celda.paragraphs[0].add_run(datos[k])

    # Quitar guía de la plantilla ("Secciones principales" … nota de actualización)
    for el in list(doc.element.body.iterchildren(qn("w:p"))):
        t = "".join(el.itertext()).strip()
        if t.startswith("Secciones principales") or t.startswith("Importante: en Word"):
            doc.element.body.remove(el)  # cuadro de texto guía de la plantilla y nota de uso

    # Eliminar tablas "Figura / diagrama" de la plantilla
    for t in list(doc.tables):
        if t.rows and t.rows[0].cells[0].text.strip() == "Figura / diagrama":
            t._tbl.getparent().remove(t._tbl)

    # Reemplazar placeholders sección por sección
    B = bloques(c)
    seccion = None
    for par in list(doc.paragraphs):
        txt = par.text.strip()
        if par.style.name.startswith("Heading") and txt[:1].isdigit():
            seccion = txt.split(" ")[0]
        elif txt.startswith("[") and txt.endswith("]") and seccion in B:
            ancla = par._p
            for el in B.pop(seccion):
                ancla.addnext(el)
                ancla = el
            par._p.getparent().remove(par._p)

    # Anexo A
    tabla = doc.tables[-1]
    for fila, (ev, url, est) in zip(tabla.rows[1:], ANEXO):
        for celda, valor in zip(fila.cells, (ev, url, est, "")):
            celda.paragraphs[0].text = valor
            for r in celda.paragraphs[0].runs:
                r.font.size = Pt(8.5)

    faltan = [k for k in B]
    if faltan:
        print("Secciones sin placeholder:", faltan)
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    doc.save(SALIDA)
    print(f"Informe generado: {SALIDA}")


if __name__ == "__main__":
    main()
