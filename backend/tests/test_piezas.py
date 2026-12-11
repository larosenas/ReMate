"""ADR 0019 — Comparar por pieza las líneas de las ofertas al repartir.

La IA propone qué líneas de ofertas distintas son la misma pieza y el ingeniero lo corrige. La IA
se simula: en `piezas` (servicio) o en `ia._pedir_json` (lo que se le envía y lo que devuelve).
"""

import pytest

from app.integraciones import ia, ia_piezas
from app.servicios import piezas
from tests.test_adjudicacion import datos, url  # noqa: F401
from tests.test_reparto import repartible, reparto_normal  # noqa: F401

pytestmark = pytest.mark.usefixtures("limpiar")

# Las líneas de `repartible`: FICMEC, «Rodamiento 6204-2RS inox» y «Montaje»; Acme, «Útil Y»;
# Zeta, «Útil X».
NOMBRES = {
    "Rodamiento 6204-2RS inox": "Rodamiento 6204-2RS",
    "Montaje": "Montaje",
    "Útil Y": "Útil Y",
    "Útil X": "Útil Y",  # la IA cree que Zeta y Acme ofrecen lo mismo
}


def lineas(cliente, datos):  # noqa: F811
    """{descripción: (oferta_id, línea)} de las ofertas vigentes."""
    return {
        li["descripcion"]: (o["id"], li)
        for o in cliente.get(url(datos, "/ofertas")).json
        for li in o["lineas"]
    }


@pytest.fixture
def ia_simulada(monkeypatch):
    """La IA agrupa con NOMBRES. Guarda lo que recibe cada llamada en `recibido`."""
    recibido = []

    def agrupar(_config, *, titulo, descripcion, existentes, por_agrupar):
        recibido.append({"titulo": titulo, "existentes": existentes, "por_agrupar": por_agrupar})
        return {
            "piezas": {li_id: NOMBRES[texto] for ofe in por_agrupar for li_id, texto, _ in ofe},
            "avisos": [],
        }

    monkeypatch.setattr(piezas.ia_piezas, "agrupar_lineas", agrupar)
    return recibido


def test_la_ia_agrupa_las_lineas_de_ofertas_distintas(cliente, repartible, ia_simulada):  # noqa: F811
    respuesta = cliente.post(url(repartible, "/piezas"))
    assert respuesta.status_code == 200, respuesta.json
    assert respuesta.json["avisos"] == []
    agrupadas = {
        li["descripcion"]: li["pieza"] for o in respuesta.json["ofertas"] for li in o["lineas"]
    }
    assert agrupadas == NOMBRES
    # Se guarda: la lista de ofertas también la trae.
    assert {d: li["pieza"] for d, (_, li) in lineas(cliente, repartible).items()} == NOMBRES
    [llamada] = ia_simulada
    assert llamada["titulo"] == "Rodamientos"
    assert llamada["existentes"] == {}
    assert len(llamada["por_agrupar"]) == 3  # las tres ofertas con líneas, cada una aparte


def test_solo_agrupa_las_lineas_sin_pieza_y_respeta_lo_corregido(cliente, repartible, ia_simulada):  # noqa: F811
    oferta_x, linea_x = lineas(cliente, repartible)["Útil X"]
    corregida = cliente.patch(
        url(repartible, f"/ofertas/{oferta_x}/lineas/{linea_x['id']}"), json={"pieza": "Útil X"}
    )
    assert corregida.status_code == 200, corregida.json
    cliente.post(url(repartible, "/piezas"))
    [llamada] = ia_simulada
    assert llamada["existentes"] == {"Útil X": "Útil X"}
    enviadas = [texto for ofe in llamada["por_agrupar"] for _, texto, _ in ofe]
    assert "Útil X" not in enviadas
    assert lineas(cliente, repartible)["Útil X"][1]["pieza"] == "Útil X"

    # Con todo agrupado, no se vuelve a llamar a la IA (se paga cada llamada).
    otra = cliente.post(url(repartible, "/piezas"))
    assert otra.status_code == 200
    assert len(ia_simulada) == 1


def test_el_nombre_de_una_pieza_existente_se_respeta_aunque_cambien_las_mayusculas(
    cliente,
    repartible,  # noqa: F811
    monkeypatch,
):
    oferta_x, linea_x = lineas(cliente, repartible)["Útil X"]
    cliente.patch(
        url(repartible, f"/ofertas/{oferta_x}/lineas/{linea_x['id']}"), json={"pieza": "Útil X"}
    )

    def agrupar(_config, *, por_agrupar, **_):
        return {
            "piezas": {li_id: "útil x" for ofe in por_agrupar for li_id, _, _ in ofe},
            "avisos": [],
        }

    monkeypatch.setattr(piezas.ia_piezas, "agrupar_lineas", agrupar)
    cliente.post(url(repartible, "/piezas"))
    assert {li["pieza"] for _, li in lineas(cliente, repartible).values()} == {"Útil X"}


def test_las_lineas_que_la_ia_no_devuelve_quedan_sin_agrupar_con_un_aviso(
    cliente,
    repartible,  # noqa: F811
    monkeypatch,
):
    def agrupar(_config, **_):
        return {"piezas": {}, "avisos": ["Comprueba el montaje."]}

    monkeypatch.setattr(piezas.ia_piezas, "agrupar_lineas", agrupar)
    respuesta = cliente.post(url(repartible, "/piezas"))
    assert respuesta.json["avisos"] == [
        "Comprueba el montaje.",
        "La IA no ha agrupado 4 líneas: salen como «Sin agrupar». Ponlas en su pieza con "
        "«Corregir la agrupación».",
    ]
    assert all(li["pieza"] is None for _, li in lineas(cliente, repartible).values())


def test_si_la_ia_falla_las_lineas_quedan_sin_agrupar(cliente, repartible, monkeypatch):  # noqa: F811
    def falla(_config, **_):
        raise ia.ErrorIA("La IA no ha respondido.")

    monkeypatch.setattr(piezas.ia_piezas, "agrupar_lineas", falla)
    respuesta = cliente.post(url(repartible, "/piezas"))
    assert respuesta.status_code == 200
    assert respuesta.json["avisos"] == [piezas.AVISO_SIN_IA]
    assert all(li["pieza"] is None for _, li in lineas(cliente, repartible).values())


def test_con_una_sola_oferta_con_lineas_no_se_llama_a_la_ia(cliente, datos, ia_simulada):  # noqa: F811
    # En `datos`, solo FICMEC tiene líneas: no hay nada que comparar.
    respuesta = cliente.post(url(datos, "/piezas"))
    assert respuesta.status_code == 200
    assert ia_simulada == []


def test_corregir_la_pieza_no_quita_la_revision(cliente, repartible):  # noqa: F811
    oferta_id, linea = lineas(cliente, repartible)["Montaje"]
    ruta = url(repartible, f"/ofertas/{oferta_id}/lineas/{linea['id']}")
    respuesta = cliente.patch(ruta, json={"pieza": "  Montaje   en planta "})
    assert respuesta.status_code == 200, respuesta.json
    assert respuesta.json["revisada"] is True
    assert lineas(cliente, repartible)["Montaje"][1]["pieza"] == "Montaje en planta"

    # Una línea no se deja sin pieza: la IA la volvería a agrupar. Ni
    # con caracteres que PostgreSQL no guarda (darían un 500).
    for mal in ("  ", None, "x" * 201, "Mon\u0000taje", "Montaje \ud83d"):
        respuesta = cliente.patch(ruta, json={"pieza": mal})
        assert respuesta.status_code == 400, mal
        assert respuesta.json["detalles"] == {"campo": "pieza"}
    assert lineas(cliente, repartible)["Montaje"][1]["pieza"] == "Montaje en planta"

    # Solo las mayúsculas de su propia pieza sí se pueden cambiar.
    cliente.patch(ruta, json={"pieza": "MONTAJE en planta"})
    assert lineas(cliente, repartible)["Montaje"][1]["pieza"] == "MONTAJE en planta"


def test_no_se_corrige_la_linea_de_otra_oferta(cliente, repartible):  # noqa: F811
    _, linea = lineas(cliente, repartible)["Montaje"]
    otra = repartible["zeta_oferta"]
    respuesta = cliente.patch(
        url(repartible, f"/ofertas/{otra}/lineas/{linea['id']}"), json={"pieza": "A"}
    )
    assert respuesta.status_code == 404


def test_una_pieza_aparte_no_se_junta_con_la_que_se_llama_igual(cliente, repartible, ia_simulada):  # noqa: F811
    """Antes, «Pieza aparte» enviaba la descripción, y si la pieza ya se llamaba así (lo normal:
    la IA la nombra como una de sus líneas), la línea se quedaba donde estaba."""
    cliente.post(url(repartible, "/piezas"))  # «Útil Y» (Acme) y «Útil X» (Zeta): pieza «Útil Y»
    oferta_id, linea = lineas(cliente, repartible)["Útil Y"]
    ruta = url(repartible, f"/ofertas/{oferta_id}/lineas/{linea['id']}")
    respuesta = cliente.patch(ruta, json={"aparte": True})
    assert respuesta.status_code == 200, respuesta.json
    actuales = lineas(cliente, repartible)
    assert actuales["Útil Y"][1]["pieza"] == "Útil Y (Acme)"
    assert actuales["Útil X"][1]["pieza"] == "Útil Y"
    # Ya sola en su pieza: otra vez «aparte» no cambia nada.
    cliente.patch(ruta, json={"aparte": True})
    assert lineas(cliente, repartible)["Útil Y"][1]["pieza"] == "Útil Y (Acme)"


def test_guardar_la_oferta_conserva_la_pieza_de_las_lineas_que_no_cambian(
    cliente,
    repartible,  # noqa: F811
    ia_simulada,
):
    cliente.post(url(repartible, "/piezas"))
    cliente.patch(
        url(repartible, f"/ofertas/{repartible['oferta']}"),
        json={
            "lineas": [
                {
                    "descripcion": "Rodamiento 6204-2RS inox",
                    "cantidad": "4",
                    "precio_unitario": "19",
                },
                {"descripcion": "Montaje en planta", "cantidad": "1", "precio_unitario": "0"},
            ]
        },
    )
    actuales = lineas(cliente, repartible)
    assert actuales["Rodamiento 6204-2RS inox"][1]["pieza"] == "Rodamiento 6204-2RS"
    # Otra descripción: sin agrupar, hasta que la IA la agrupe al volver a abrir «Repartir».
    assert actuales["Montaje en planta"][1]["pieza"] is None


def test_las_lineas_con_la_misma_descripcion_conservan_cada_una_su_pieza(cliente, repartible):  # noqa: F811
    """Antes, al guardar la oferta, todas tomaban la pieza de la última con esa descripción."""
    base = url(repartible, f"/ofertas/{repartible['oferta']}")
    cuerpo = {
        "lineas": [
            {"descripcion": "Rodamiento", "cantidad": "2", "precio_unitario": "10"},
            {"descripcion": "Rodamiento", "cantidad": "2", "precio_unitario": "12"},
        ]
    }
    a, b = cliente.patch(base, json=cuerpo).json["lineas"]
    cliente.patch(f"{base}/lineas/{a['id']}", json={"pieza": "Rodamiento inox"})
    cliente.patch(f"{base}/lineas/{b['id']}", json={"pieza": "Rodamiento acero"})
    guardada = cliente.patch(base, json={**cuerpo, "numero_oferta": "X-1"}).json
    assert [li["pieza"] for li in guardada["lineas"]] == ["Rodamiento inox", "Rodamiento acero"]


def test_solo_en_evaluacion_y_no_en_una_parte(cliente, repartible, ia_simulada):  # noqa: F811
    original = reparto_normal(cliente, repartible).json
    respuesta = cliente.post(url(repartible, "/piezas"))
    assert respuesta.status_code == 409
    parte = original["partes"][0]
    respuesta = cliente.post(f"/api/necesidades/{parte['id']}/piezas")
    assert respuesta.status_code == 409
    assert ia_simulada == []
    assert cliente.post("/api/necesidades/999999/piezas").status_code == 404


def test_si_la_necesidad_se_reparte_mientras_la_ia_agrupa_no_se_guarda(
    cliente,
    repartible,  # noqa: F811
    monkeypatch,
):
    """Antes, al volver de la IA se escribía sin bloquear ni mirar el estado."""

    def agrupar(_config, *, por_agrupar, **_):
        assert reparto_normal(cliente, repartible).status_code == 200
        return {
            "piezas": {li_id: "P" for ofe in por_agrupar for li_id, _, _ in ofe},
            "avisos": [],
        }

    monkeypatch.setattr(piezas.ia_piezas, "agrupar_lineas", agrupar)
    respuesta = cliente.post(url(repartible, "/piezas"))
    assert respuesta.status_code == 409
    assert respuesta.json["mensaje"] == piezas.AVISO_CAMBIO
    assert all(li["pieza"] is None for _, li in lineas(cliente, repartible).values())


def test_mientras_se_agrupa_no_se_vuelve_a_llamar_a_la_ia(cliente, repartible, ia_simulada):  # noqa: F811
    """Otra pestaña u otra persona: la segunda petición no paga otra llamada."""
    piezas._agrupando.add(repartible["necesidad"])
    try:
        respuesta = cliente.post(url(repartible, "/piezas"))
    finally:
        piezas._agrupando.discard(repartible["necesidad"])
    assert respuesta.status_code == 409
    assert ia_simulada == []


# --- Lo que se envía a la IA y lo que se acepta de su respuesta -------------------------------


def test_a_la_ia_no_se_le_envian_proveedores_ni_precios(monkeypatch):
    enviado = {}

    def pedir(_config, tarea, contenido):
        enviado["contenido"] = contenido
        enviado["formato"] = tarea["formato"]["name"]
        return {
            "lineas": [
                {"id": 1, "pieza": "  Rodamiento   6204 "},
                {"id": 2, "pieza": ""},  # sin nombre: sin agrupar
                {"id": 99, "pieza": "Inventada"},  # no se envió
                "no es una línea",
            ],
            "avisos": ["Comprueba la 2."],
        }

    monkeypatch.setattr(ia, "_pedir_json", pedir)
    resultado = ia_piezas.agrupar_lineas(
        None,
        titulo="Rodamientos",
        descripcion="4 rodamientos.",
        existentes={"Rodamiento 6204": "Rodamiento 6204-2RS inox"},
        por_agrupar=[[(1, "Bearing 6204 2RS", "4")], [(2, "Portes", "1")]],
    )
    assert resultado == {"piezas": {1: "Rodamiento 6204"}, "avisos": ["Comprueba la 2."]}
    assert enviado["formato"] == "piezas"
    assert enviado["contenido"] == (
        "Necesidad: Rodamientos\nDescripción: 4 rodamientos.\n"
        "\nPiezas ya existentes (nombre: una de sus líneas):\n"
        "- Rodamiento 6204: Rodamiento 6204-2RS inox\n"
        "\nLíneas por agrupar:\n"
        "Oferta 1:\n- id 1: Bearing 6204 2RS (cantidad 4)\n"
        "Oferta 2:\n- id 2: Portes (cantidad 1)"
    )


@pytest.mark.parametrize(
    "respuesta",
    [
        {"lineas": 5, "avisos": []},
        {"lineas": [{"id": True, "pieza": "Booleano"}, {"id": 2.0, "pieza": "Decimal"}]},
    ],
)
def test_respuestas_raras_de_la_ia_no_agrupan_nada(monkeypatch, respuesta):
    """Antes, un tipo inesperado daba 500, y `True` o `2.0` se tomaban por los ids 1 y 2."""
    monkeypatch.setattr(ia, "_pedir_json", lambda *_: respuesta)
    resultado = ia_piezas.agrupar_lineas(
        None,
        titulo="T",
        descripcion=None,
        existentes={},
        por_agrupar=[[(1, "A", "1")], [(2, "B", "1")]],
    )
    assert resultado["piezas"] == {}


def test_si_un_id_se_repite_vale_el_primero(monkeypatch):
    respuesta = {"lineas": [{"id": 1, "pieza": "A"}, {"id": 1, "pieza": "B"}], "avisos": []}
    monkeypatch.setattr(ia, "_pedir_json", lambda *_: respuesta)
    resultado = ia_piezas.agrupar_lineas(
        None, titulo="T", descripcion=None, existentes={}, por_agrupar=[[(1, "A", "1")]]
    )
    assert resultado["piezas"] == {1: "A"}
