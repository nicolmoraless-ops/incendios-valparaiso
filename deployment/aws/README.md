# Despliegue en AWS (AWS Academy Learner Lab)

Arquitectura desplegada: **EC2 t3.medium** (Ubuntu 24.04, Docker Compose, 12 contenedores) detrás de
una **IP elástica** + **Caddy** (HTTPS con Let's Encrypt sobre `<ip>.sslip.io`) · modelo entrenado
con un **SageMaker Training Job** y servido por un **endpoint SageMaker** · datos y artefactos en
**S3** · logs, métricas y alarmas en **CloudWatch**. Región **us-east-1**, porque el Learner Lab no
permite otras regiones.

## 0. Requisitos (una vez)
- Python 3.12 y Git en el PC. Desde la raíz del repositorio: `pip install -r deployment/aws/requirements.txt`.
- Archivo `.env` en la raíz con contraseñas reales (copia de `.env.example`).

## 1-b. Alternativa: cuenta AWS propia
Los scripts detectan si existen `LabRole`/`LabInstanceProfile`. Si no existen, crean roles de mínimo
privilegio (`roles.py`): `incendios-sagemaker-role` y `incendios-ec2-role`. Credenciales: usuario IAM
`incendios-deploy` con access key en `~/.aws/credentials` (`[default]` con `aws_access_key_id` y
`aws_secret_access_key`). Después de la evaluación, borrar la access key y el usuario en IAM.

## 1. Iniciar el laboratorio y cargar credenciales (en cada sesión)
1. AWS Academy → curso → **Modules → Launch AWS Academy Learner Lab → Start Lab**. Esperar el círculo verde.
2. Botón **AWS Details → AWS CLI: Show**. Copiar el bloque completo `[default] …`.
3. Pegarlo en `C:\Users\<usuario>\.aws\credentials`; si la carpeta no existe, crearla. Guardar.
   Las credenciales **vencen al terminar la sesión** (unas 4 h): repetir este paso en cada sesión.
4. Verificar: `python -c "import boto3;print(boto3.client('sts').get_caller_identity()['Account'])"`.

## 2. Modelo en SageMaker (~10 min)
```bash
python deployment/aws/sagemaker_modelo.py desplegar            # Training Job (ml.m5.large) + endpoint ml.t2.medium
# alternativa más barata (escala a cero, primer llamado más lento):
python deployment/aws/sagemaker_modelo.py desplegar --serverless
```
El script sube el dataset a S3, entrena con el mismo `src/ia/train.py`, despliega `inference.py`,
intenta configurar auto-scaling (1–2 instancias), invoca el endpoint 20 veces y guarda la evidencia
en `docs/evidencias/sagemaker.json`.

## 3. Servidor EC2 y despliegue del sistema (~10 min)
```bash
python deployment/aws/infra.py crear       # key pair, security group (443/80 públicos, 22 solo tu IP), EIP, EC2
# esperar ~3 min (instala Docker y clona el repo)
python deployment/aws/infra.py desplegar   # copia .env por SSH, activa SageMaker y levanta todo con HTTPS
python deployment/aws/cloudwatch.py        # dashboard + 3 alarmas en CloudWatch
```
Al final se muestran las URLs: `https://<dominio>` (aplicación), `/api/docs` (Swagger) y
`https://grafana.<dominio>` (Grafana).

## 4. Evidencias en AWS
```bash
BASE_URL=https://<dominio> pytest tests/funcionales -v --junitxml=docs/evidencias/pruebas/junit-funcionales-aws.xml
locust -f tests/carga/locustfile.py --headless -u 40 -r 5 -t 3m --host https://<dominio> --csv docs/evidencias/locust/aws
python tests/carga/resumen.py docs/evidencias/locust/aws
```
Capturas sugeridas para `docs/evidencias/`: aplicación con una consulta, Swagger, Grafana con carga,
CloudWatch (dashboard y log group `/incendios-valparaiso/app`), SageMaker (Training Job y endpoint
*InService*), consola RabbitMQ y la pestaña Actions de GitHub.

## 5. CI/CD con despliegue automático (opcional)
En GitHub → *Settings → Secrets and variables → Actions*:
- Secret `EC2_HOST`: la IP elástica (`infra.py estado`).
- Secret `EC2_SSH_KEY`: contenido de `deployment/aws/incendios-valparaiso.pem`.
- Variable `DEPLOY_ENABLED` = `true`.
El job `deploy` solo puede conectarse si el puerto 22 admite la IP del runner. Para la demostración
basta mostrar los jobs de calidad y build-e2e en verde, y el deploy manual con `infra.py desplegar`.

## 6. Costos y apagado

| Recurso | Precio de referencia (us-east-1, on-demand) | 24/7 al mes |
|---|---|---|
| EC2 t3.medium | USD 0,0416/h | ≈ USD 30,4 |
| EBS gp3 30 GB (cifrado) | USD 0,08/GB-mes | ≈ USD 2,4 |
| IP elástica (IPv4 pública) | USD 0,005/h | ≈ USD 3,7 |
| SageMaker endpoint ml.t2.medium | USD 0,056/h | ≈ USD 40,9 |
| SageMaker Training ml.m5.large (~5 min/entrenamiento) | USD 0,115/h | < USD 0,1 |
| S3 (dataset y artefactos < 50 MB), CloudWatch Logs (~1 GB) | | ≈ USD 0,6 |
| **Total estimado** | | **≈ USD 78/mes** (≈ USD 37 con endpoint serverless) |

Son **estimaciones** con precios de lista. El gasto **real** de la sesión se ve en el panel del
Learner Lab ("Used $X of $Y"). El endpoint de SageMaker **sigue cobrando aunque se detenga el
laboratorio**: eliminarlo después de la demostración.
```bash
python deployment/aws/sagemaker_modelo.py eliminar
python deployment/aws/infra.py eliminar     # al terminar el semestre
```
