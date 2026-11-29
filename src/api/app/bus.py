"""Publicador de eventos en RabbitMQ (middleware de mensajería, patrón Pub/Sub / Event-Driven).

Exchange `riesgo` de tipo topic; routing key `riesgo.calculado.<nivel>`. Mensajes
persistentes y confirmaciones del broker (publisher confirms): si el broker no confirma,
se reintenta una vez con una conexión nueva. La consulta del usuario nunca espera al worker.
"""
import json
import os
import threading

import pika

EXCHANGE = "riesgo"
_url = os.getenv("RABBITMQ_URL", "amqp://guest:guest@rabbitmq:5672/%2F")
_lock = threading.Lock()  # pika BlockingConnection no es thread-safe (FastAPI usa un pool de hilos)
_conn = None
_canal = None


def _canal_abierto():
    global _conn, _canal
    if _canal is None or _canal.is_closed or _conn is None or _conn.is_closed:
        params = pika.URLParameters(_url)
        params.socket_timeout = 2
        params.blocked_connection_timeout = 2
        params.heartbeat = 30
        _conn = pika.BlockingConnection(params)
        _canal = _conn.channel()
        _canal.exchange_declare(EXCHANGE, exchange_type="topic", durable=True)
        _canal.confirm_delivery()
    return _canal


def publicar(evento: dict, request_id: str = ""):
    clave = f"riesgo.calculado.{evento['nivel'].lower()}"
    cuerpo = json.dumps(evento, default=str).encode()
    props = pika.BasicProperties(content_type="application/json", delivery_mode=2,
                                 headers={"x-request-id": request_id})
    with _lock:
        for intento in (1, 2):
            try:
                _canal_abierto().basic_publish(EXCHANGE, clave, cuerpo, props, mandatory=False)
                return clave
            except (pika.exceptions.AMQPError, OSError):
                _cerrar()
                if intento == 2:
                    raise


def disponible() -> bool:
    with _lock:
        try:
            _canal_abierto()
            return True
        except (pika.exceptions.AMQPError, OSError):
            _cerrar()
            return False


def _cerrar():
    global _conn, _canal
    try:
        if _conn and _conn.is_open:
            _conn.close()
    except Exception:  # noqa: BLE001
        pass
    _conn = _canal = None
