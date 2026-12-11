"""Editar después de pedir ofertas (datos inventados).

Hasta adjudicar («En cotización» y «En evaluación»): cambiar la descripción, añadir adjuntos y
pedir oferta a más proveedores, sin volver atrás de estado. Cada cambio queda en el historial. El
título y el proyecto no cambian (van en el asunto de todos los correos).
"""

import io

import pytest
from sqlalchemy import select

from app.modelos.listas import Proveedor
from tests.test_ofertas import datos  # noqa: F401

pytestmark = pytest.mark.usefixtures("limpiar")


def base(datos):  # noqa: F811
    return f"/api/necesidades/{datos['necesidad']}"


def test_cambiar_la_descripcion_en_cotizacion_queda_en_el_historial(cliente, datos):  # noqa: F811
    respuesta = cliente.patch(
        f"{base(datos)}/descripcion",
        json={"descripcion": "  6 rodamientos 6204-2RS inox.  ", "peticionario_id": datos["ana"]},
    )
    assert respuesta.status_code == 200, respuesta.json
    necesidad = respuesta.json
    assert necesidad["descripcion"] == "6 rodamientos 6204-2RS inox."
    assert necesidad["estado"] == "en_cotizacion"
    [cambio] = necesidad["cambios_datos"]
    assert cambio["que"] == "descripcion"
    assert cambio["peticionario"]["nombre_completo"] == "Ana Prueba"
    # Sin cambios, se dice; vacía, no vale.
    igual = cliente.patch(
        f"{base(datos)}/descripcion",
        json={"descripcion": "6 rodamientos 6204-2RS inox.", "peticionario_id": datos["ana"]},
    )
    assert igual.status_code == 400
    assert igual.json["mensaje"] == "La descripción no ha cambiado."
    vacia = cliente.patch(
        f"{base(datos)}/descripcion", json={"descripcion": " ", "peticionario_id": datos["ana"]}
    )
    assert vacia.status_code == 400


def test_la_descripcion_no_se_cambia_tras_adjudicar(app, cliente, datos):  # noqa: F811
    from app.modelos.necesidades import Necesidad

    with app.extensions["remate.sesiones"]() as sesion:
        sesion.get(Necesidad, datos["necesidad"]).estado = "pendiente_solicitud_sap"
        sesion.commit()
    respuesta = cliente.patch(
        f"{base(datos)}/descripcion",
        json={"descripcion": "Otra cosa.", "peticionario_id": datos["ana"]},
    )
    assert respuesta.status_code == 409


def test_anadir_adjuntos_en_cotizacion_pide_quien(cliente, datos):  # noqa: F811
    ruta = f"{base(datos)}/adjuntos"
    archivo = {"adjuntos": [(io.BytesIO(b"plano"), "plano v2.pdf")]}
    sin_quien = cliente.post(ruta, data=archivo, content_type="multipart/form-data")
    assert sin_quien.status_code == 400
    assert sin_quien.json["detalles"]["campo"] == "peticionario_id"
    respuesta = cliente.post(
        ruta,
        data={
            "adjuntos": [(io.BytesIO(b"plano"), "plano v2.pdf")],
            "peticionario_id": str(datos["ana"]),
        },
        content_type="multipart/form-data",
    )
    assert respuesta.status_code == 201, respuesta.json
    necesidad = cliente.get(base(datos)).json
    assert [a["nombre_archivo"] for a in necesidad["adjuntos"]] == ["plano v2.pdf"]
    [cambio] = necesidad["cambios_datos"]
    assert (cambio["que"], cambio["detalle"]) == ("adjuntos", "plano v2.pdf")


def _ampliar(cliente, datos, proveedores, **extra):  # noqa: F811
    return cliente.post(
        f"{base(datos)}/solicitud/ampliacion",
        json={
            "peticionario_id": datos["ana"],
            "proveedor_ids": proveedores,
            "cuerpo": "Buenos días: les solicitamos oferta.",
            **extra,
        },
    )


def test_pedir_oferta_a_mas_proveedores(app, cliente, datos):  # noqa: F811
    with app.extensions["remate.sesiones"]() as sesion:
        beta = Proveedor(nombre="Beta", email="ventas@beta.test")
        sesion.add(beta)
        sesion.commit()
        datos["beta"] = beta.id
    borrador = cliente.post(f"{base(datos)}/solicitud/ampliacion/borrador", json={})
    assert borrador.status_code == 200, borrador.json
    assert borrador.json["asunto"].startswith("2026")
    respuesta = _ampliar(cliente, datos, [datos["zeta"], datos["beta"]])
    assert respuesta.status_code == 200, respuesta.json
    necesidad = respuesta.json
    assert necesidad["estado"] == "en_cotizacion"
    assert [p["nombre"] for p in necesidad["proveedores_solicitados"]] == ["Acme", "Beta", "Zeta"]
    # Con 3 ya no hace falta el motivo de pedir a pocos.
    assert necesidad["motivo_pocos_proveedores"] is None
    # Un .eml nuevo, solo con los nuevos en copia oculta; el primero sigue ahí.
    assert [s["nombre_archivo"] for s in necesidad["solicitudes_eml"]] == [
        f"{necesidad['codigo']} solicitud de oferta.eml",
        f"{necesidad['codigo']} solicitud de oferta (2).eml",
    ]
    eml = cliente.get(f"{base(datos)}/adjuntos/{necesidad['solicitudes_eml'][1]['id']}")
    assert b"ventas@beta.test" in eml.data
    assert b"ofertas@zeta.test" in eml.data
    assert b"ventas@acme.test" not in eml.data
    [cambio] = necesidad["cambios_datos"]
    assert (cambio["que"], cambio["detalle"]) == ("proveedores", "Beta, Zeta")


def test_no_se_pide_otra_vez_al_mismo(cliente, datos):  # noqa: F811
    respuesta = _ampliar(cliente, datos, [datos["acme"]])
    assert respuesta.status_code == 400
    assert respuesta.json["detalles"]["campo"] == "proveedor_ids"
    assert "Acme" in respuesta.json["mensaje"]
    assert _ampliar(cliente, datos, []).status_code == 400


def test_con_menos_de_tres_sigue_el_motivo(cliente, datos):  # noqa: F811
    necesidad = _ampliar(cliente, datos, [datos["zeta"]]).json
    assert len(necesidad["proveedores_solicitados"]) == 2
    assert necesidad["motivo_pocos_proveedores"] == "urgencia"


def test_en_una_parte_de_un_reparto_no_se_amplia(app, cliente, datos):  # noqa: F811
    from app.modelos.necesidades import Necesidad

    with app.extensions["remate.sesiones"]() as sesion:
        original = sesion.get(Necesidad, datos["necesidad"])
        original.estado = "repartida"  # como la deja el reparto (ADR 0017)
        parte = Necesidad(
            codigo=f"{original.codigo}-A",
            titulo=original.titulo,
            proyecto=original.proyecto,
            descripcion=original.descripcion,
            estado="en_evaluacion",
            peticionario_id=original.peticionario_id,
            origen=original,
        )
        sesion.add(parte)
        sesion.commit()
        datos["parte"] = parte.id
    parte = {**datos, "necesidad": datos["parte"]}
    # Tras repartir no se edita en ningún sitio, así que el mensaje no
    # manda a la original (antes decía «hazlo en la necesidad original»).
    for necesidad in (parte, datos):
        respuesta = _ampliar(cliente, necesidad, [datos["zeta"]])
        assert respuesta.status_code == 409
        assert "ya se ha repartido" in respuesta.json["mensaje"]
        assert "original" not in respuesta.json["mensaje"]


def _cambiar_estado_desde_otra_sesion(app, necesidad_id, estado):
    from app.modelos.necesidades import Necesidad

    with app.extensions["remate.sesiones"]() as otra:
        otra.get(Necesidad, necesidad_id).estado = estado
        otra.commit()


@pytest.mark.parametrize("estado", ["pendiente_solicitud_sap", "cancelada"])
def test_adjuntos_mientras_otro_adjudica_o_cancela(app, datos, estado):  # noqa: F811
    """La necesidad ya estaba leída en la sesión cuando otra persona
    la adjudica o cancela; al bloquearla hay que volver a leer el estado, no usar el antiguo."""
    from app.modelos.necesidades import Adjunto, Necesidad
    from app.servicios import necesidades
    from app.servicios.necesidades import ArchivoSubido, TransicionNoPermitida

    raiz = app.config["REMATE"].archivos_dir
    with app.extensions["remate.sesiones"]() as sesion:
        # Se guarda la referencia: si no, SQLAlchemy la suelta y la vuelve a leer fresca.
        ya_leida = sesion.get(Necesidad, datos["necesidad"])
        assert ya_leida.estado == "en_cotizacion"
        _cambiar_estado_desde_otra_sesion(app, datos["necesidad"], estado)
        with pytest.raises(TransicionNoPermitida):
            necesidades.anadir_adjuntos(
                sesion,
                raiz,
                datos["necesidad"],
                [ArchivoSubido("plano v2.pdf", "application/pdf", b"plano")],
                datos["ana"],
            )
        sesion.rollback()
        nombres = sesion.scalars(
            select(Adjunto.nombre_archivo).where(Adjunto.necesidad_id == datos["necesidad"])
        ).all()
        assert "plano v2.pdf" not in nombres


def test_adjuntos_mientras_otro_pide_ofertas_quedan_en_el_historial(app, datos):  # noqa: F811
    """Lo mismo, pero leída en «Necesidad creada» y, antes de bloquearla, otra persona pide
    ofertas. El adjunto se añade ya «En cotización», así que va al historial con quién."""
    from app.modelos.necesidades import Necesidad
    from app.servicios import necesidades
    from app.servicios.necesidades import ArchivoSubido

    _cambiar_estado_desde_otra_sesion(app, datos["necesidad"], "necesidad_creada")
    raiz = app.config["REMATE"].archivos_dir
    with app.extensions["remate.sesiones"]() as sesion:
        ya_leida = sesion.get(Necesidad, datos["necesidad"])
        assert ya_leida.estado == "necesidad_creada"
        _cambiar_estado_desde_otra_sesion(app, datos["necesidad"], "en_cotizacion")
        necesidades.anadir_adjuntos(
            sesion,
            raiz,
            datos["necesidad"],
            [ArchivoSubido("x.pdf", "application/pdf", b"x")],
            datos["ana"],
        )
        assert [(c.que, c.detalle) for c in ya_leida.cambios_datos] == [("adjuntos", "x.pdf")]


def test_deshacer_cotizacion_quita_mas_proveedores_del_historial(app, cliente, datos):  # noqa: F811
    """Al deshacer «En cotización» en el modo admin se borran los
    .eml y los proveedores consultados; «Más proveedores» ya no es cierto y sale del historial. Los
    cambios de la descripción y los adjuntos siguen siendo ciertos y se quedan."""
    from app.servicios import admin

    assert _ampliar(cliente, datos, [datos["zeta"]]).status_code == 200
    descripcion = cliente.patch(
        f"{base(datos)}/descripcion",
        json={"descripcion": "Otra descripción.", "peticionario_id": datos["ana"]},
    )
    assert descripcion.status_code == 200
    with app.extensions["remate.sesiones"]() as sesion:
        admin.deshacer(
            sesion, app.config["REMATE"].archivos_dir, datos["necesidad"], "en_cotizacion"
        )
    necesidad = cliente.get(base(datos)).json
    assert necesidad["estado"] == "necesidad_creada"
    assert [c["que"] for c in necesidad["cambios_datos"]] == ["descripcion"]


@pytest.mark.parametrize("raro", ["con\x00nulo", "sustituto \ud800 suelto"])
def test_descripcion_con_caracteres_que_no_se_guardan(cliente, datos, raro):  # noqa: F811
    """El carácter nulo y un sustituto suelto daban 500 al cambiar
    la descripción (y ya antes, al crear la necesidad). Ahora, 400 en el campo."""
    cambio = cliente.patch(
        f"{base(datos)}/descripcion", json={"descripcion": raro, "peticionario_id": datos["ana"]}
    )
    assert cambio.status_code == 400
    assert cambio.json["detalles"]["campo"] == "descripcion"


def test_crear_con_nulo_en_la_descripcion(cliente, datos):  # noqa: F811
    """Lo mismo al crear (formulario multipart: un sustituto suelto ni siquiera se puede enviar)."""
    nueva = cliente.post(
        "/api/necesidades",
        data={
            "titulo": "Rodamientos",
            "proyecto": "P-1",
            "descripcion": "con\x00nulo",
            "peticionario_id": str(datos["ana"]),
        },
        content_type="multipart/form-data",
    )
    assert nueva.status_code == 400
    assert nueva.json["detalles"]["campo"] == "descripcion"
