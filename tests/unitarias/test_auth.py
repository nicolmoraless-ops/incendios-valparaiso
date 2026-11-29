"""Pruebas unitarias de autenticación (JWT) y autorización por roles (RBAC)."""
import datetime as dt

import bcrypt
import jwt
import pytest
from fastapi import HTTPException

from app import auth


def test_token_jwt_contiene_usuario_rol_y_expiracion():  # CP-07
    token = auth.crear_token("analista", "analista")
    datos = auth.usuario_actual(token)
    assert datos["sub"] == "analista" and datos["rol"] == "analista"
    assert datos["exp"] - datos["iat"] == auth.EXP_MIN * 60


def test_token_expirado_o_alterado_es_rechazado():  # CP-08
    vencido = jwt.encode({"sub": "x", "rol": "admin",
                          "exp": dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)},
                         auth.SECRET, algorithm="HS256")
    for t in (vencido, auth.crear_token("x", "admin") + "x"):
        with pytest.raises(HTTPException) as e:
            auth.usuario_actual(t)
        assert e.value.status_code == 401


def test_rbac_rechaza_rol_sin_permiso():  # CP-09
    solo_admin = auth.requiere_rol("admin")
    with pytest.raises(HTTPException) as e:
        solo_admin({"sub": "analista", "rol": "analista"})
    assert e.value.status_code == 403
    assert solo_admin({"sub": "admin", "rol": "admin"})["rol"] == "admin"


def test_contrasenas_se_guardan_con_bcrypt():  # CP-10
    h = bcrypt.hashpw(b"clave-demo", bcrypt.gensalt(rounds=4))
    assert h.startswith(b"$2") and b"clave-demo" not in h
    assert bcrypt.checkpw(b"clave-demo", h) and not bcrypt.checkpw(b"otra", h)
