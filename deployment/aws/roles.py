"""Roles IAM del proyecto con mínimo privilegio, para cuentas AWS personales u organizacionales.

En AWS Academy se reutilizan LabRole / LabInstanceProfile (allí no se pueden crear roles).
En otra cuenta se crean, una sola vez:
  - incendios-sagemaker-role: rol de ejecución de SageMaker (Training Job y endpoint).
  - incendios-ec2-role + instance profile: el servidor puede escribir logs en CloudWatch e
    invocar solo el endpoint del proyecto (sin claves dentro del servidor).
"""
from __future__ import annotations

import json
import time

import boto3

REGION = "us-east-1"
ENDPOINT = "incendios-riesgo-rf"
iam = boto3.client("iam")


def _existe_rol(nombre: str) -> str | None:
    try:
        return iam.get_role(RoleName=nombre)["Role"]["Arn"]
    except iam.exceptions.NoSuchEntityException:
        return None


def _confianza(servicio: str) -> str:
    return json.dumps({"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Principal": {"Service": servicio}, "Action": "sts:AssumeRole"}]})


def rol_sagemaker() -> str:
    arn = _existe_rol("LabRole")
    if arn:
        return arn
    arn = _existe_rol("incendios-sagemaker-role")
    if arn:
        return arn
    arn = iam.create_role(RoleName="incendios-sagemaker-role",
                          AssumeRolePolicyDocument=_confianza("sagemaker.amazonaws.com"),
                          Description="Ejecucion de SageMaker - proyecto incendios Valparaiso")["Role"]["Arn"]
    iam.attach_role_policy(RoleName="incendios-sagemaker-role",
                           PolicyArn="arn:aws:iam::aws:policy/AmazonSageMakerFullAccess")
    time.sleep(10)  # propagación de IAM
    return arn


def perfil_ec2() -> str:
    try:
        iam.get_instance_profile(InstanceProfileName="LabInstanceProfile")
        return "LabInstanceProfile"
    except iam.exceptions.NoSuchEntityException:
        pass
    nombre = "incendios-ec2-role"
    if not _existe_rol(nombre):
        iam.create_role(RoleName=nombre, AssumeRolePolicyDocument=_confianza("ec2.amazonaws.com"),
                        Description="Servidor EC2 - logs CloudWatch e invocacion del endpoint SageMaker")
        cuenta = boto3.client("sts").get_caller_identity()["Account"]
        iam.put_role_policy(RoleName=nombre, PolicyName="minimo-privilegio", PolicyDocument=json.dumps({
            "Version": "2012-10-17", "Statement": [
                {"Effect": "Allow", "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents",
                                               "logs:DescribeLogStreams"],
                 "Resource": f"arn:aws:logs:{REGION}:{cuenta}:log-group:/incendios-valparaiso/*"},
                {"Effect": "Allow", "Action": "sagemaker:InvokeEndpoint",
                 "Resource": f"arn:aws:sagemaker:{REGION}:{cuenta}:endpoint/{ENDPOINT}"},
            ]}))
    try:
        iam.create_instance_profile(InstanceProfileName=nombre)
        iam.add_role_to_instance_profile(InstanceProfileName=nombre, RoleName=nombre)
        time.sleep(15)  # propagación del instance profile antes de lanzar la instancia
    except iam.exceptions.EntityAlreadyExistsException:
        pass
    return nombre
