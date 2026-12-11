"""Vista previa de los archivos de una oferta, sin descargarlos."""

import io
from datetime import UTC, datetime

import pytest

from app.modelos.necesidades import Adjunto
from tests.test_adjuntos_ia import docx, xlsx
from tests.test_ofertas import datos, eml, subir  # noqa: F401

pytestmark = pytest.mark.usefixtures("limpiar")


def vista(cliente, datos, archivo):  # noqa: F811
    return cliente.get(f"/api/necesidades/{datos['necesidad']}/adjuntos/{archivo['id']}/vista")


def subida(cliente, datos, adjuntos):  # noqa: F811
    """Sube una oferta con esos adjuntos [(nombre, contenido, tipo)] y devuelve sus archivos por
    nombre (el correo es «oferta.eml»)."""
    respuesta = subir(
        cliente,
        datos,
        adjuntos=[(io.BytesIO(contenido), nombre) for nombre, contenido, _ in adjuntos],
        tipos_adjunto=[tipo for _, _, tipo in adjuntos],
    )
    assert respuesta.status_code == 201, respuesta.json
    return {a["nombre_archivo"]: a for a in respuesta.json["archivos"]}


def test_el_correo_de_la_oferta(cliente, datos):  # noqa: F811
    archivos = subida(cliente, datos, [("oferta.pdf", b"%PDF", "pdf")])
    respuesta = vista(cliente, datos, archivos["oferta.eml"])
    assert respuesta.status_code == 200, respuesta.json
    assert respuesta.json == {
        "tipo": "correo",
        "de": "ventas@acme.test",
        "fecha": "2026-10-22T09:15:00+02:00",
        "asunto": "RE: 2026102301 | Línea 3 | Rodamiento roto",
        "cuerpo": "Les adjuntamos nuestra oferta. Plazo: 4 semanas.",
        "recortado": False,
        "adjuntos": [],
    }


def test_word_excel_y_texto(cliente, datos):  # noqa: F811
    archivos = subida(
        cliente,
        datos,
        [
            ("oferta.docx", docx(), "word"),
            ("precios.xlsx", xlsx(), "excel"),
            ("notas.txt", b"Embalaje incluido", "otro"),
        ],
    )
    word = vista(cliente, datos, archivos["oferta.docx"]).json
    assert word == {
        "tipo": "texto",
        "texto": "Oferta OF-77\nRodamiento | 4\nPlazo: 4 semanas",
        "recortado": False,
    }
    excel = vista(cliente, datos, archivos["precios.xlsx"]).json
    assert excel == {
        "tipo": "tabla",
        "hojas": [
            {
                "nombre": "Oferta",
                "filas": [["Descripción", "Precio"], ["Rodamiento 6204", "12.5"]],
                "mas_filas": False,
            }
        ],
        "mas_hojas": False,
    }
    assert vista(cliente, datos, archivos["notas.txt"]).json["texto"] == "Embalaje incluido"


@pytest.mark.parametrize(
    ("nombre", "tipo", "esperado"),
    [
        ("oferta.pdf", "pdf", "pdf"),
        ("foto.JPG", "imagen", "imagen"),
        # Planos y formatos antiguos: no se pueden ver, se descargan.
        ("plano.step", "otro", "no_disponible"),
        ("oferta.xls", "excel", "no_disponible"),
    ],
)
def test_lo_que_muestra_el_navegador_o_no_se_puede_ver(cliente, datos, nombre, tipo, esperado):  # noqa: F811
    archivos = subida(cliente, datos, [(nombre, b"contenido", tipo)])
    assert vista(cliente, datos, archivos[nombre]).json["tipo"] == esperado


def test_un_archivo_danado_no_da_error(cliente, datos):  # noqa: F811
    archivos = subida(cliente, datos, [("roto.xlsx", b"no es un zip", "excel")])
    respuesta = vista(cliente, datos, archivos["roto.xlsx"])
    assert respuesta.status_code == 200
    assert respuesta.json["tipo"] == "no_disponible"
    assert "descárgalo" in respuesta.json["motivo"]


def test_un_texto_muy_largo_se_recorta(cliente, datos):  # noqa: F811
    archivos = subida(cliente, datos, [("largo.txt", b"a" * 100_001, "otro")])
    texto = vista(cliente, datos, archivos["largo.txt"]).json
    assert len(texto["texto"]) == 100_000
    assert texto["recortado"] is True


def test_caducado_o_de_otra_necesidad(app, cliente, datos):  # noqa: F811
    archivos = subida(cliente, datos, [("oferta.pdf", b"%PDF", "pdf")])
    otra = cliente.get(f"/api/necesidades/999999/adjuntos/{archivos['oferta.pdf']['id']}/vista")
    assert otra.status_code == 404
    with app.extensions["remate.sesiones"]() as sesion:
        sesion.get(Adjunto, archivos["oferta.pdf"]["id"]).caducado_en = datetime.now(UTC)
        sesion.commit()
    assert vista(cliente, datos, archivos["oferta.pdf"]).status_code == 410
