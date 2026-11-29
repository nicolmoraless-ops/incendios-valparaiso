"""Configuración común de pytest: rutas de import y variables de entorno de prueba (sin secretos reales)."""
import importlib.util
import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src" / "ia"))
sys.path.insert(0, str(RAIZ / "src" / "api"))

os.environ.setdefault("JWT_SECRET", "secreto-solo-para-pruebas")
os.environ.setdefault("INTERNAL_API_KEY", "clave-interna-pruebas")
os.environ.setdefault("DATABASE_URL", "postgresql://x:x@localhost:1/x")


def cargar_modulo(nombre: str, ruta: Path):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture(scope="session")
def modelo_entrenado(tmp_path_factory):
    """Entrena una vez el modelo (mismo código que el build de Docker y SageMaker)."""
    import train
    salida = tmp_path_factory.mktemp("modelo")
    X, y = train.generar_dataset()
    modelo, metricas = train.entrenar(X, y, "sintetico-generado")
    train.guardar(modelo, metricas, salida)
    return salida, modelo, metricas
