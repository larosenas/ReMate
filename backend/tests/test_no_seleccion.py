"""CU-005 — Correo a los proveedores cuya oferta no se eligió (la IA se simula)."""

from datetime import UTC, date, datetime
from decimal import Decimal
from email import message_from_bytes
from email.policy import default

import pytest

from app.modelos.necesidades import Necesidad
from app.modelos.ofertas import Oferta
from app.servicios import no_seleccion
from tests.test_adjudicacion import adjudicacion, datos, url  # noqa: F401

pytestmark = pytest.mark.usefixtures("limpiar")


def oferta(importe=None, fecha=None, moneda="EUR"):
    return Oferta(
        importe_sin_iva=Decimal(importe) if importe else None,
        fecha_entrega_estimada=fecha,
        moneda=moneda,
    )


ELEGIDA = oferta("100", date(2026, 12, 1))


@pytest.mark.parametrize(
    ("no_elegida", "esperado"),
    [
        (
            oferta("112", date(2026, 12, 1)),
            ["Su oferta era un 12 % más cara que la seleccionada."],
        ),
        # Redondeo a la unidad, la mitad hacia arriba.
        (oferta("111.5"), ["Su oferta era un 12 % más cara que la seleccionada."]),
        (
            oferta("100.3"),
            ["Su oferta era algo más cara que la seleccionada (menos de un 1 %)."],
        ),
        # Más barata o igual: del precio no se habla.
        (oferta("90", date(2026, 12, 1)), []),
        (oferta("100"), []),
        # Monedas distintas (ADR 0010) o sin importe: no se comparan.
        (oferta("500", moneda="USD"), []),
        (oferta(None, date(2026, 11, 1)), []),
        (
            oferta("90", date(2026, 12, 2)),
            ["Su fecha de entrega era 1 día más tarde que la de la seleccionada."],
        ),
        (
            oferta("125", date(2026, 12, 10)),
            [
                "Su oferta era un 25 % más cara que la seleccionada.",
                "Su fecha de entrega era 9 días más tarde que la de la seleccionada.",
            ],
        ),
    ],
)
def test_motivos(no_elegida, esperado):
    assert no_seleccion.motivos(no_elegida, ELEGIDA) == esperado


def test_motivos_en_ingles():
    assert no_seleccion.motivos(oferta("112", date(2026, 12, 10)), ELEGIDA, ingles=True) == [
        "Your quotation was 12% more expensive than the selected one.",
        "Your delivery date was 9 days later than the selected one.",
    ]


def test_la_elegida_a_cero_no_divide_por_cero():
    assert no_seleccion.motivos(oferta("10"), oferta("0")) == []


# --- API ------------------------------------------------------------------------------------
# En `datos`, FICMEC (51,25 EUR, entrega el 15/11/2026) es la elegida; Acme (40 EUR, el
# 30/11/2026) era más barata pero entregaba 15 días más tarde.


@pytest.fixture
def adjudicada(cliente, datos):  # noqa: F811
    respuesta = cliente.post(url(datos, "/adjudicacion"), json=adjudicacion(datos))
    assert respuesta.status_code == 200, respuesta.json
    return datos


def ruta(datos, oferta_id, final=""):  # noqa: F811
    return url(datos, f"/ofertas/{oferta_id}/no-seleccion{final}")


def test_borrador_sin_ia_solo_habla_de_lo_que_fue_peor(cliente, adjudicada):
    borrador = cliente.post(ruta(adjudicada, adjudicada["sin_lineas"], "/borrador")).json
    assert borrador["motivos"] == [
        "Su fecha de entrega era 15 días más tarde que la de la seleccionada."
    ]
    assert borrador["con_ia"] is False
    assert borrador["avisos"] == [no_seleccion.AVISO_SIN_IA]
    assert borrador["para"] == "ventas@acme.test"
    cuerpo = borrador["cuerpo"]
    assert "hemos decidido adjudicar el pedido a otro proveedor" in cuerpo
    assert "15 días más tarde" in cuerpo
    # Nada de la elegida: ni su proveedor, ni su importe, ni su fecha.
    for dato in ("FICMEC", "51,25", "51.25", "15/11/2026"):
        assert dato not in cuerpo
    assert cuerpo.endswith("Un saludo,\nAna Prueba\nIndustrias Ficticias\n")


def test_si_la_introduccion_no_vale_se_descarta_con_aviso(cliente, adjudicada, monkeypatch):
    monkeypatch.setattr(
        no_seleccion.ia,
        "redactar_no_seleccion",
        lambda _config, **_datos: {"introduccion": "La elegida costaba 51,25 EUR.", "avisos": []},
    )
    borrador = cliente.post(ruta(adjudicada, adjudicada["sin_lineas"], "/borrador")).json
    assert borrador["con_ia"] is False
    assert borrador["avisos"] == [no_seleccion.AVISO_INTRODUCCION]
    assert "51,25" not in borrador["cuerpo"]
    assert "15 días más tarde" in borrador["cuerpo"]


def test_sin_motivos_avisa_y_no_llama_a_la_ia(app, cliente, adjudicada, monkeypatch):
    with app.extensions["remate.sesiones"]() as sesion:
        sesion.get(Oferta, adjudicada["sin_lineas"]).fecha_entrega_estimada = date(2026, 11, 10)
        sesion.commit()

    def no_llamar(*_args, **_kwargs):
        raise AssertionError("no se debe llamar a la IA")

    monkeypatch.setattr(no_seleccion.ia, "redactar_no_seleccion", no_llamar)
    borrador = cliente.post(ruta(adjudicada, adjudicada["sin_lineas"], "/borrador")).json
    assert borrador["motivos"] == []
    assert borrador["avisos"] == [no_seleccion.AVISO_SIN_MOTIVOS]
    assert "otro proveedor.\n\nAgradecemos" in borrador["cuerpo"]


def test_cuando_se_puede_preparar(app, cliente, datos):  # noqa: F811
    acme = datos["sin_lineas"]
    # Antes de adjudicar, no.
    assert cliente.post(ruta(datos, acme, "/borrador")).status_code == 409
    cliente.post(url(datos, "/adjudicacion"), json=adjudicacion(datos))
    # A la elegida, no.
    elegida = cliente.post(ruta(datos, datos["oferta"], "/borrador"))
    assert elegida.status_code == 400
    assert elegida.json["detalles"]["campo"] == "oferta_id"
    assert cliente.post(ruta(datos, 999999, "/borrador")).status_code == 404
    assert cliente.post(url(datos, f"/ofertas/{acme}/no-seleccion/borrador")).status_code == 200
    # Cancelada, ya no.
    with app.extensions["remate.sesiones"]() as sesion:
        sesion.get(Necesidad, datos["necesidad"]).estado = "cancelada"
        sesion.commit()
    assert cliente.post(ruta(datos, acme, "/borrador")).status_code == 409


def test_descargar_el_eml(cliente, adjudicada):
    respuesta = cliente.post(
        ruta(adjudicada, adjudicada["sin_lineas"]), json={"cuerpo": "Buenos días:\n\nTexto."}
    )
    assert respuesta.status_code == 200, respuesta.json
    assert "no seleccionada Acme.eml" in respuesta.headers["Content-Disposition"]
    correo = message_from_bytes(respuesta.data, policy=default)
    assert correo["To"] == "ventas@acme.test"
    assert correo["X-Unsent"] == "1"
    assert correo.get_content().replace("\r\n", "\n").strip() == "Buenos días:\n\nTexto."
    vacio = cliente.post(ruta(adjudicada, adjudicada["sin_lineas"]), json={"cuerpo": " "})
    assert vacio.status_code == 400
    assert vacio.json["detalles"]["campo"] == "cuerpo"


# --- Casos límite ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "texto",
    [
        "Su fecha de entrega era treinta días más tarde.",  # cifra en letras y equivocada
        "Le agradecemos mucho su interés.",  # se salta los motivos
        "FICMEC entregaba antes que ustedes.",  # nombra al elegido
        "Su oferta era un 15 % más cara.",  # otra cifra
    ],
)
def test_la_ia_no_puede_cambiar_los_motivos(cliente, adjudicada, monkeypatch, texto):
    """La IA solo redacta la frase de introducción; los motivos los pone siempre el código,
    tal cual, y una introducción con cifras (en número o en letra) o con el nombre de un
    proveedor de la necesidad se descarta. Que no invente otro motivo sin cifras («la calidad
    era inferior») no se puede comprobar aquí: lo dicen sus instrucciones y lo revisa el
    ingeniero."""
    monkeypatch.setattr(
        no_seleccion.ia,
        "redactar_no_seleccion",
        lambda _config, **_datos: {"introduccion": texto, "avisos": []},
    )
    borrador = cliente.post(ruta(adjudicada, adjudicada["sin_lineas"], "/borrador")).json
    assert "15 días más tarde que la de la seleccionada." in borrador["cuerpo"]
    assert "FICMEC" not in borrador["cuerpo"]
    assert "treinta" not in borrador["cuerpo"]
    assert "15 %" not in borrador["cuerpo"]


def test_a_la_ia_no_le_llegan_cifras(cliente, adjudicada, monkeypatch):
    recibido = {}

    def redactar(_config, **enviado):
        recibido.update(enviado)
        return {"introduccion": "Le explicamos el motivo.", "avisos": []}

    monkeypatch.setattr(no_seleccion.ia, "redactar_no_seleccion", redactar)
    borrador = cliente.post(ruta(adjudicada, adjudicada["sin_lineas"], "/borrador")).json
    assert recibido == {"titulo": "Rodamientos", "temas": ["entrega"], "ingles": False}
    assert borrador["con_ia"] is True
    assert (
        "Le explicamos el motivo. Su fecha de entrega era 15 días más tarde" in borrador["cuerpo"]
    )


def test_el_mismo_plazo_con_correos_de_dias_distintos_no_es_un_retraso(app, cliente, adjudicada):
    """Con «4 semanas» en las dos, las dos fechas se cuentan desde el mismo día."""
    with app.extensions["remate.sesiones"]() as sesion:
        for clave, correo, fecha in (
            ("oferta", datetime(2026, 11, 2, 10, tzinfo=UTC), date(2026, 11, 30)),
            ("sin_lineas", datetime(2026, 11, 12, 10, tzinfo=UTC), date(2026, 12, 10)),
        ):
            o = sesion.get(Oferta, adjudicada[clave])
            o.fecha_correo, o.plazo_entrega_texto, o.fecha_entrega_estimada = (
                correo,
                "4 semanas",
                fecha,
            )
            for linea in o.lineas:
                linea.fecha_entrega = None
        sesion.commit()
    borrador = cliente.post(ruta(adjudicada, adjudicada["sin_lineas"], "/borrador")).json
    assert borrador["motivos"] == []


def test_un_sustituto_suelto_en_el_cuerpo_no_da_error_500(cliente, adjudicada):
    """Un carácter que no se puede codificar no rompe el .eml."""
    respuesta = cliente.post(
        ruta(adjudicada, adjudicada["sin_lineas"]),
        data='{"cuerpo": "\\ud800 hola"}',
        content_type="application/json",
    )
    assert respuesta.status_code == 200, respuesta.json


def test_el_idioma_lo_elige_la_pestana(app, cliente, adjudicada, monkeypatch):
    """Pestaña «Español» o «Inglés» del correo: manda sobre el idioma
    del proveedor; sin elegir, el del proveedor, como antes. La IA sigue sin recibir cifras."""
    with app.extensions["remate.sesiones"]() as sesion:
        sesion.get(Oferta, adjudicada["sin_lineas"]).datos_ia = {"respuesta": {"idioma": "de"}}
        sesion.commit()
    recibido = []
    monkeypatch.setattr(
        no_seleccion.ia,
        "redactar_no_seleccion",
        lambda _config, **enviado: recibido.append(enviado) or {"introduccion": "", "avisos": []},
    )
    oferta = adjudicada["sin_lineas"]
    sin_elegir = cliente.post(ruta(adjudicada, oferta, "/borrador")).json
    assert sin_elegir["idioma"] == "en"
    assert no_seleccion.AVISO_INGLES in sin_elegir["avisos"]
    espanol = cliente.post(ruta(adjudicada, oferta, "/borrador?idioma=es")).json
    assert espanol["idioma"] == "es"
    assert espanol["cuerpo"].startswith("Buenos días:")
    assert "15 días más tarde" in espanol["cuerpo"]
    assert no_seleccion.AVISO_INGLES not in espanol["avisos"]
    ingles = cliente.post(ruta(adjudicada, oferta, "/borrador?idioma=en")).json
    assert ingles["cuerpo"].startswith("Good morning,")
    assert "15 days later than the selected one" in ingles["cuerpo"]
    # Elegido en la pestaña, no hace falta avisar de por qué va en inglés.
    assert no_seleccion.AVISO_INGLES not in ingles["avisos"]
    assert [r["ingles"] for r in recibido] == [True, False, True]
    assert all(set(r) == {"titulo", "temas", "ingles"} for r in recibido)
