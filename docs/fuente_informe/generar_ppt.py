"""Genera la PPT breve (6 láminas) que sirve de hilo conductor de la cápsula técnica."""
import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Cm, Pt

RAIZ = Path(__file__).resolve().parents[2]
M = json.loads((RAIZ / "model" / "metricas.json").read_text(encoding="utf-8"))
DIAG = RAIZ / "docs" / "diagramas"
CAFE, NARANJO, GRIS = RGBColor(0x3B, 0x1F, 0x0E), RGBColor(0xC2, 0x41, 0x0C), RGBColor(0x44, 0x44, 0x44)

prs = Presentation()
prs.slide_width, prs.slide_height = Cm(33.867), Cm(19.05)
VACIA = prs.slide_layouts[6]


def lamina(titulo, sub=None):
    s = prs.slides.add_slide(VACIA)
    banda = s.shapes.add_shape(1, 0, 0, prs.slide_width, Cm(2.6))
    banda.fill.solid()
    banda.fill.fore_color.rgb = CAFE
    banda.line.fill.background()
    tf = banda.text_frame
    tf.text = titulo
    p = tf.paragraphs[0]
    p.font.size, p.font.bold, p.font.color.rgb = Pt(28), True, RGBColor(0xFF, 0xFF, 0xFF)
    if sub:
        r = p.add_run()
        r.text = "   " + sub
        r.font.size, r.font.color.rgb = Pt(14), RGBColor(0xFE, 0xD7, 0xAA)
    pie = s.shapes.add_textbox(Cm(1), Cm(18.1), Cm(32), Cm(0.8)).text_frame
    pie.text = "ITY1102 · Equipo 4 · Riesgo de incendios forestales, Región de Valparaíso"
    pie.paragraphs[0].font.size, pie.paragraphs[0].font.color.rgb = Pt(10), GRIS
    return s


def texto(s, x, y, w, h, lineas, tam=16):
    tf = s.shapes.add_textbox(Cm(x), Cm(y), Cm(w), Cm(h)).text_frame
    tf.word_wrap = True
    for i, l in enumerate(lineas):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        negrita = l.startswith("**")
        p.text = l.strip("*")
        p.font.size, p.font.bold = Pt(tam), negrita
        p.font.color.rgb = NARANJO if negrita else GRIS
        p.space_after = Pt(6)


def tabla(s, x, y, w, filas, tam=13):
    t = s.shapes.add_table(len(filas), len(filas[0]), Cm(x), Cm(y), Cm(w), Cm(0.9 * len(filas))).table
    for i, f in enumerate(filas):
        for j, v in enumerate(f):
            c = t.cell(i, j)
            c.text = str(v)
            c.text_frame.paragraphs[0].font.size = Pt(tam)
            c.text_frame.paragraphs[0].font.bold = i == 0


s = lamina("Problema, solución y objetivos", "1/6")
texto(s, 1.2, 3.3, 15.5, 14, [
    "**Problema", "Incendios de interfaz urbano-forestal cada verano; el análisis de clima, vegetación y terreno está disperso.",
    "**Solución", "Indicador de riesgo por comuna (BAJO · MEDIO · ALTO · EXTREMO) con IA, clima real (Open-Meteo) y variables territoriales.",
    "Explica cada resultado y recomienda una acción; alerta automática ante ALTO/EXTREMO.",
    "**Usuarios", "Analistas de riesgo y jefes de brigada (CONAF, SENAPRED, municipios).",
])
texto(s, 17.5, 3.3, 15.5, 14, [
    "**Objetivos", "Modelo de ML en plataforma AIaaS (SageMaker).", "API REST documentada (OpenAPI) + dashboard con mapa.",
    "Interpretabilidad para la decisión.", "Alertas asíncronas con RabbitMQ.", "Seguridad, observabilidad, pruebas y CI/CD.",
    "**Nota de integridad", "Dataset de entrenamiento sintético (regla 30-30-30 de CONAF).",
])
s = lamina("Arquitectura final (C4 nivel 2)", "2/6")
s.shapes.add_picture(str(DIAG / "02-contenedores.png"), Cm(1), Cm(2.9), height=Cm(15))
texto(s, 25.2, 3.3, 8, 14, ["**11 contenedores", "Caddy/Nginx (2 réplicas API)", "Servicio IA → SageMaker (fallback local)",
                             "RabbitMQ: exchange topic, cola durable, DLQ", "PostgreSQL + PostGIS, Redis (caché)",
                             "Prometheus + Grafana", "**Cambio EP3", "Redis Streams → RabbitMQ"], 13)
s = lamina("Patrones y plataforma AIaaS", "3/6")
s.shapes.add_picture(str(DIAG / "04-patrones.png"), Cm(1), Cm(2.9), height=Cm(14.5))
texto(s, 26.2, 3.3, 7.2, 14, ["**SageMaker", "Rendimiento: endpoint + auto-scaling 1–2", "Costo: Training Job por segundos; endpoint apagable/serverless",
                             "Flexibilidad: contrato JSON igual al modelo local", "**Estado", "Scripts listos (EC2, SageMaker, CloudWatch); no ejecutados por falta de cuenta AWS"], 12)
s = lamina("Modelo de IA y métricas", "4/6")
pc = M["por_clase"]
tabla(s, 1.2, 3.4, 16, [["Clase", "Precision", "Recall", "F1", "Soporte"]] +
      [[k, f"{pc[k]['precision']:.2f}", f"{pc[k]['recall']:.2f}", f"{pc[k]['f1']:.2f}", pc[k]["soporte"]] for k in pc])
texto(s, 1.2, 9.2, 16, 8, [f"Accuracy {M['accuracy']:.2f} · F1 macro {M['f1_macro']:.2f} · CV F1 {M['validacion_cruzada_f1_macro']['media']:.2f} ± {M['validacion_cruzada_f1_macro']['desviacion']:.2f}",
                           "Random Forest: 150 árboles, profundidad 12, balanceado, semilla 42", "20 000 filas sintéticas, 6 variables, 80/20 + validación cruzada k=5",
                           "Limitación: recall de EXTREMO 0,65 (pocos casos)"], 14)
texto(s, 18, 3.4, 15, 14, ["**Interpretabilidad", "Cada variable se reemplaza por su valor de referencia y se mide el cambio de probabilidad.",
                          "Ej.: «Humedad 20 % aumenta la probabilidad de EXTREMO en 74 puntos».", "Recomendación operativa por nivel.",
                          "**Importancia", "Humedad 0,34 · Temperatura 0,34 · Viento 0,15 · Días sin lluvia 0,09"], 14)
s = lamina("Calidad: pruebas, rendimiento y seguridad", "5/6")
tabla(s, 1.2, 3.4, 15.5, [["Suite", "Resultado"], ["Unitarias (10)", "10/10"], ["Integración (5)", "5/5"],
                          ["Funcionales e interoperabilidad (12)", "12/12"], ["CI GitHub Actions", "Verde"]])
tabla(s, 1.2, 9.2, 15.5, [["Carga local (Locust, 40 usuarios)", "Valor"], ["p50 / p95 / p99", "56 / 73 / 100 ms"],
                          ["Throughput", "23 RPS"], ["Errores", "0 %"]])
texto(s, 18, 3.4, 15, 14, ["**Seguridad implementada", "JWT 30 min + RBAC (analista/admin)", "bcrypt, clave interna API→IA",
                          "Rate limiting (429), CSP, X-Frame-Options", "HTTPS con Caddy (configurado para AWS)",
                          "**Observabilidad", "Grafana 14 paneles · 7 reglas de alerta", "Logs JSON con X-Request-ID"], 14)
s = lamina("Estado real, costos y continuidad", "6/6")
tabla(s, 1.2, 3.4, 20, [["Componente", "Implementado", "Probado", "Pendiente"],
                        ["Flujo completo + explicación", "Sí", "Sí", ""], ["RabbitMQ + worker + DLQ", "Sí", "Sí", ""],
                        ["Seguridad y monitoreo", "Sí", "Sí", ""], ["CI/CD", "Sí", "Sí", "Deploy automático"],
                        ["AWS EC2 + SageMaker + CloudWatch", "Scripts", "No", "Ejecutar con cuenta AWS"],
                        ["EKS multi-AZ, datos reales CONAF", "Diseño", "No", "Sí"]], 12)
texto(s, 22, 3.4, 11.5, 14, ["**Costos (estimados)", "Prototipo AWS ≈ USD 78/mes (≈ 37 con serverless)", "Producción EP2: USD 945/mes → ≈ 780 optimizado",
                            "**Continuidad", "Reentrenar con CONAF/DMC", "NDVI satelital y más comunas", "SNS para notificaciones", "EKS multi-AZ"], 13)
salida = RAIZ / "presentacion_capsula" / "PPT_Capsula_Tecnica.pptx"
prs.save(salida)
print(salida)
