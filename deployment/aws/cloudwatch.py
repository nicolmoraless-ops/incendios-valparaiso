"""Dashboard y alarmas de Amazon CloudWatch para la infraestructura AWS del proyecto.

Uso: python deployment/aws/cloudwatch.py
Complementa a Prometheus/Grafana (métricas de aplicación) con métricas de infraestructura
(EC2), del endpoint SageMaker (invocaciones, latencia del modelo, errores) y logs centralizados.
"""
from __future__ import annotations

import json
from pathlib import Path

import boto3

REGION = "us-east-1"
ESTADO = json.loads((Path(__file__).resolve().parent / "estado.json").read_text(encoding="utf-8"))
INST, ENDPOINT = ESTADO["instancia"], ESTADO.get("endpoint", "incendios-riesgo-rf")
GRUPO_LOGS = "/incendios-valparaiso/app"
cw = boto3.client("cloudwatch", region_name=REGION)


def metrica(ns, nombre, dim, valor, stat="Average", etiqueta=None):
    return [ns, nombre, dim, valor, {"stat": stat, "label": etiqueta or nombre}]


def widget(titulo, metricas, x, y, w=8, h=6, **extra):
    return {"type": "metric", "x": x, "y": y, "width": w, "height": h,
            "properties": {"title": titulo, "region": REGION, "metrics": metricas, "period": 60, **extra}}


def sm(nombre, stat="Average", etiqueta=None):
    return ["AWS/SageMaker", nombre, "EndpointName", ENDPOINT, "VariantName", "AllTraffic",
            {"stat": stat, "label": etiqueta or nombre}]


cuerpo = {"widgets": [
    widget("EC2 · CPU (%)", [metrica("AWS/EC2", "CPUUtilization", "InstanceId", INST)], 0, 0),
    widget("EC2 · Red (bytes)", [metrica("AWS/EC2", "NetworkIn", "InstanceId", INST, "Sum"),
                                 metrica("AWS/EC2", "NetworkOut", "InstanceId", INST, "Sum")], 8, 0),
    widget("EC2 · Status checks", [metrica("AWS/EC2", "StatusCheckFailed", "InstanceId", INST, "Maximum")], 16, 0),
    widget("SageMaker · Invocaciones / min", [sm("Invocations", "Sum")], 0, 6),
    widget("SageMaker · Latencia del modelo (µs)", [sm("ModelLatency", "p50", "p50"), sm("ModelLatency", "p95", "p95"),
                                                    sm("ModelLatency", "p99", "p99")], 8, 6),
    widget("SageMaker · Errores 4xx/5xx", [sm("Invocation4XXErrors", "Sum"), sm("Invocation5XXErrors", "Sum")], 16, 6),
    {"type": "log", "x": 0, "y": 12, "width": 24, "height": 6, "properties": {
        "title": "Logs de la aplicación: errores y advertencias (CloudWatch Logs Insights)", "region": REGION,
        "query": f"SOURCE '{GRUPO_LOGS}' | fields @timestamp, @logStream, @message "
                 "| filter @message like /ERROR|WARN|\"codigo\": 5/ | sort @timestamp desc | limit 50",
        "view": "table"}},
]}
cw.put_dashboard(DashboardName="incendios-valparaiso", DashboardBody=json.dumps(cuerpo))

alarmas = [
    dict(AlarmName="incendios-ec2-cpu-alta", Namespace="AWS/EC2", MetricName="CPUUtilization",
         Dimensions=[{"Name": "InstanceId", "Value": INST}], Statistic="Average", Threshold=80,
         ComparisonOperator="GreaterThanThreshold", EvaluationPeriods=10, Period=60,
         AlarmDescription="CPU de EC2 > 80 % por 10 min: evaluar escalar a t3.large o separar servicios"),
    dict(AlarmName="incendios-ec2-status-check", Namespace="AWS/EC2", MetricName="StatusCheckFailed",
         Dimensions=[{"Name": "InstanceId", "Value": INST}], Statistic="Maximum", Threshold=0,
         ComparisonOperator="GreaterThanThreshold", EvaluationPeriods=2, Period=60,
         AlarmDescription="La instancia falla los status checks de AWS"),
    dict(AlarmName="incendios-sagemaker-latencia", Namespace="AWS/SageMaker", MetricName="ModelLatency",
         Dimensions=[{"Name": "EndpointName", "Value": ENDPOINT}, {"Name": "VariantName", "Value": "AllTraffic"}],
         ExtendedStatistic="p95", Threshold=500_000, ComparisonOperator="GreaterThanThreshold",
         EvaluationPeriods=5, Period=60, TreatMissingData="notBreaching",
         AlarmDescription="Latencia p95 del modelo en SageMaker > 500 ms"),
]
for a in alarmas:
    cw.put_metric_alarm(**a)
print(f"Dashboard 'incendios-valparaiso' y {len(alarmas)} alarmas creadas en CloudWatch ({REGION})")
print(f"https://{REGION}.console.aws.amazon.com/cloudwatch/home?region={REGION}#dashboards:name=incendios-valparaiso")
