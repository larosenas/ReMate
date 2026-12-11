"""Condiciones de la oferta en una tabla en lugar de «Otros» (el módulo; las pruebas por la API
están en test_ofertas.py, junto a sus datos de prueba)."""

import typing

import pytest

from app.api.ofertas import EstadoCondicion
from app.servicios import condiciones

CLAVES = [c for c, _ in condiciones.CONDICIONES]


def test_una_oferta_antigua_las_tiene_todas_sin_especificar():
    todas = condiciones.normalizar(None)
    assert list(todas) == CLAVES
    assert all(c == {"estado": "no_especificado", "texto": None} for c in todas.values())


@pytest.mark.parametrize(
    ("entrada", "esperada"),
    [
        (
            {"estado": "especificado", "texto": "  FCA  Barcelona "},
            ("especificado", "FCA Barcelona"),
        ),
        # «Especificado» sin texto no dice nada.
        ({"estado": "especificado", "texto": "  "}, ("no_especificado", None)),
        ({"estado": "incluido", "texto": None}, ("incluido", None)),
        ({"estado": "inventado", "texto": "x"}, ("no_especificado", "x")),
        ({"estado": "no_aplica"}, ("no_aplica", None)),
        ("no es un objeto", ("no_especificado", None)),
        ({"estado": "especificado", "texto": "a" * 600}, ("especificado", "a" * 500)),
    ],
)
def test_normaliza_cada_condicion(entrada, esperada):
    una = condiciones.normalizar({"incoterm": entrada})["incoterm"]
    assert (una["estado"], una["texto"]) == esperada


def test_las_claves_desconocidas_se_ignoran():
    assert list(condiciones.normalizar({"garantia": {"estado": "incluido"}})) == CLAVES


def test_el_resumen_omite_lo_no_especificado():
    texto = condiciones.resumen(
        {
            "incoterm": {"estado": "especificado", "texto": "FCA Barcelona"},
            "utillaje": {"estado": "no_incluido", "texto": "1.200 € aparte"},
            "embalaje": {"estado": "incluido", "texto": None},
        }
    )
    assert texto.splitlines() == [
        "Embalaje: Incluido",
        "Incoterm / condiciones de entrega: FCA Barcelona",
        "Utillaje: No incluido: 1.200 € aparte",
    ]


def test_la_api_admite_los_mismos_estados():
    assert set(typing.get_args(EstadoCondicion)) == set(condiciones.ESTADOS)


# --- ADR 0020: condiciones que detecta la IA, además de las nueve ------------------------------


def test_la_clave_de_una_condicion_nueva_sale_de_su_nombre():
    assert condiciones.clave_de("Garantía") == "garantia"
    assert condiciones.clave_de("  Certificado 3.1 (EN 10204) ") == "certificado_3_1_en_10204"
    assert condiciones.clave_de("GARANTÍA") == condiciones.clave_de("garantia")
    assert condiciones.clave_de("¿?") == ""


def test_una_condicion_nueva_se_guarda_con_su_nombre():
    todas = condiciones.normalizar(
        {"nueva-1": {"nombre": " Garantía ", "estado": "especificado", "texto": "24 meses"}}
    )
    assert todas["garantia"] == {
        "nombre": "Garantía",
        "estado": "especificado",
        "texto": "24 meses",
    }
    assert list(todas)[: len(CLAVES)] == CLAVES


@pytest.mark.parametrize(
    "valor",
    [
        {"estado": "especificado", "texto": "24 meses"},  # sin nombre
        {"nombre": "Garantía", "estado": "no_especificado"},  # no dice nada
        {"nombre": "Garantía", "estado": "especificado", "texto": " "},
        {"nombre": "¿?", "estado": "incluido"},
    ],
)
def test_una_condicion_nueva_que_no_dice_nada_no_se_guarda(valor):
    assert list(condiciones.normalizar({"x": valor})) == CLAVES


def test_una_condicion_nueva_con_el_nombre_de_una_fija_va_a_la_fija():
    todas = condiciones.normalizar({"x": {"nombre": "embalaje", "estado": "incluido"}})
    assert list(todas) == CLAVES
    assert todas["embalaje"]["estado"] == "incluido"
    # Si la fija ya dice algo, manda la fija.
    todas = condiciones.normalizar(
        {
            "embalaje": {"estado": "no_incluido"},
            "x": {"nombre": "Embalaje", "estado": "incluido"},
        }
    )
    assert todas["embalaje"]["estado"] == "no_incluido"


def test_como_mucho_veinte_condiciones_nuevas():
    muchas = {f"n{i}": {"nombre": f"Cond {i:02}", "estado": "incluido"} for i in range(30)}
    assert len(condiciones.normalizar(muchas)) == len(CLAVES) + condiciones.MAXIMO_OTRAS


def test_en_orden_primero_las_fijas_y_despues_las_nuevas_por_nombre():
    lista = condiciones.en_orden(
        {
            "x": {"nombre": "Montaje", "estado": "no_incluido"},
            "y": {"nombre": "certificados", "estado": "incluido"},
        }
    )
    assert [c["clave"] for c in lista] == [*CLAVES, "certificados", "montaje"]
    assert [c["fija"] for c in lista[-3:]] == [True, False, False]
    assert lista[-1]["nombre"] == "Montaje"


def test_el_resumen_lleva_tambien_las_nuevas():
    texto = condiciones.resumen(
        {"x": {"nombre": "Garantía", "estado": "especificado", "texto": "2 años"}}
    )
    assert texto == "Garantía: 2 años"


def test_nombres_de_las_nuevas_en_varias_ofertas():
    assert condiciones.nombres_nuevas(
        [
            {"garantia": {"nombre": "Garantía", "estado": "incluido", "texto": None}},
            {"garantia": {"nombre": "garantía", "estado": "no_incluido", "texto": None}},
            {"montaje": {"nombre": "Montaje", "estado": "incluido", "texto": None}},
            None,
        ]
    ) == ["Garantía", "Montaje"]


def test_las_que_dice_alguna_oferta():
    """Una fila solo si alguna oferta la menciona (sin filas vacías)."""
    ofertas = [
        {"incoterm": {"estado": "especificado", "texto": "FCA"}},
        {"x": {"nombre": "Garantía", "estado": "incluido"}},
        None,
    ]
    assert [c["clave"] for c in condiciones.mencionadas(ofertas)] == ["incoterm", "garantia"]


# --- Condiciones nuevas (ADR 0020): casos límite -----------------------------------------------


@pytest.mark.parametrize(("clave", "nombre"), condiciones.CONDICIONES)
def test_una_nueva_con_el_nombre_visible_de_una_fija_va_a_la_fija(clave, nombre):
    """Antes, «Validez de la oferta» daba la clave `validez_de_la_oferta` y una segunda
    fila con el mismo nombre."""
    todas = condiciones.en_orden({"x": {"nombre": nombre, "estado": "especificado", "texto": "Sí"}})
    assert [c["nombre"] for c in todas].count(nombre) == 1
    assert next(c for c in todas if c["clave"] == clave)["texto"] == "Sí"


@pytest.mark.parametrize("nombre", ["Гарантия", "保修", "Łożysko"])
def test_los_nombres_no_latinos_tienen_clave(nombre):
    """Antes, sin letras latinas la clave quedaba vacía y la condición se perdía."""
    assert condiciones.clave_de(nombre)
    assert condiciones.clave_de(nombre) != condiciones.clave_de("Otro nombre")


def test_un_nombre_sin_letras_ni_numeros_no_tiene_clave():
    assert condiciones.clave_de("€ —") == ""


def test_nombres_largos_que_empiezan_igual_no_se_juntan():
    """Antes, la clave se cortaba a 60 caracteres."""
    base = "Certificados de material y documentación de calidad según EN 10204 tipo "
    assert condiciones.clave_de(base + "3.1") != condiciones.clave_de(base + "2.2")


def test_las_nuevas_se_ordenan_sin_tener_en_cuenta_las_tildes():
    """Antes, el backend ponía «Zona» antes que «Ámbito» y la pantalla, al revés."""
    valor = {
        "a": {"nombre": "Zona", "estado": "incluido"},
        "b": {"nombre": "Ámbito", "estado": "incluido"},
    }
    assert [c["nombre"] for c in condiciones.en_orden(valor) if not c["fija"]] == [
        "Ámbito",
        "Zona",
    ]


@pytest.mark.parametrize(
    ("enviadas", "mensaje"),
    [
        ({"n": {"nombre": "€", "estado": "incluido"}}, "letras o números"),
        ({"n": {"estado": "incluido"}}, "letras o números"),
        (
            {
                "n-0": {"nombre": "Garantía", "estado": "incluido"},
                "n-1": {"nombre": "garantia", "estado": "especificado", "texto": "1 año"},
            },
            "repetida",
        ),
        ({"n": {"nombre": "Validez de la oferta", "estado": "incluido"}}, "ya es una de las"),
        (
            {f"n-{i}": {"nombre": f"Condición {i}", "estado": "incluido"} for i in range(21)},
            "Como mucho 20",
        ),
        ({"n": {"nombre": "Gar\x00antía", "estado": "incluido"}}, "no se pueden guardar"),
        ({"embalaje": {"estado": "especificado", "texto": "Caja\x00"}}, "no se pueden guardar"),
    ],
)
def test_lo_que_no_se_puede_guardar_se_rechaza(enviadas, mensaje):
    """Antes, al corregir una oferta, estas condiciones se perdían sin avisar (o daban
    500 con el carácter nulo). Ahora se dice por qué."""
    from app.servicios.listas import DatosNoValidos

    with pytest.raises(DatosNoValidos, match=mensaje):
        condiciones.validar_enviadas({}, enviadas)


def test_quitar_una_nueva_y_poner_otra_con_el_mismo_nombre_vale():
    """Como lo manda el editor al cambiar el nombre o reordenar."""
    actuales = condiciones.normalizar({"g": {"nombre": "Garantía", "estado": "incluido"}})
    condiciones.validar_enviadas(
        actuales,
        {
            "garantia": {"estado": "no_especificado"},
            "nueva-0": {"nombre": "Garantía", "estado": "especificado", "texto": "2 años"},
        },
    )
