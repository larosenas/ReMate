"""CU-005 — Descargar de una vez todas las ofertas recibidas, que se adjuntan en SAP. En
`datos`, dos ofertas (FICMEC y Acme), cada una con su correo
`o.eml`."""

import io
import zipfile
from datetime import UTC, datetime

import pytest

from app.modelos.necesidades import Adjunto
from tests.test_adjudicacion import datos, eml, url  # noqa: F401
from tests.test_reparto import repartible, reparto_normal  # noqa: F401

pytestmark = pytest.mark.usefixtures("limpiar")


def _zip(respuesta):
    assert respuesta.status_code == 200, respuesta.json
    return zipfile.ZipFile(io.BytesIO(respuesta.data))


def _oferta_de_zeta(cliente, datos, pdfs):  # noqa: F811
    """Sube la oferta de Zeta con su correo y unos PDF adjuntos (nombre, contenido)."""
    respuesta = cliente.post(
        url(datos, "/ofertas"),
        data={
            "correo": (io.BytesIO(eml("ofertas@zeta.test")), "z.eml"),
            "adjuntos": [(io.BytesIO(contenido), nombre) for nombre, contenido in pdfs],
            "tipos_adjunto": ["pdf"] * len(pdfs),
        },
        content_type="multipart/form-data",
    )
    assert respuesta.status_code == 201, respuesta.json


def test_descarga_los_archivos_de_todas_las_ofertas_por_proveedor(cliente, datos):  # noqa: F811
    _oferta_de_zeta(cliente, datos, [("oferta.pdf", b"%PDF-1.4 zeta")])
    respuesta = cliente.get(url(datos, "/ofertas.zip"))
    archivo = _zip(respuesta)
    esperados = ["Acme/o.eml", "FICMEC/o.eml", "Zeta/oferta.pdf", "Zeta/z.eml"]
    assert sorted(archivo.namelist()) == esperados
    assert archivo.read("Acme/o.eml") == eml("ventas@acme.test")
    assert archivo.read("Zeta/oferta.pdf") == b"%PDF-1.4 zeta"
    assert respuesta.mimetype == "application/zip"
    assert "ofertas.zip" in respuesta.headers["Content-Disposition"]


def test_dos_archivos_con_el_mismo_nombre_no_se_pisan(cliente, datos):  # noqa: F811
    pdfs = [("oferta.pdf", b"%PDF-1.4 uno"), ("oferta.pdf", b"%PDF-1.4 dos")]
    _oferta_de_zeta(cliente, datos, pdfs)
    archivo = _zip(cliente.get(url(datos, "/ofertas.zip")))
    pdfs = sorted(n for n in archivo.namelist() if n.endswith(".pdf"))
    assert pdfs == ["Zeta/oferta (2).pdf", "Zeta/oferta.pdf"]
    assert {archivo.read(n) for n in pdfs} == {b"%PDF-1.4 uno", b"%PDF-1.4 dos"}


def test_no_incluye_los_archivos_de_la_necesidad_ni_los_correos_de_remate(cliente, datos):  # noqa: F811
    archivo = _zip(cliente.get(url(datos, "/ofertas.zip")))
    # La solicitud (.eml que genera ReMate) no es una oferta recibida.
    assert all(n.split("/")[0] in ("FICMEC", "Acme") for n in archivo.namelist())


def test_lo_borrado_por_antiguedad_se_avisa_dentro_del_zip(app, cliente, datos):  # noqa: F811
    with app.extensions["remate.sesiones"]() as sesion:
        correo = (
            sesion.query(Adjunto)
            .filter_by(oferta_id=datos["sin_lineas"], tipo="correo_oferta")
            .one()
        )
        correo.caducado_en = datetime(2026, 12, 1, tzinfo=UTC)
        sesion.commit()
    archivo = _zip(cliente.get(url(datos, "/ofertas.zip")))
    assert "Acme/o.eml" not in archivo.namelist()
    aviso = archivo.read("ARCHIVOS QUE FALTAN.txt").decode("utf-8")
    assert "- Acme: o.eml (borrado por antigüedad)" in aviso


def test_sin_archivos_de_ofertas_es_un_404(cliente, datos):  # noqa: F811
    otra = cliente.post(
        "/api/necesidades",
        data={
            "titulo": "Sin ofertas",
            "proyecto": "X",
            "peticionario_id": str(datos["ana"]),
            "descripcion": "Nada.",
        },
        content_type="multipart/form-data",
    ).json
    respuesta = cliente.get(f"/api/necesidades/{otra['id']}/ofertas.zip")
    assert respuesta.status_code == 404
    assert respuesta.json["error"] == "no_encontrado"


def test_nombres_que_windows_no_admite():
    from app.servicios.zip_ofertas import nombre_seguro

    assert nombre_seguro('Acme: "S/L" <ES>?') == "Acme_ _S_L_ _ES__"
    assert nombre_seguro("  . ") == "archivo"
    assert nombre_seguro("CON") == "_CON"


def test_necesidad_que_no_existe(cliente):
    assert cliente.get("/api/necesidades/999999/ofertas.zip").status_code == 404


def test_en_una_parte_de_un_reparto_van_las_ofertas_de_la_original(cliente, repartible):  # noqa: F811
    partes = reparto_normal(cliente, repartible).json["partes"]
    archivo = _zip(cliente.get(f"/api/necesidades/{partes[0]['id']}/ofertas.zip"))
    carpetas = {n.split("/")[0] for n in archivo.namelist()}
    assert {"FICMEC", "Acme", "Zeta"} <= carpetas


def test_si_no_queda_ningun_archivo_es_un_410(app, cliente, datos):  # noqa: F811
    with app.extensions["remate.sesiones"]() as sesion:
        for adjunto in sesion.query(Adjunto).filter(Adjunto.oferta_id.isnot(None)):
            adjunto.caducado_en = datetime(2026, 12, 1, tzinfo=UTC)
        sesion.commit()
    respuesta = cliente.get(url(datos, "/ofertas.zip"))
    assert respuesta.status_code == 410
    assert "Outlook" in respuesta.json["mensaje"]


@pytest.mark.parametrize("estado", ["borrada", "sustituida"])
def test_no_van_las_ofertas_borradas_ni_sustituidas(app, cliente, datos, estado):  # noqa: F811
    """Solo las ofertas vigentes, las que se comparan."""
    from app.modelos.ofertas import Oferta

    with app.extensions["remate.sesiones"]() as sesion:
        sesion.get(Oferta, datos["sin_lineas"]).estado_oferta = estado
        sesion.commit()
    archivo = _zip(cliente.get(url(datos, "/ofertas.zip")))
    assert [n.split("/")[0] for n in archivo.namelist()] == ["FICMEC"]


def test_un_archivo_que_no_se_puede_leer_no_tumba_el_zip(cliente, datos, monkeypatch):  # noqa: F811
    """Un archivo sin permiso de lectura va a los que faltan."""
    escribir = zipfile.ZipFile.write

    def write(self, ruta, nombre=None, *args, **kwargs):
        if nombre == "Acme/o.eml":
            raise PermissionError("sin permiso")
        return escribir(self, ruta, nombre, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "write", write)
    archivo = _zip(cliente.get(url(datos, "/ofertas.zip")))
    assert "FICMEC/o.eml" in archivo.namelist()
    assert "Acme/o.eml" not in archivo.namelist()
    aviso = archivo.read("ARCHIVOS QUE FALTAN.txt").decode("utf-8")
    assert "- Acme: o.eml (no se ha podido leer)" in aviso


def test_un_nombre_muy_largo_repetido_no_pasa_del_limite_de_windows():
    """Con « (2)» detrás, el nombre sigue en 255 caracteres."""
    from app.servicios.zip_ofertas import _sin_repetir, nombre_seguro

    largo = nombre_seguro("a" * 300 + ".pdf")
    assert len(largo) <= 255
    assert largo.endswith(".pdf")
    usados: set[str] = set()
    primero = _sin_repetir("Zeta", largo, usados)
    segundo = _sin_repetir("Zeta", largo, usados)
    assert primero != segundo
    assert all(len(r.split("/")[1]) <= 255 for r in (primero, segundo))
    assert segundo.endswith(" (2).pdf")


def test_dos_proveedores_con_el_mismo_nombre_van_en_carpetas_distintas(app, cliente, datos):  # noqa: F811
    """Dos proveedores que se llaman igual no comparten carpeta."""
    from app.modelos.ofertas import Oferta

    with app.extensions["remate.sesiones"]() as sesion:
        sesion.get(Oferta, datos["sin_lineas"]).proveedor.nombre = "FICMEC"
        sesion.commit()
    carpetas = {n.split("/")[0] for n in _zip(cliente.get(url(datos, "/ofertas.zip"))).namelist()}
    assert len(carpetas) == 2
    assert "FICMEC" in carpetas
