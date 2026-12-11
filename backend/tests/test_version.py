"""Versión de ReMate (ADR 0018): un solo archivo VERSION en la raíz, que se ve en Swagger,
en /api/salud y en el registro al arrancar."""

from unittest.mock import MagicMock, Mock

import pytest

from app import servir
from app.version import ARCHIVO, DESCONOCIDA, leer_version


def test_el_archivo_version_del_repositorio_es_valido():
    assert leer_version() != DESCONOCIDA
    assert leer_version() == ARCHIVO.read_text(encoding="utf-8").strip()


def test_lee_la_version_sin_espacios_ni_salto_de_linea(tmp_path):
    archivo = tmp_path / "VERSION"
    archivo.write_text(" 2.10.3\n", encoding="utf-8")
    assert leer_version(archivo) == "2.10.3"


def test_sin_archivo_es_desconocida(tmp_path):
    assert leer_version(tmp_path / "VERSION") == DESCONOCIDA


@pytest.mark.parametrize(
    "texto", ["", "1.6", "v1.6.0", "1.6.0-beta", "1.6.0\n1.7.0", "uno.dos.tres"]
)
def test_formato_no_valido_es_desconocida(tmp_path, texto):
    archivo = tmp_path / "VERSION"
    archivo.write_text(texto, encoding="utf-8")
    assert leer_version(archivo) == DESCONOCIDA


def test_salud_y_swagger_dicen_la_version(cliente):
    assert cliente.get("/api/salud").get_json()["version"] == leer_version()
    info = cliente.get("/api/docs/openapi.json").get_json()["info"]
    assert info["version"] == leer_version()


@pytest.fixture
def arranque(monkeypatch):
    """`servir()` con una aplicación falsa: ni configuración real ni Waitress."""
    app = MagicMock()
    app.config = {}
    monkeypatch.setattr(servir, "cargar_config", Mock())
    monkeypatch.setattr(servir, "create_app", Mock(return_value=app))
    monkeypatch.setattr(servir, "serve", Mock())
    return app


def test_el_arranque_deja_la_version_en_el_registro(arranque):
    arranque.config["REMATE_VERSION"] = "1.6.0"
    servir.servir()
    arranque.logger.info.assert_called_once_with("Arranca ReMate %s", "1.6.0")
    arranque.logger.warning.assert_not_called()


def test_sin_version_el_arranque_avisa_y_sigue(arranque):
    arranque.config["REMATE_VERSION"] = DESCONOCIDA
    servir.servir()
    arranque.logger.warning.assert_called_once()
    servir.serve.assert_called_once()
