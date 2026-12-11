"""CU-004 — Condiciones de la oferta: una tabla fija en lugar de un texto libre.

Cada oferta dice (o no) lo mismo sobre
nueve condiciones, para poder compararlas en columnas. Cada una tiene un estado y un texto. Se
guardan en `ofertas.condiciones` (JSONB) como {clave: {"estado": …, "texto": …}}; una oferta
sin condiciones las tiene todas «No especificado». `otros` se queda para la
información adicional que no encaja aquí. Estas condiciones no se destacan en la comparativa:
no hay un valor que sea siempre mejor.

Este es el único sitio con la lista: la usan la IA (esquema de la respuesta), la API (en el
orden de aquí, con su nombre) y la adjudicación.

ADR 0020: además de las nueve fijas, la IA puede detectar otras
(garantía, certificados…). Se guardan en el mismo JSON, con su clave sacada del nombre
(`clave_de`: «Garantía» y «garantía» son la misma) y el nombre en el valor
({"nombre", "estado", "texto"}). Solo se guardan si dicen algo. En la comparativa sale una fila
por condición solo si alguna oferta la menciona (`mencionadas`).
"""

import re
import unicodedata

from app.servicios.listas import DatosNoValidos, caracteres_guardables

CONDICIONES = (
    ("embalaje", "Embalaje"),
    ("incoterm", "Incoterm / condiciones de entrega"),
    ("transporte", "Transporte"),
    ("incluye_precio", "Qué incluye el precio"),
    ("validez", "Validez de la oferta"),
    ("materia_prima", "Revisión del precio de materia prima"),
    ("utillaje", "Utillaje"),
    ("tratamientos", "Tratamientos térmicos / recubrimientos"),
    ("condiciones_pedido", "Condiciones de pedido"),
)
ESTADOS = {
    "especificado": "Especificado",
    "incluido": "Incluido",
    "no_incluido": "No incluido",
    "no_aplica": "No aplica",
    "no_especificado": "No especificado",
}
SIN_ESPECIFICAR = "no_especificado"
MAXIMO_TEXTO = 500
# Condiciones nuevas: cuántas como mucho por oferta y el largo de su nombre (ADR 0020).
MAXIMO_OTRAS = 20
MAXIMO_NOMBRE = 100
_FIJAS = dict(CONDICIONES)


def _sin_tildes(texto: str) -> str:
    """En minúsculas y sin tildes ni diéresis, pero sin perder las letras que no son latinas."""
    separadas = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in separadas if not unicodedata.combining(c)).casefold()


def clave_de(nombre: str) -> str:
    """La clave de una condición nueva a partir de su nombre: sin tildes, en minúsculas y con «_»
    entre palabras, para que el mismo nombre escrito distinto vaya a la misma fila. Las letras
    de otros alfabetos se quedan («Гарантия»); sin letras ni números, la clave es vacía."""
    return re.sub(r"[\W_]+", "_", _sin_tildes(nombre)).strip("_")


# Una nueva que se llama como una fija (por su clave o por su nombre, «Validez de la oferta»)
# es esa fija.
_FIJA_POR_CLAVE = {clave: clave for clave in _FIJAS} | {
    clave_de(nombre): clave for clave, nombre in CONDICIONES
}


def _nombre(valor) -> str:
    return " ".join(valor.split())[:MAXIMO_NOMBRE] if isinstance(valor, str) else ""


def _una(valor) -> dict:
    valor = valor if isinstance(valor, dict) else {}
    estado = valor.get("estado")
    estado = estado if estado in ESTADOS else SIN_ESPECIFICAR
    texto = valor.get("texto")
    texto = " ".join(texto.split())[:MAXIMO_TEXTO] if isinstance(texto, str) else ""
    # «Especificado» sin decir qué no dice nada.
    if estado == "especificado" and not texto:
        estado = SIN_ESPECIFICAR
    return {"estado": estado, "texto": texto or None}


def normalizar(valor) -> dict:
    """Las nueve condiciones, con un estado válido y el texto limpio, venga de la IA, de la API o
    de una oferta antigua (None), y detrás las nuevas que dicen algo, con la clave de su nombre
    (ADR 0020). Lo que no se reconoce queda «No especificado»; una nueva sin nombre, fuera."""
    valor = valor if isinstance(valor, dict) else {}
    todas = {clave: _una(valor.get(clave)) for clave, _ in CONDICIONES}
    otras: dict[str, dict] = {}
    for clave_enviada, una in valor.items():
        if clave_enviada in _FIJAS or not isinstance(una, dict):
            continue
        nombre, limpia = _nombre(una.get("nombre")), _una(una)
        clave = clave_de(nombre)
        if not clave or limpia["estado"] == SIN_ESPECIFICAR:
            continue
        if clave in _FIJA_POR_CLAVE:
            # Con el nombre de una fija, va a la fija si esta no dice nada.
            fija = _FIJA_POR_CLAVE[clave]
            if todas[fija]["estado"] == SIN_ESPECIFICAR:
                todas[fija] = limpia
            continue
        if clave in otras or len(otras) < MAXIMO_OTRAS:
            otras[clave] = {"nombre": nombre, **limpia}
    return {**todas, **otras}


def en_orden(valor) -> list[dict]:
    """Para la API y la pantalla: [{clave, nombre, estado, texto, fija}], las nueve en el orden
    de la tabla y después las nuevas por nombre (el JSON de la base de datos no guarda el orden)."""
    todas = normalizar(valor)
    fijas = [{"clave": c, "nombre": nombre, **todas[c], "fija": True} for c, nombre in CONDICIONES]
    otras = sorted(
        ({"clave": c, **v, "fija": False} for c, v in todas.items() if c not in _FIJAS),
        key=lambda c: _sin_tildes(c["nombre"]),
    )
    return fijas + otras


def nombres_nuevas(valores) -> list[str]:
    """Los nombres de las condiciones nuevas de varias ofertas, sin repetir (la primera forma de
    cada uno), para que la IA use el mismo al leer otra oferta (ADR 0020)."""
    nombres: dict[str, str] = {}
    for valor in valores:
        for c in en_orden(valor):
            if not c["fija"]:
                nombres.setdefault(c["clave"], c["nombre"])
    return sorted(nombres.values(), key=_sin_tildes)


def mencionadas(valores) -> list[dict]:
    """[{clave, nombre, fija}] de las condiciones que alguna oferta menciona, en orden: las filas
    de la comparativa, sin filas vacías."""
    filas: dict[str, dict] = {}
    for valor in valores:
        for c in en_orden(valor):
            if c["estado"] != SIN_ESPECIFICAR:
                filas.setdefault(c["clave"], {k: c[k] for k in ("clave", "nombre", "fija")})
    orden = {c: i for i, (c, _) in enumerate(CONDICIONES)}
    return sorted(
        filas.values(),
        key=lambda c: (not c["fija"], orden.get(c["clave"], 0), _sin_tildes(c["nombre"])),
    )


def validar_enviadas(actuales: dict, enviadas: dict) -> None:
    """Al corregir una oferta (PATCH), lo que no se podría guardar se rechaza con su motivo en vez
    de perderse sin avisar. `actuales`: las de la oferta; `enviadas`: las
    que cambian. La IA no pasa por aquí: lo suyo lo arregla `normalizar`."""
    for una in enviadas.values():
        for texto in (una.get("nombre"), una.get("texto")):
            if isinstance(texto, str):
                caracteres_guardables(texto, "condiciones")
    nuevas: dict[str, str] = {}
    for clave_enviada, una in enviadas.items():
        if clave_enviada in _FIJAS or una.get("estado") == SIN_ESPECIFICAR:
            continue
        nombre = _nombre(una.get("nombre"))
        clave = clave_de(nombre)
        if not clave:
            raise DatosNoValidos(
                "condiciones", "Cada condición nueva necesita un nombre con letras o números."
            )
        if clave in _FIJA_POR_CLAVE:
            raise DatosNoValidos(
                "condiciones",
                f"«{nombre}» ya es una de las condiciones de la tabla: rellénala en su fila.",
            )
        if una.get("estado") == "especificado" and not (una.get("texto") or "").strip():
            raise DatosNoValidos(
                "condiciones", f"Escribe qué dice la oferta de «{nombre}» o cambia su estado."
            )
        if clave in nuevas:
            raise DatosNoValidos(
                "condiciones", f"La condición «{nombre}» está repetida: déjala una sola vez."
            )
        nuevas[clave] = nombre
    # Las enviadas sustituyen a las guardadas con su misma clave: no cuentan dos veces.
    se_quedan = {c for c in actuales if c not in _FIJAS and c not in enviadas}
    if len(se_quedan | set(nuevas)) > MAXIMO_OTRAS:
        raise DatosNoValidos(
            "condiciones", f"Como mucho {MAXIMO_OTRAS} condiciones nuevas por oferta."
        )


def como_texto(una: dict) -> str:
    """Cómo se lee una condición: el texto si está especificada; si no, su estado y el texto."""
    if una["estado"] == "especificado":
        return una["texto"]
    estado = ESTADOS[una["estado"]]
    return f"{estado}: {una['texto']}" if una["texto"] else estado


def resumen(valor) -> str:
    """Las condiciones que dicen algo, en una línea por condición, para la IA de la adjudicación.
    Las «No especificado» se omiten."""
    lineas = [
        f"{c['nombre']}: {como_texto(c)}" for c in en_orden(valor) if c["estado"] != SIN_ESPECIFICAR
    ]
    return "\n".join(lineas)
