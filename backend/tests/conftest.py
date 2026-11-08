"""
Configuración común de las pruebas automatizadas.

Cada ejecución usa una base de datos SQLite temporal (nunca la de producción)
y credenciales docentes de prueba. Judge0 y la API de Claude no se llaman:
las pruebas que pasan por la ejecución de código simulan la respuesta de Judge0.
"""

import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.pop("DATABASE_URL", None)
os.environ["DOCENTE_USUARIO"] = "profe_prueba"
os.environ["DOCENTE_CLAVE"] = "clave_prueba"

import app.db as db  # noqa: E402

db.DB_PATH = Path(tempfile.mkdtemp()) / "tutor_pruebas.db"

import main  # noqa: E402  (crea las tablas y carga el catálogo en la base temporal)
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def cliente():
    return TestClient(main.app)


@pytest.fixture
def panel_cerrado(monkeypatch):
    """Activa el inicio de sesión del panel docente durante una prueba."""
    monkeypatch.setenv("PANEL_DOCENTE_ABIERTO", "false")
