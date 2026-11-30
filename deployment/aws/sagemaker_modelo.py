"""Entrena y despliega el modelo en AWS SageMaker (plataforma AIaaS).

Uso desde el PC (credenciales del Learner Lab en ~/.aws/credentials):
  python deployment/aws/sagemaker_modelo.py desplegar             # Training Job + endpoint en tiempo real
  python deployment/aws/sagemaker_modelo.py desplegar --serverless # endpoint serverless (escala a cero)
  python deployment/aws/sagemaker_modelo.py probar                # invoca el endpoint con un caso de prueba
  python deployment/aws/sagemaker_modelo.py eliminar              # borra el endpoint (detiene el costo)

Flujo: dataset CSV → S3 → SageMaker Training Job (contenedor SKLearn administrado, ml.m5.large,
mismo train.py que el build local) → model.tar.gz en S3 → endpoint HTTPS (inference.py).
El rol de ejecución es LabRole en AWS Academy o incendios-sagemaker-role en una cuenta propia.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import boto3
import roles
import sagemaker
from sagemaker.serverless import ServerlessInferenceConfig
from sagemaker.sklearn.estimator import SKLearn

REGION = "us-east-1"
ENDPOINT = "incendios-riesgo-rf"
AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
ESTADO = AQUI / "estado.json"
EVIDENCIA = RAIZ / "docs" / "evidencias" / "sagemaker.json"
CASO = {"temperatura": 33, "humedad": 20, "viento": 38, "dias_sin_lluvia": 45, "ndvi": 0.5, "pendiente": 15}

sesion_boto = boto3.Session(region_name=REGION)
sesion = sagemaker.Session(boto_session=sesion_boto)
ROL = roles.rol_sagemaker()  # LabRole en AWS Academy; incendios-sagemaker-role en cuenta propia


def registrar(datos: dict):
    estado = json.loads(ESTADO.read_text()) if ESTADO.exists() else {}
    ESTADO.write_text(json.dumps(estado | datos, indent=2), encoding="utf-8")
    EVIDENCIA.parent.mkdir(parents=True, exist_ok=True)
    previo = json.loads(EVIDENCIA.read_text(encoding="utf-8")) if EVIDENCIA.exists() else {}
    EVIDENCIA.write_text(json.dumps(previo | datos, indent=2, ensure_ascii=False), encoding="utf-8")


def desplegar(serverless: bool, tipo_endpoint: str):
    bucket = sesion.default_bucket()
    datos = sesion.upload_data(str(RAIZ / "data" / "dataset_incendios_sintetico.csv"),
                               bucket=bucket, key_prefix="incendios/datos")
    print(f"Dataset en {datos}")

    estimador = SKLearn(
        entry_point="train.py", source_dir=str(RAIZ / "src" / "ia"),
        framework_version="1.2-1", py_version="py3",
        instance_type="ml.m5.large", instance_count=1, role=ROL, sagemaker_session=sesion,
        base_job_name="incendios-entrenamiento", max_run=1800,
        output_path=f"s3://{bucket}/incendios/modelos",
        metric_definitions=[{"Name": "accuracy", "Regex": r"accuracy=([0-9.]+)"},
                            {"Name": "f1_macro", "Regex": r"f1_macro=([0-9.]+)"}],
    )
    inicio = time.time()
    estimador.fit({"train": datos}, wait=True, logs="All")
    trabajo = estimador.latest_training_job.describe()
    print(f"Training Job {trabajo['TrainingJobName']} en {time.time() - inicio:.0f} s")

    modelo = estimador.create_model(entry_point="inference.py", source_dir=str(RAIZ / "src" / "ia"),
                                    name=f"incendios-rf-{int(time.time())}")
    if serverless:
        modelo.deploy(endpoint_name=ENDPOINT, serverless_inference_config=ServerlessInferenceConfig(
            memory_size_in_mb=2048, max_concurrency=5))
    else:
        try:
            modelo.deploy(endpoint_name=ENDPOINT, initial_instance_count=1, instance_type=tipo_endpoint)
        except Exception as e:  # noqa: BLE001 - tipo no disponible/cuota en la cuenta
            print(f"{tipo_endpoint} no disponible ({e}); se usa ml.m5.large")
            tipo_endpoint = "ml.m5.large"
            modelo.deploy(endpoint_name=ENDPOINT, initial_instance_count=1, instance_type=tipo_endpoint)
        autoescalado()

    registrar({
        "endpoint": ENDPOINT, "region": REGION,
        "modo_endpoint": "serverless (2048 MB, concurrencia 5)" if serverless else tipo_endpoint,
        "training_job": trabajo["TrainingJobName"], "instancia_entrenamiento": "ml.m5.large",
        "segundos_facturables_entrenamiento": trabajo.get("BillableTimeInSeconds"),
        "metricas_entrenamiento": {m["MetricName"]: m["Value"] for m in trabajo.get("FinalMetricDataList", [])},
        "artefacto_modelo": trabajo["ModelArtifacts"]["S3ModelArtifacts"],
        "contenedor": "sagemaker-scikit-learn:1.2-1-cpu-py3",
    })
    probar()


def autoescalado():
    """Escalado automático del endpoint (1 a 2 instancias según invocaciones por instancia)."""
    aas = sesion_boto.client("application-autoscaling")
    recurso = f"endpoint/{ENDPOINT}/variant/AllTraffic"
    try:
        aas.register_scalable_target(ServiceNamespace="sagemaker", ResourceId=recurso,
                                     ScalableDimension="sagemaker:variant:DesiredInstanceCount",
                                     MinCapacity=1, MaxCapacity=2)
        aas.put_scaling_policy(
            PolicyName="incendios-invocaciones", ServiceNamespace="sagemaker", ResourceId=recurso,
            ScalableDimension="sagemaker:variant:DesiredInstanceCount", PolicyType="TargetTrackingScaling",
            TargetTrackingScalingPolicyConfiguration={
                "TargetValue": 300.0, "ScaleInCooldown": 300, "ScaleOutCooldown": 60,
                "PredefinedMetricSpecification": {"PredefinedMetricType": "SageMakerVariantInvocationsPerInstance"}})
        registrar({"autoescalado": "1-2 instancias, objetivo 300 invocaciones/instancia/min"})
        print("Auto-scaling configurado (1-2 instancias)")
    except Exception as e:  # noqa: BLE001 - el Learner Lab puede restringir Application Auto Scaling
        registrar({"autoescalado": f"no disponible en la cuenta: {type(e).__name__}"})
        print(f"Auto-scaling no disponible en esta cuenta: {e}")


def probar():
    rt = sesion_boto.client("sagemaker-runtime")
    tiempos = []
    for _ in range(20):
        t = time.perf_counter()
        r = rt.invoke_endpoint(EndpointName=ENDPOINT, ContentType="application/json", Body=json.dumps(CASO))
        res = json.loads(r["Body"].read())
        tiempos.append((time.perf_counter() - t) * 1000)
    tiempos.sort()
    prueba = {"caso": CASO, "respuesta": {k: res[k] for k in ("nivel", "confianza", "probabilidades",
                                                              "modelo_version", "backend")},
              "latencia_cliente_ms": {"p50": round(tiempos[9], 1), "p95": round(tiempos[18], 1),
                                      "max": round(tiempos[-1], 1), "n": 20}}
    registrar({"prueba_endpoint": prueba})
    print(json.dumps(prueba, indent=2, ensure_ascii=False))


def eliminar():
    sm = sesion_boto.client("sagemaker")
    cfg = sm.describe_endpoint(EndpointName=ENDPOINT)["EndpointConfigName"]
    modelos = [v["ModelName"] for v in sm.describe_endpoint_config(EndpointConfigName=cfg)["ProductionVariants"]]
    sm.delete_endpoint(EndpointName=ENDPOINT)
    sm.delete_endpoint_config(EndpointConfigName=cfg)
    for m in modelos:
        sm.delete_model(ModelName=m)
    estado = json.loads(ESTADO.read_text()) if ESTADO.exists() else {}
    estado.pop("endpoint", None)
    ESTADO.write_text(json.dumps(estado, indent=2), encoding="utf-8")
    print("Endpoint eliminado (el sistema vuelve a usar el modelo local tras 'infra.py desplegar')")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("accion", choices=["desplegar", "probar", "eliminar"])
    p.add_argument("--serverless", action="store_true")
    p.add_argument("--tipo", default="ml.t2.medium", help="Instancia del endpoint en tiempo real")
    a = p.parse_args()
    {"desplegar": lambda: desplegar(a.serverless, a.tipo), "probar": probar, "eliminar": eliminar}[a.accion]()
