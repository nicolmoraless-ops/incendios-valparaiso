"""Worker de alertas (patrón Event-Driven sobre RabbitMQ).

Consume la cola durable `alertas` (enlazada al exchange topic `riesgo` con la clave
`riesgo.calculado.*`). Cuando el nivel es ALTO o EXTREMO registra una alerta y emite la
notificación (simulada por log; en producción: SNS/correo a brigadas y municipios).

Garantías: ack manual (at-least-once), prefetch acotado, mensajes inválidos a la cola de
mensajes muertos `alertas.dlq`, y reencolado si falla la base de datos.
"""
import json
import logging
import os
import time

import pika
import psycopg
from prometheus_client import Counter, start_http_server

EXCHANGE, COLA, DLX, DLQ = "riesgo", "alertas", "riesgo.dlx", "alertas.dlq"
NIVELES_ALERTA = {"ALTO", "EXTREMO"}

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("worker")

EVENTOS = Counter("eventos_procesados_total", "Eventos consumidos", ["nivel"])
ALERTAS = Counter("alertas_generadas_total", "Alertas generadas", ["nivel", "comuna"])
ERRORES = Counter("eventos_con_error_total", "Eventos enviados a la cola de mensajes muertos")


def declarar_topologia(canal):
    canal.exchange_declare(EXCHANGE, exchange_type="topic", durable=True)
    canal.exchange_declare(DLX, exchange_type="fanout", durable=True)
    canal.queue_declare(DLQ, durable=True)
    canal.queue_bind(DLQ, DLX)
    canal.queue_declare(COLA, durable=True, arguments={"x-dead-letter-exchange": DLX})
    canal.queue_bind(COLA, EXCHANGE, routing_key="riesgo.calculado.*")


def procesar(conn, ev: dict):
    EVENTOS.labels(ev["nivel"]).inc()
    if ev["nivel"] not in NIVELES_ALERTA:
        return
    mensaje = (f"Riesgo {ev['nivel']} de incendio forestal en {ev['comuna']} "
               f"(p={max(ev['probabilidades'].values()):.2f}). Activar protocolo preventivo.")
    conn.execute(
        "INSERT INTO alertas (consulta_id, comuna, nivel, mensaje) VALUES (%s, %s, %s, %s)",
        (ev["consulta_id"], ev["comuna"], ev["nivel"], mensaje),
    )
    ALERTAS.labels(ev["nivel"], ev["comuna"]).inc()
    log.info(json.dumps({"servicio": "worker", "evento": "alerta.emitida", "comuna": ev["comuna"],
                         "nivel": ev["nivel"], "consulta_id": ev["consulta_id"]}))


def main():
    start_http_server(int(os.getenv("METRICS_PORT", "9101")))
    url = os.getenv("RABBITMQ_URL", "amqp://guest:guest@rabbitmq:5672/%2F")
    while True:
        try:
            conn_db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
            params = pika.URLParameters(url)
            params.heartbeat = 30
            conexion = pika.BlockingConnection(params)
            canal = conexion.channel()
            declarar_topologia(canal)
            canal.basic_qos(prefetch_count=10)

            def al_recibir(ch, metodo, props, cuerpo, conn_db=conn_db):
                try:
                    procesar(conn_db, json.loads(cuerpo))
                    ch.basic_ack(metodo.delivery_tag)
                except psycopg.OperationalError:
                    ch.basic_nack(metodo.delivery_tag, requeue=True)  # se reintenta al reconectar
                    raise
                except Exception as e:  # noqa: BLE001 - mensaje inválido: a la DLQ
                    ERRORES.inc()
                    log.error(json.dumps({"servicio": "worker", "error": str(e)}))
                    ch.basic_nack(metodo.delivery_tag, requeue=False)

            canal.basic_consume(COLA, al_recibir)
            log.info(json.dumps({"servicio": "worker", "msg": f"escuchando cola {COLA} en RabbitMQ"}))
            canal.start_consuming()
        except (pika.exceptions.AMQPError, psycopg.OperationalError, OSError) as e:
            log.error(json.dumps({"servicio": "worker", "error": f"reconectando: {e}"}))
            time.sleep(3)


if __name__ == "__main__":
    main()
