"""Infraestructura AWS del proyecto (región us-east-1; AWS Academy o cuenta propia).

Uso desde el PC (con las credenciales del Learner Lab en ~/.aws/credentials):
  python deployment/aws/infra.py crear        # key pair, security group, IP elástica, EC2
  python deployment/aws/infra.py estado       # muestra IP, dominio y estado
  python deployment/aws/infra.py desplegar    # copia .env y levanta el sistema por SSH
  python deployment/aws/infra.py eliminar     # libera EC2, IP elástica y security group

Decisiones (restricciones de AWS Academy):
  - Rol de la instancia: LabInstanceProfile en AWS Academy; en otra cuenta, incendios-ec2-role
    (roles.py, mínimo privilegio). Da acceso a CloudWatch Logs y al endpoint sin claves en el servidor.
  - IMDSv2 con hop limit 2: los contenedores (servicio IA) obtienen credenciales del rol.
  - IP elástica: la IP no cambia cuando el laboratorio se detiene y se reanuda; el dominio
    <ip>.sslip.io resuelve a esa IP y permite un certificado TLS real.
"""
from __future__ import annotations

import getpass
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import boto3
import roles

REGION = "us-east-1"
NOMBRE = "incendios-valparaiso"
TIPO = "t3.medium"          # 2 vCPU / 4 GiB: 11 contenedores ≈ 2,3 GiB en uso
DISCO_GB = 30
REPO = "https://github.com/nicolmoraless-ops/incendios-valparaiso.git"
AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
ESTADO = AQUI / "estado.json"
LLAVE = AQUI / f"{NOMBRE}.pem"

ec2 = boto3.client("ec2", region_name=REGION)

USER_DATA = f"""#!/bin/bash
set -eux
curl -fsSL https://get.docker.com | sh
usermod -aG docker ubuntu
apt-get install -y git
sudo -u ubuntu git clone {REPO} /home/ubuntu/incendios-valparaiso
"""


def guardar(estado):
    ESTADO.write_text(json.dumps(estado, indent=2), encoding="utf-8")


def cargar():
    if not ESTADO.exists():
        sys.exit("No hay estado.json: ejecute primero 'crear'")
    return json.loads(ESTADO.read_text(encoding="utf-8"))


def proteger_llave():
    """OpenSSH rechaza llaves legibles por otros usuarios: se dejan solo para el usuario actual."""
    if os.name == "nt":
        subprocess.run(["icacls", str(LLAVE), "/inheritance:r", "/grant:r", f"{getpass.getuser()}:R"],
                       check=True, capture_output=True)
    else:
        LLAVE.chmod(0o600)


def mi_ip():
    return urllib.request.urlopen("https://checkip.amazonaws.com", timeout=10).read().decode().strip()


def crear():
    estado = json.loads(ESTADO.read_text()) if ESTADO.exists() else {}
    if not LLAVE.exists():
        k = ec2.create_key_pair(KeyName=NOMBRE, KeyType="ed25519")
        LLAVE.write_text(k["KeyMaterial"], encoding="utf-8")
        proteger_llave()
        print(f"Llave SSH guardada en {LLAVE} (no se sube al repositorio)")

    vpc = ec2.describe_vpcs(Filters=[{"Name": "isDefault", "Values": ["true"]}])["Vpcs"][0]["VpcId"]
    if "sg" not in estado:
        sg = ec2.create_security_group(
            GroupName=f"{NOMBRE}-sg", VpcId=vpc,
            Description="Incendios Valparaiso: HTTPS publico, SSH solo desde el equipo")["GroupId"]
        ec2.authorize_security_group_ingress(GroupId=sg, IpPermissions=[
            {"IpProtocol": "tcp", "FromPort": 443, "ToPort": 443, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]},
            {"IpProtocol": "tcp", "FromPort": 80, "ToPort": 80, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]},
            {"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22, "IpRanges": [{"CidrIp": f"{mi_ip()}/32"}]},
        ])
        estado["sg"] = sg

    if "instancia" not in estado:
        ami = boto3.client("ssm", region_name=REGION).get_parameter(
            Name="/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id"
        )["Parameter"]["Value"]
        inst = ec2.run_instances(
            ImageId=ami, InstanceType=TIPO, KeyName=NOMBRE, MinCount=1, MaxCount=1,
            SecurityGroupIds=[estado["sg"]], UserData=USER_DATA,
            IamInstanceProfile={"Name": roles.perfil_ec2()},
            MetadataOptions={"HttpTokens": "required", "HttpPutResponseHopLimit": 2},
            BlockDeviceMappings=[{"DeviceName": "/dev/sda1",
                                  "Ebs": {"VolumeSize": DISCO_GB, "VolumeType": "gp3", "Encrypted": True}}],
            TagSpecifications=[{"ResourceType": "instance", "Tags": [{"Key": "Name", "Value": NOMBRE}]}],
        )["Instances"][0]["InstanceId"]
        estado["instancia"] = inst
        guardar(estado)
        print(f"EC2 {inst} creada; esperando que inicie…")
        ec2.get_waiter("instance_running").wait(InstanceIds=[inst])

    if "eip" not in estado:
        eip = ec2.allocate_address(Domain="vpc")
        ec2.associate_address(AllocationId=eip["AllocationId"], InstanceId=estado["instancia"])
        estado |= {"eip": eip["PublicIp"], "eip_id": eip["AllocationId"]}

    estado["dominio"] = estado["eip"].replace(".", "-") + ".sslip.io"
    guardar(estado)
    print(json.dumps(estado, indent=2))
    print("Espere ~3 min a que el user-data instale Docker y clone el repositorio; luego: desplegar")


def ssh(estado, comando: str, entrada: str | None = None):
    base = ["ssh", "-i", str(LLAVE), "-o", "StrictHostKeyChecking=accept-new", f"ubuntu@{estado['eip']}"]
    return subprocess.run(base + [comando], input=entrada, text=True, check=True)


def desplegar():
    estado = cargar()
    env_local = RAIZ / ".env"
    if not env_local.exists():
        sys.exit("Cree primero el archivo .env (copie .env.example)")
    env = env_local.read_text(encoding="utf-8")
    lineas = [x for x in env.splitlines() if not x.startswith("DOMINIO=")]
    env = "\n".join(lineas) + f"\nDOMINIO={estado['dominio']}\n"
    if estado.get("endpoint"):
        env = "\n".join(x for x in env.splitlines()
                        if not x.startswith(("MODELO_BACKEND=", "SAGEMAKER_ENDPOINT=")))
        env += f"\nMODELO_BACKEND=sagemaker\nSAGEMAKER_ENDPOINT={estado['endpoint']}\n"
    ssh(estado, "cloud-init status --wait >/dev/null; cd ~/incendios-valparaiso && git pull --quiet "
                "&& umask 077 && cat > .env", entrada=env)
    ssh(estado, "cd ~/incendios-valparaiso && docker compose -f docker-compose.yml "
                "-f deployment/aws/docker-compose.aws.yml up -d --build --wait --wait-timeout 600")
    print(f"Listo: https://{estado['dominio']}  ·  Swagger: https://{estado['dominio']}/api/docs  ·  "
          f"Grafana: https://grafana.{estado['dominio']}")


def estado_cmd():
    estado = cargar()
    r = ec2.describe_instances(InstanceIds=[estado["instancia"]])["Reservations"][0]["Instances"][0]
    print(json.dumps(estado | {"estado_ec2": r["State"]["Name"], "tipo": r["InstanceType"]}, indent=2))


def eliminar():
    estado = cargar()
    ec2.terminate_instances(InstanceIds=[estado["instancia"]])
    ec2.get_waiter("instance_terminated").wait(InstanceIds=[estado["instancia"]])
    if estado.get("eip_id"):
        ec2.release_address(AllocationId=estado["eip_id"])
    time.sleep(5)
    ec2.delete_security_group(GroupId=estado["sg"])
    ec2.delete_key_pair(KeyName=NOMBRE)
    ESTADO.unlink()
    print("Recursos EC2 eliminados")


if __name__ == "__main__":
    acciones = {"crear": crear, "desplegar": desplegar, "estado": estado_cmd, "eliminar": eliminar}
    if len(sys.argv) < 2 or sys.argv[1] not in acciones:
        sys.exit(f"Uso: python {Path(__file__).name} {{{'|'.join(acciones)}}}")
    acciones[sys.argv[1]]()
