"""ADR 0017 — Repartir una necesidad entre varios proveedores.

En `repartible`: FICMEC (Rodamiento sin fecha propia y Montaje el 20/11; oferta el 15/11), Acme
(Útil Y, oferta el 30/11, importe que no es la suma de sus líneas) y Zeta (oferta sin parte).
"""

import io
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import event

from app.modelos.listas import Peticionario
from app.modelos.necesidades import Adjunto, CambioEstado, Necesidad
from app.modelos.ofertas import LineaOferta, Oferta
from app.servicios import adjudicacion as servicio_adjudicacion
from app.servicios import caducidad, reparto
from app.servicios import necesidades as servicio_necesidades
from app.servicios import ofertas as servicio_ofertas
from app.servicios import pedido_sap as servicio_pedido_sap
from app.servicios import peticion_datos as servicio_peticion_datos
from tests.test_adjudicacion import adjudicacion, datos, eml, url  # noqa: F401
from tests.test_admin import CLAVE, configurado  # noqa: F401

pytestmark = pytest.mark.usefixtures("limpiar")


@pytest.fixture
def repartible(app, cliente, datos):  # noqa: F811
    base = url(datos, "")
    cliente.patch(
        f"{base}/ofertas/{datos['sin_lineas']}",
        json={
            "lineas": [{"descripcion": "Útil Y", "cantidad": "1", "precio_unitario": "30"}],
            "revisada": True,
        },
    )
    zeta = cliente.post(
        f"{base}/ofertas",
        data={"correo": (io.BytesIO(eml("ofertas@zeta.test")), "z.eml")},
        content_type="multipart/form-data",
    ).json
    cliente.patch(
        f"{base}/ofertas/{zeta['id']}",
        json={
            "importe_sin_iva": "99",
            "fecha_entrega_estimada": "2026-12-01",
            "lineas": [{"descripcion": "Útil X", "cantidad": "1", "precio_unitario": "99"}],
            "revisada": True,
        },
    )
    datos["zeta_oferta"] = zeta["id"]
    for clave in ("oferta", "sin_lineas"):
        oferta = next(o for o in cliente.get(f"{base}/ofertas").json if o["id"] == datos[clave])
        datos[f"lineas_{clave}"] = [li["id"] for li in oferta["lineas"]]
    return datos


def repartir(cliente, datos, partes):  # noqa: F811
    return cliente.post(
        url(datos, "/reparto"),
        json={
            "peticionario_id": datos["ana"],
            "partes": [{"oferta_id": o, "linea_ids": lineas} for o, lineas in partes],
        },
    )


def reparto_normal(cliente, datos):  # noqa: F811
    return repartir(
        cliente,
        datos,
        [
            (datos["oferta"], datos["lineas_oferta"]),
            (datos["sin_lineas"], datos["lineas_sin_lineas"]),
        ],
    )


def oferta_de(cliente, parte):
    [oferta] = cliente.get(f"/api/necesidades/{parte['id']}/ofertas").json
    return oferta


def test_repartir_crea_una_hija_por_proveedor(cliente, repartible):
    respuesta = reparto_normal(cliente, repartible)
    assert respuesta.status_code == 200, respuesta.json
    original = respuesta.json
    assert original["estado"] == "repartida"
    codigo = original["codigo"]
    assert [(p["codigo"], p["proveedor"], p["estado"]) for p in original["partes"]] == [
        (f"{codigo}-A", "FICMEC", "en_evaluacion"),
        (f"{codigo}-B", "Acme", "en_evaluacion"),
    ]
    # Acme: 40 EUR de importe, pero su línea suma 30.
    aviso = reparto.AVISO_IMPORTE.format(proveedor="Acme")
    assert original["avisos"] == [aviso]
    # El aviso se queda en la parte (al recargar) hasta que se corrige su importe.
    parte_acme = original["partes"][1]
    acme = oferta_de(cliente, parte_acme)
    assert aviso in acme["avisos"]
    assert acme["importe_sin_iva"] == "30.00"
    ruta_acme = f"/api/necesidades/{parte_acme['id']}/ofertas/{acme['id']}"
    corregida = cliente.patch(ruta_acme, json={"importe_sin_iva": "38", "revisada": True}).json
    assert aviso not in corregida["avisos"]
    hija = cliente.get(f"/api/necesidades/{original['partes'][0]['id']}").json
    assert hija["origen"]["codigo"] == codigo
    assert (hija["titulo"], hija["proyecto"]) == ("Rodamientos", "Línea 3")
    assert len(hija["proveedores_solicitados"]) == 3
    ficmec = oferta_de(cliente, hija)
    assert ficmec["revisada"] is True
    assert ficmec["importe_sin_iva"] == "51.25"
    assert [li["descripcion"] for li in ficmec["lineas"]] == ["Rodamiento 6204-2RS inox", "Montaje"]
    # La más tardía de sus líneas: el Rodamiento, sin fecha, cuenta con la de su oferta (15/11);
    # el Montaje, el 20/11.
    assert ficmec["fecha_entrega_estimada"] == "2026-11-20"
    acme = oferta_de(cliente, original["partes"][1])
    assert acme["importe_sin_iva"] == "38.00"
    assert acme["fecha_entrega_estimada"] == "2026-11-30"


def test_una_parte_sin_fechas_propias_lleva_la_de_su_oferta(cliente, repartible):
    respuesta = repartir(
        cliente,
        repartible,
        [
            (repartible["oferta"], repartible["lineas_oferta"][:1]),
            (repartible["sin_lineas"], repartible["lineas_sin_lineas"]),
        ],
    )
    ficmec = oferta_de(cliente, respuesta.json["partes"][0])
    assert [li["descripcion"] for li in ficmec["lineas"]] == ["Rodamiento 6204-2RS inox"]
    assert ficmec["fecha_entrega_estimada"] == "2026-11-15"
    assert ficmec["importe_sin_iva"] == "51.25"


def test_cada_hija_se_adjudica_como_siempre(cliente, repartible):
    parte = reparto_normal(cliente, repartible).json["partes"][1]
    hija = {**repartible, "necesidad": parte["id"], "oferta": oferta_de(cliente, parte)["id"]}
    borrador = cliente.post(url(hija, "/adjudicacion/borrador"), json={"oferta_id": hija["oferta"]})
    assert borrador.status_code == 200, borrador.json
    # La tabla para SAP, solo con su línea. El correo al proveedor, con el código de la original:
    # la letra de la parte es interna.
    assert [f["short_text"] for f in borrador.json["tabla_sap"]] == ["Útil Y"]
    original = parte["codigo"][:-2]
    correo = borrador.json["correo"]
    assert correo["asunto"].startswith(f"{original} | ")
    assert f"«{original} Rodamientos»" in correo["cuerpo"]
    assert parte["codigo"] not in correo["asunto"] + correo["cuerpo"]
    respuesta = cliente.post(url(hija, "/adjudicacion"), json=adjudicacion(hija))
    assert respuesta.status_code == 200, respuesta.json
    assert respuesta.json["estado"] == "pendiente_solicitud_sap"


def test_la_ia_sabe_que_adjudica_una_parte_de_un_reparto(cliente, repartible, monkeypatch):
    """Antes, en una parte, la IA recibía «(es la única oferta
    revisada)» y la descripción entera de la original, y escribía que la elegida era la única y que
    no incluía lo que iba en la otra parte. Ahora recibe las demás partes y las ofertas de la
    original, para comparar las líneas de esta parte con las mismas piezas en las demás."""
    recibido = []

    def redactar(_config, contexto, ingles=False):
        recibido.append(contexto)
        return {"descripcion": "Útil Y.", "introduccion": "Útil Y:", "avisos": []}

    monkeypatch.setattr(servicio_adjudicacion.ia, "redactar_adjudicacion", redactar)
    parte = reparto_normal(cliente, repartible).json["partes"][1]
    hija = {**repartible, "necesidad": parte["id"], "oferta": oferta_de(cliente, parte)["id"]}
    borrador = cliente.post(url(hija, "/adjudicacion/borrador"), json={"oferta_id": hija["oferta"]})
    assert borrador.status_code == 200, borrador.json
    [contexto] = recibido
    assert "única oferta revisada" not in contexto
    assert "no hay otras ofertas revisadas" not in contexto
    assert "Esta necesidad es una parte de un reparto" in contexto
    # Lo que se pide a los demás proveedores del reparto.
    assert "- FICMEC: 2,5 × Rodamiento 6204-2RS inox, 1 × Montaje" in contexto
    # Las ofertas de la original, también la de Zeta, que se quedó sin parte, para comparar.
    assert contexto.count("Proveedor: ") == 4  # la elegida y las tres de la original
    assert "Útil X: 1 × 99" in contexto
    # El importe de la parte no se compara con el de ofertas enteras: no hay aviso de precio.
    assert borrador.json["avisos"] == []


def test_sin_ia_la_descripcion_de_una_parte_no_dice_proveedor_unico(cliente, repartible):
    """Sin la IA se proponía «Proveedor único consultado» en cada parte."""
    parte = reparto_normal(cliente, repartible).json["partes"][0]
    hija = {**repartible, "necesidad": parte["id"], "oferta": oferta_de(cliente, parte)["id"]}
    borrador = cliente.post(url(hija, "/adjudicacion/borrador"), json={"oferta_id": hija["oferta"]})
    assert borrador.status_code == 200, borrador.json
    descripcion = borrador.json["descripcion_inversion"].splitlines()
    assert not any("único" in linea for linea in descripcion)
    assert descripcion[-3:] == [
        "Necesidad repartida entre varios proveedores.",
        "Proveedor seleccionado para esta parte: FICMEC "
        "(2,5 × Rodamiento 6204-2RS inox, 1 × Montaje).",
        "El resto se pide a: Acme (1 × Útil Y).",
    ]
    assert servicio_adjudicacion.AVISO_MOTIVO in borrador.json["avisos"]


def test_el_pedido_al_proveedor_lleva_el_codigo_de_la_original():
    """Los proveedores no deben saber que se ha repartido."""
    original = SimpleNamespace(codigo="2026113002", origen=None)
    parte = SimpleNamespace(
        codigo="2026113002-B",
        origen=original,
        titulo="Rodamientos",
        proyecto="Línea 3",
        fecha_entrega_prevista=date(2026, 12, 28),
        peticionario=SimpleNamespace(nombre_completo="Ana Prueba"),
    )
    assert servicio_necesidades.asunto_correos(parte) == "2026113002 | Línea 3 | Rodamientos"
    for ingles in (False, True):
        texto = servicio_pedido_sap.cuerpo(parte, "OF-1", "4500001", ingles=ingles)
        assert "2026113002 Rodamientos" in texto
        assert "-B" not in texto


def _cerrar(app, partes, estados, dias=None):
    """Cierra las partes con su cambio de estado (el día `dias[i]`, o el 1/12/2026)."""
    dias = dias or [datetime(2026, 12, 1, 9, tzinfo=UTC)] * len(partes)
    with app.extensions["remate.sesiones"]() as sesion:
        for parte, estado, dia in zip(partes, estados, dias, strict=True):
            hija = sesion.get(Necesidad, parte["id"])
            hija.historial.append(
                CambioEstado(
                    estado_anterior=hija.estado,
                    estado_nuevo=estado,
                    peticionario_id=hija.peticionario_id,
                    cambiado_en=dia,
                )
            )
            hija.estado = estado
            if estado == "entregado":
                hija.fecha_entrega_real = dia.date()
        sesion.commit()


def test_la_original_cerrada_esta_cerrada_desde_que_se_cierra_la_ultima_parte(
    app, cliente, repartible
):
    """Antes, «Entregado y repartido desde…» daba el día del reparto."""
    original = reparto_normal(cliente, repartible).json
    ultima = datetime(2027, 1, 10, 9, tzinfo=UTC)
    _cerrar(
        app,
        original["partes"],
        ["entregado", "cancelada"],
        [datetime(2026, 12, 20, 9, tzinfo=UTC), ultima],
    )
    [fila] = [n for n in cliente.get("/api/necesidades").json if n["id"] == original["id"]]
    assert datetime.fromisoformat(fila["estado_desde"]) == ultima
    detalle = cliente.get(f"/api/necesidades/{original['id']}").json
    assert datetime.fromisoformat(detalle["estado_desde"]) == ultima


def test_los_proveedores_de_las_partes_canceladas_no_cuentan(app, cliente, repartible):
    """A un proveedor cuya parte se canceló no se le compró nada."""
    original = reparto_normal(cliente, repartible).json
    _cerrar(app, original["partes"], ["entregado", "cancelada"])
    [fila] = [n for n in cliente.get("/api/necesidades").json if n["id"] == original["id"]]
    assert [p["nombre"] for p in fila["proveedores_reparto"]] == ["FICMEC"]
    _cerrar(app, original["partes"][:1], ["cancelada"])
    [fila] = [n for n in cliente.get("/api/necesidades").json if n["id"] == original["id"]]
    assert fila["proveedores_reparto"] == []


def test_el_panel_no_hace_una_consulta_por_cada_parte(app, cliente, repartible):
    """Antes, el panel hacía 2 consultas por cada parte (N+1)."""

    def consultas_del_panel():
        contadas = []

        def contar(conexion, cursor, sentencia, parametros, contexto, muchos):
            if sentencia.lstrip().upper().startswith("SELECT"):
                contadas.append(sentencia)

        motor = app.extensions["remate.motor"]
        event.listen(motor, "before_cursor_execute", contar)
        try:
            assert cliente.get("/api/necesidades").status_code == 200
        finally:
            event.remove(motor, "before_cursor_execute", contar)
        return len(contadas)

    original = reparto_normal(cliente, repartible).json
    con_un_reparto = consultas_del_panel()
    # Otras dos partes, de otra repartida inventada: el número de consultas no cambia.
    with app.extensions["remate.sesiones"]() as sesion:
        madre = sesion.get(Necesidad, original["id"])
        otra = Necesidad(
            codigo="2026113099",
            titulo="Otra",
            proyecto="P",
            descripcion="D",
            estado="repartida",
            peticionario_id=madre.peticionario_id,
        )
        sesion.add(otra)
        for letra, parte in zip("AB", original["partes"], strict=True):
            oferta = sesion.get(Oferta, oferta_de(cliente, parte)["id"])
            hija = Necesidad(
                codigo=f"2026113099-{letra}",
                titulo="Otra",
                proyecto="P",
                descripcion="D",
                estado="en_evaluacion",
                peticionario_id=madre.peticionario_id,
                origen=otra,
            )
            sesion.add(hija)
            sesion.flush()
            sesion.add(
                Oferta(
                    necesidad_id=hija.id,
                    proveedor_id=oferta.proveedor_id,
                    estado_oferta="vigente",
                    revisada=True,
                )
            )
        sesion.commit()
    assert consultas_del_panel() == con_un_reparto


def test_una_parte_propone_el_numero_de_oferta_de_los_archivos_de_la_original(
    app, cliente, repartible
):
    """Los archivos de la oferta se quedan en la original (no se copian), y
    la parte no encontraba el número de oferta en su nombre para el pedido SAP."""
    with app.extensions["remate.sesiones"]() as sesion:
        oferta = sesion.get(Oferta, repartible["sin_lineas"])
        oferta.numero_oferta = None
        oferta.archivos.append(
            Adjunto(
                necesidad_id=oferta.necesidad_id,
                tipo="adjunto_oferta",
                formato="pdf",
                nombre_archivo="Oferta IND-5521.pdf",
                ruta="no/existe.pdf",
                tipo_mime="application/pdf",
                tamano=1,
            )
        )
        sesion.commit()
    parte = reparto_normal(cliente, repartible).json["partes"][1]
    hija = {**repartible, "necesidad": parte["id"], "oferta": oferta_de(cliente, parte)["id"]}
    assert cliente.post(url(hija, "/adjudicacion"), json=adjudicacion(hija)).status_code == 200
    respuesta = cliente.post(
        url(hija, "/pedido-en-sap"),
        json={"peticionario_id": hija["ana"], "fecha_entrega_prevista": "2027-01-20"},
    )
    assert respuesta.status_code == 200, respuesta.json
    propuesta = cliente.get(url(hija, "/pedido-sap/propuesta")).json
    assert (propuesta["numero_oferta"], propuesta["origen_numero_oferta"]) == (
        "IND-5521",
        "archivo",
    )


@pytest.mark.parametrize(
    ("resumen", "habla"),
    [
        # Piezas y nombres que no son del reparto.
        ("- 4 × Split pin DIN 94 4x30", False),
        ("- 1 × Gastos de reparto", False),
        ("Suministro de Würth España.", False),
        ("Piezas para Acmeplus.", False),
        # Lo que sí lo es.
        ("El resto se ha repartido a otro proveedor.", True),
        ("The order was split between suppliers.", True),
        ("El eje lo hace Acme.", True),
        ("Junto con ACME.", True),
    ],
)
def test_que_resumen_habla_del_reparto(resumen, habla):
    lineas = ["Split pin DIN 94 4x30", "Gastos de reparto"]
    otros = ["Acme", "Würth"]
    assert servicio_adjudicacion.habla_del_reparto(resumen, lineas, otros, "Würth España") is habla


def test_sin_codigo_quita_tambien_el_de_otra_parte():
    """Antes quedaba «-B» del código de otra parte."""
    assert servicio_adjudicacion.sin_codigo("Ver también 2026112701-B.", "2026112701") == (
        "Ver también."
    )


def test_la_peticion_de_datos_de_una_parte_lleva_el_codigo_de_la_original():
    original = SimpleNamespace(codigo="2026113002", origen=None)
    parte = SimpleNamespace(
        codigo="2026113002-A",
        origen=original,
        titulo="Rodamientos",
        peticionario=SimpleNamespace(nombre_completo="Ana Prueba"),
    )
    oferta = SimpleNamespace(necesidad=parte, numero_oferta="OF-1")
    for ingles in (False, True):
        texto = servicio_peticion_datos.componer_cuerpo(oferta, "- Plazo", ingles=ingles)
        assert "2026113002 " in texto
        assert "-A" not in texto


def test_si_la_ia_habla_del_reparto_al_proveedor_se_pone_la_lista(cliente, repartible, monkeypatch):
    """Antes, la regla de no mencionar el reparto solo estaba en las instrucciones
    de la IA; el resumen va al proveedor y nada lo comprobaba."""

    def redactar(_config, contexto, ingles=False):
        return {
            "descripcion": "Útil Y.",
            "introduccion": "Útil Y (el resto se ha adjudicado a FICMEC):",
            "avisos": [],
        }

    monkeypatch.setattr(servicio_adjudicacion.ia, "redactar_adjudicacion", redactar)
    parte = reparto_normal(cliente, repartible).json["partes"][1]
    hija = {**repartible, "necesidad": parte["id"], "oferta": oferta_de(cliente, parte)["id"]}
    borrador = cliente.post(url(hija, "/adjudicacion/borrador"), json={"oferta_id": hija["oferta"]})
    cuerpo = borrador.json["correo"]["cuerpo"]
    assert "FICMEC" not in cuerpo
    assert f"{servicio_adjudicacion.INTRODUCCION_FIJA}\n- 1 × Útil Y" in cuerpo
    assert servicio_adjudicacion.AVISO_RESUMEN_REPARTO in borrador.json["avisos"]


def test_con_todas_las_partes_cerradas_solo_se_ve_la_original(app, cliente, repartible):
    """Al cerrarse todas las partes, el panel muestra una sola necesidad,
    la original, «Entregado y repartido», con el reparto dentro; las partes no se borran."""
    original = reparto_normal(cliente, repartible).json
    codigo = original["codigo"]
    del_panel = {n["codigo"]: n for n in cliente.get("/api/necesidades").json}
    # Con alguna parte abierta se ven todas, y la original sigue «Repartida».
    assert {codigo, f"{codigo}-A", f"{codigo}-B"} <= set(del_panel)
    assert del_panel[codigo]["estado_texto"] == "Repartida"
    assert del_panel[codigo]["reparto_cerrado"] is None
    # Para buscar y filtrar la original por sus partes en el panel.
    assert del_panel[codigo]["codigos_partes"] == [f"{codigo}-A", f"{codigo}-B"]
    assert [p["nombre"] for p in del_panel[codigo]["proveedores_reparto"]] == ["FICMEC", "Acme"]

    _cerrar(app, original["partes"], ["entregado", "cancelada"])
    del_panel = {n["codigo"]: n for n in cliente.get("/api/necesidades").json}
    assert codigo in del_panel
    assert f"{codigo}-A" not in del_panel
    assert f"{codigo}-B" not in del_panel
    assert del_panel[codigo]["estado"] == "repartida"
    assert del_panel[codigo]["estado_texto"] == "Entregado y repartido"
    assert del_panel[codigo]["reparto_cerrado"] == "entregado"
    # Las partes siguen ahí, y desde una parte la original se ve cerrada.
    parte = cliente.get(f"/api/necesidades/{original['partes'][0]['id']}").json
    assert parte["origen"]["estado_texto"] == "Entregado y repartido"
    # El detalle de la original cuenta cómo se repartió.
    detalle = cliente.get(f"/api/necesidades/{original['id']}").json
    assert detalle["estado_texto"] == "Entregado y repartido"
    ficmec, acme = detalle["partes"]
    assert ficmec["codigo"] == f"{codigo}-A"
    assert ficmec["proveedor"] == "FICMEC"
    assert ficmec["estado_texto"] == "Entregado"
    assert ficmec["lineas"] == [
        {"descripcion": "Rodamiento 6204-2RS inox", "cantidad": "2.5"},
        {"descripcion": "Montaje", "cantidad": "1"},
    ]
    assert (ficmec["importe_sin_iva"], ficmec["moneda"]) == ("51.25", "EUR")
    assert ficmec["fecha_entrega_real"] == "2026-12-01"
    assert ficmec["numero_pedido_sap"] is None
    assert acme["estado_texto"] == "Cancelada"
    assert acme["fecha_entrega_real"] is None


def test_con_todas_las_partes_canceladas_la_original_se_ve_cancelada(app, cliente, repartible):
    original = reparto_normal(cliente, repartible).json
    _cerrar(app, original["partes"], ["cancelada", "cancelada"])
    [fila] = [n for n in cliente.get("/api/necesidades").json if n["id"] == original["id"]]
    assert (fila["reparto_cerrado"], fila["estado_texto"]) == ("cancelada", "Cancelada y repartida")


@pytest.mark.parametrize(
    ("partes", "mensaje"),
    [
        (lambda d: [(d["oferta"], d["lineas_oferta"])], "al menos dos proveedores"),
        (lambda d: [(d["oferta"], []), (d["sin_lineas"], d["lineas_sin_lineas"])], "al menos una"),
        (
            lambda d: [(d["oferta"], d["lineas_sin_lineas"]), (d["sin_lineas"], [])],
            "no es de su oferta",
        ),
        (
            lambda d: [(d["oferta"], d["lineas_oferta"]), (d["oferta"], d["lineas_oferta"])],
            "una vez",
        ),
        (lambda d: [(999999, [1]), (d["oferta"], d["lineas_oferta"])], "no es de esta necesidad"),
    ],
)
def test_lo_que_no_se_puede_repartir(cliente, repartible, partes, mensaje):
    respuesta = repartir(cliente, repartible, partes(repartible))
    assert respuesta.status_code == 400
    assert mensaje in respuesta.json["mensaje"]
    assert cliente.get(url(repartible, "")).json["estado"] == "en_evaluacion"


def test_con_una_oferta_sin_revisar_no_se_reparte(cliente, repartible):
    cliente.patch(
        url(repartible, f"/ofertas/{repartible['zeta_oferta']}"), json={"revisada": False}
    )
    respuesta = reparto_normal(cliente, repartible)
    assert respuesta.status_code == 400
    assert "Falta: Zeta" in respuesta.json["mensaje"]


def test_en_una_hija_no_se_suben_ni_se_releen_ofertas(cliente, repartible):
    parte = reparto_normal(cliente, repartible).json["partes"][0]
    hija = {**repartible, "necesidad": parte["id"]}
    oferta = oferta_de(cliente, parte)
    subida = cliente.post(
        url(hija, "/ofertas"),
        data={"correo": (io.BytesIO(eml("ofertas@ficmec.test")), "o.eml")},
        content_type="multipart/form-data",
    )
    assert subida.status_code == 409
    assert "parte de una repartida" in subida.json["mensaje"]
    assert cliente.post(url(hija, f"/ofertas/{oferta['id']}/analisis")).status_code in (
        404,
        405,
        409,
    )
    assert cliente.delete(url(hija, f"/ofertas/{oferta['id']}")).status_code == 409
    # Corregirla sí: por ejemplo, el importe.
    corregida = cliente.patch(
        url(hija, f"/ofertas/{oferta['id']}"), json={"importe_sin_iva": "60", "revisada": True}
    )
    assert corregida.status_code == 200
    assert reparto_normal(cliente, hija).status_code == 400


def test_el_codigo_siguiente_del_dia_no_cuenta_las_hijas(cliente, repartible):
    codigo = reparto_normal(cliente, repartible).json["codigo"]
    nueva = cliente.post(
        "/api/necesidades",
        data={
            "titulo": "Otra",
            "proyecto": "L1",
            "peticionario_id": str(repartible["ana"]),
            "descripcion": "d",
        },
        content_type="multipart/form-data",
    )
    assert nueva.status_code == 201, nueva.json
    assert nueva.json["codigo"] == f"{codigo[:8]}{int(codigo[8:]) + 1:02d}"


def test_correo_de_no_seleccion_solo_a_quien_no_tiene_parte(cliente, repartible, monkeypatch):
    from app.servicios import no_seleccion

    monkeypatch.setattr(
        no_seleccion.ia,
        "redactar_no_seleccion",
        lambda *_a, **_k: pytest.fail("Sin motivos no se llama a la IA"),
    )
    reparto_normal(cliente, repartible)
    ruta = url(repartible, "/ofertas/{}/no-seleccion/borrador")
    zeta = cliente.post(ruta.format(repartible["zeta_oferta"]))
    assert zeta.status_code == 200, zeta.json
    assert zeta.json["motivos"] == []
    assert no_seleccion.AVISO_REPARTIDA in zeta.json["avisos"]
    acme = cliente.post(ruta.format(repartible["sin_lineas"]))
    assert acme.status_code == 400
    assert "tiene una parte" in acme.json["mensaje"]


def test_una_repartida_no_se_cancela(cliente, repartible):
    reparto_normal(cliente, repartible)
    respuesta = cliente.post(
        url(repartible, "/cancelar"), json={"peticionario_id": repartible["ana"], "motivo": "x"}
    )
    assert respuesta.status_code == 409


def test_modo_admin_deshace_el_reparto_mientras_no_se_adjudique(app, cliente, repartible):
    original = reparto_normal(cliente, repartible).json
    assert cliente.post("/api/admin/sesion", json={"clave": CLAVE}).status_code == 200
    ruta = f"/api/admin/necesidades/{repartible['necesidad']}"
    # Borrarla no, que sus partes usan sus archivos.
    assert cliente.post(f"{ruta}/borrado", json={"codigo": original["codigo"]}).status_code == 400
    respuesta = cliente.post(f"{ruta}/deshacer", json={"estado": "repartida"})
    assert respuesta.status_code == 200, respuesta.json
    assert respuesta.json["estado"] == "en_evaluacion"
    with app.extensions["remate.sesiones"]() as sesion:
        assert all(sesion.get(Necesidad, p["id"]) is None for p in original["partes"])
    # Se puede volver a repartir, con letras nuevas: con las de antes pudo enviarse ya algún
    # correo (ADR 0015).
    otra = reparto_normal(cliente, repartible).json
    codigo = original["codigo"]
    assert [p["codigo"] for p in otra["partes"]] == [f"{codigo}-C", f"{codigo}-D"]


def test_modo_admin_no_deshace_si_una_parte_esta_adjudicada(cliente, repartible):
    parte = reparto_normal(cliente, repartible).json["partes"][1]
    hija = {**repartible, "necesidad": parte["id"], "oferta": oferta_de(cliente, parte)["id"]}
    assert cliente.post(url(hija, "/adjudicacion"), json=adjudicacion(hija)).status_code == 200
    assert cliente.post("/api/admin/sesion", json={"clave": CLAVE}).status_code == 200
    respuesta = cliente.post(
        f"/api/admin/necesidades/{repartible['necesidad']}/deshacer", json={"estado": "repartida"}
    )
    assert respuesta.status_code == 400
    assert "está en «Pendiente solicitud SAP»" in respuesta.json["mensaje"]
    # Y dice cómo volver atrás en esa parte.
    assert f"busca su código ({parte['codigo']})" in respuesta.json["mensaje"]


def _cierre(estado, dia):
    return SimpleNamespace(
        estado_nuevo=estado,
        cambiado_en=SimpleNamespace(astimezone=lambda _z: SimpleNamespace(date=lambda: dia)),
    )


def test_una_repartida_caduca_cuando_se_cierran_todas_sus_partes():
    """Sus archivos los usan sus partes: no caducan mientras quede alguna abierta (ADR 0014)."""
    entregada = SimpleNamespace(
        estado="entregado", historial=[_cierre("entregado", date(2026, 12, 1))]
    )
    abierta = SimpleNamespace(estado="pendiente_entrega", historial=[])
    repartida = SimpleNamespace(estado="repartida", partes=[entregada, abierta], historial=[])
    assert caducidad.cerrada_el(repartida) is None
    cancelada = SimpleNamespace(
        estado="cancelada", historial=[_cierre("cancelada", date(2027, 1, 5))]
    )
    repartida.partes = [entregada, cancelada]
    assert caducidad.cerrada_el(repartida) == date(2027, 1, 5)


def test_deshacer_con_el_peticionario_dado_de_baja(app, cliente, repartible):
    """Antes daba 500 por los `cambios_peticionario` de la hija; y la original
    volvía a «En evaluación» a nombre de alguien dado de baja."""
    original = reparto_normal(cliente, repartible).json
    with app.extensions["remate.sesiones"]() as sesion:
        luis = Peticionario(nombre_completo="Luis Prueba", email="luis@ejemplo.test")
        sesion.add(luis)
        sesion.commit()
        luis_id = luis.id
    cliente.patch(f"/api/peticionarios/{repartible['ana']}", json={"activo": False})
    baja = cliente.post(
        f"/api/peticionarios/{repartible['ana']}/baja",
        json={"reasignar_a": luis_id, "motivo": "Baja"},
    )
    assert baja.status_code == 204, baja.json
    assert cliente.post("/api/admin/sesion", json={"clave": CLAVE}).status_code == 200
    ruta = f"/api/admin/necesidades/{repartible['necesidad']}/deshacer"
    # La original no se reasignó en la baja (no estaba en curso): al volver a abrirse, se pide a
    # quién pasa.
    sin_elegir = cliente.post(ruta, json={"estado": "repartida"})
    assert sin_elegir.status_code == 400
    assert sin_elegir.json["detalles"] == {"campo": "reasignar_a"}
    assert "está dado de baja" in sin_elegir.json["mensaje"]
    respuesta = cliente.post(ruta, json={"estado": "repartida", "reasignar_a": luis_id})
    assert respuesta.status_code == 200, respuesta.json
    assert respuesta.json["peticionario"]["id"] == luis_id
    assert respuesta.json["cambios_peticionario"][-1]["peticionario_nuevo"]["id"] == luis_id
    with app.extensions["remate.sesiones"]() as sesion:
        assert all(sesion.get(Necesidad, p["id"]) is None for p in original["partes"])


def test_el_importe_de_la_parte_redondea_como_el_resto(cliente, repartible):
    """Una unidad a 10,125 es 10,13 en ReMate, no 10,12, y no es un aviso falso."""
    base = url(repartible, f"/ofertas/{repartible['sin_lineas']}")
    cliente.patch(
        base,
        json={
            "importe_sin_iva": "10.13",
            "lineas": [{"descripcion": "Útil Y", "cantidad": "1", "precio_unitario": "10.125"}],
            "revisada": True,
        },
    )
    oferta = next(
        o
        for o in cliente.get(url(repartible, "/ofertas")).json
        if o["id"] == repartible["sin_lineas"]
    )
    respuesta = repartir(
        cliente,
        repartible,
        [
            (repartible["oferta"], repartible["lineas_oferta"]),
            (repartible["sin_lineas"], [li["id"] for li in oferta["lineas"]]),
        ],
    ).json
    assert respuesta["avisos"] == []
    assert oferta_de(cliente, respuesta["partes"][1])["importe_sin_iva"] == "10.13"


def test_un_importe_que_no_cabe_es_un_400(cliente, repartible):
    base = url(repartible, f"/ofertas/{repartible['sin_lineas']}")
    cliente.patch(
        base,
        json={
            "lineas": [
                {"descripcion": "Útil Y", "cantidad": "1000000", "precio_unitario": "1000000"}
            ],
            "revisada": True,
        },
    )
    oferta = next(
        o
        for o in cliente.get(url(repartible, "/ofertas")).json
        if o["id"] == repartible["sin_lineas"]
    )
    respuesta = repartir(
        cliente,
        repartible,
        [
            (repartible["oferta"], repartible["lineas_oferta"]),
            (repartible["sin_lineas"], [li["id"] for li in oferta["lineas"]]),
        ],
    )
    assert respuesta.status_code == 400
    assert "demasiado alto" in respuesta.json["mensaje"]


def test_una_repartida_sin_partes_caduca_desde_el_reparto():
    """Antes, si se borraban todas sus partes, sus archivos no caducaban nunca."""
    repartida = SimpleNamespace(
        estado="repartida", partes=[], historial=[_cierre("repartida", date(2026, 11, 27))]
    )
    assert caducidad.cerrada_el(repartida) == date(2026, 11, 27)


# --- Entrega de cada parte -----------------------------------------------------------------
# Correo del 2/11/2026; pedido el 25/11/2026.

CORREO = datetime(2026, 11, 2, 9, tzinfo=UTC)
PEDIDO = date(2026, 11, 25)


def _oferta(fecha, plazo, lineas):
    oferta = Oferta(
        fecha_correo=CORREO,
        plazo_entrega_texto=plazo,
        fecha_entrega_estimada=fecha,
        importe_sin_iva=None,
        lineas=[
            LineaOferta(
                orden=i,
                descripcion=f"L{i}",
                cantidad=Decimal(1),
                precio_unitario=Decimal(1),
                fecha_entrega=f,
                plazo_entrega_texto=p,
            )
            for i, (f, p) in enumerate(lineas, start=1)
        ],
    )
    oferta.proveedor = SimpleNamespace(nombre="FICMEC")
    return oferta


def _entrega(oferta):
    return servicio_adjudicacion.entrega_si_se_pide(oferta, PEDIDO)


def test_la_parte_conserva_el_plazo_de_la_oferta():
    """Antes, la fecha de la oferta salía de una línea fija y la oferta daba «4 semanas»:
    la parte se quedaba con el 10/12 fijo y no con 4 semanas desde el pedido (23/12)."""
    oferta = _oferta(date(2026, 12, 10), "4 semanas", [(date(2026, 12, 10), None), (None, None)])
    assert _entrega(oferta) == date(2026, 12, 23)
    entera = reparto._copia(oferta, oferta.lineas)
    assert _entrega(entera) == date(2026, 12, 23)
    # Solo la línea sin fecha: «4 semanas» desde el pedido, no la fecha de la otra línea.
    sin_fecha = reparto._copia(oferta, oferta.lineas[1:])
    assert _entrega(sin_fecha) == date(2026, 12, 23)
    assert sin_fecha.plazo_entrega_texto == "4 semanas"
    # Solo la fija: la suya.
    assert _entrega(reparto._copia(oferta, oferta.lineas[:1])) == date(2026, 12, 10)


def test_la_parte_conserva_el_texto_de_la_semana():
    """Antes, con «KW 50», el correo de adjudicación decía una fecha como si la hubiera dado
    el proveedor."""
    viernes = servicio_ofertas.fecha_desde_semana("KW 50", date(2026, 11, 2))
    oferta = _oferta(viernes, "KW 50", [(viernes, "KW 50"), (date(2026, 11, 20), None)])
    copia = reparto._copia(oferta, oferta.lineas)
    assert copia.fecha_entrega_estimada == viernes
    assert copia.plazo_entrega_texto == "KW 50"
    assert servicio_ofertas.fecha_no_dada(copia) is True


def test_en_sap_la_linea_sin_fecha_lleva_la_de_su_oferta():
    """Antes, la línea sin fecha de la parte tomaba la de otra línea (15/01) y no la de su
    oferta (4 semanas desde el pedido)."""
    oferta = _oferta(date(2026, 11, 30), "4 semanas", [(date(2027, 1, 15), None), (None, None)])
    copia = reparto._copia(oferta, oferta.lineas)
    copia.proveedor = oferta.proveedor
    tabla = servicio_adjudicacion.lineas_sap(copia, "Útil", _entrega(copia), PEDIDO)
    assert [f["delivery_date"] for f in tabla] == ["15.01.2027", "23.12.2026"]
    assert _entrega(copia) == date(2027, 1, 15)
