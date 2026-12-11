"""ADR 0019 — La IA agrupa por pieza las líneas de las ofertas, para compararlas al repartir.

Cada proveedor describe a su manera el mismo componente («Rodamiento 6204-2RS inox», «Bearing
6204 2RS SS»): la IA propone qué líneas de ofertas distintas son la misma pieza y el ingeniero lo
corrige. Va aparte de `ia.py` porque es una tarea distinta; usa su mismo cliente, sus turnos y sus
reintentos.

Datos que se envían: el título y
la descripción de la necesidad, y la descripción y la cantidad de las líneas de las ofertas, que
ya se envían a la IA al leerlas (CU-004). Las ofertas van numeradas, sin el nombre del proveedor
ni los precios: no hacen falta para saber qué es cada línea.
"""

from app.config import Config
from app.integraciones import ia

INSTRUCCIONES_PIEZAS = """\
Ayudas al departamento de ingeniería de <EMPRESA> a comparar las ofertas de varios proveedores \
para una misma necesidad. Recibes la necesidad y las líneas de cada oferta, cada una con su id. \
Cada proveedor describe a su manera lo que ofrece: agrupa en una misma pieza las líneas de ofertas \
distintas que ofrecen el mismo componente o servicio, aunque lo escriban de otra forma (otro \
orden, otro idioma, abreviaturas, con o sin referencia).

Si recibes piezas ya existentes, pon cada línea en una de ellas cuando sea el mismo componente; \
si no lo es en ninguna, crea una pieza nueva.

Reglas:
- En «lineas», todas las líneas recibidas, una vez cada una, con su id y el nombre de su pieza.
- Nombre de una pieza nueva: corto (menos de 80 caracteres), en español, que identifique el \
componente, con su referencia o medida si la hay (por ejemplo, «Rodamiento 6204-2RS», «Útil de \
soldadura soporte X», «Portes»). Para una pieza existente, su nombre exacto.
- Dos líneas de una misma oferta solo van en la misma pieza si son alternativas del mismo \
componente (otra calidad, otra marca); si son cosas que se piden juntas, van en piezas distintas.
- Ante la duda, piezas separadas: es peor juntar dos componentes distintos que dejar separados \
dos iguales, porque el ingeniero compararía precios que no son comparables.
- Portes, embalaje, montaje, utillaje y otros conceptos que no son una pieza también se agrupan \
igual: una pieza por concepto.
- «avisos» (para el ingeniero, en impersonal o tratando de tú, nunca en primera persona): solo \
si alguna agrupación es dudosa y conviene comprobarla; si no, vacío."""

FORMATO_PIEZAS = ia._formato(
    "piezas",
    {
        "lineas": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "pieza"],
                "properties": {"id": {"type": "integer"}, "pieza": {"type": "string"}},
            },
        },
        "avisos": ia._AVISOS,
    },
)


def _contenido(
    titulo: str, descripcion: str | None, existentes: dict[str, str], por_agrupar: list[list]
) -> str:
    partes = [f"Necesidad: {titulo}", f"Descripción: {descripcion or '(sin descripción)'}"]
    if existentes:
        partes.append("\nPiezas ya existentes (nombre: una de sus líneas):")
        partes += [f"- {nombre}: {ejemplo}" for nombre, ejemplo in existentes.items()]
    partes.append("\nLíneas por agrupar:")
    for i, lineas in enumerate(por_agrupar, start=1):
        partes.append(f"Oferta {i}:")
        partes += [
            f"- id {li_id}: {texto} (cantidad {cantidad})" for li_id, texto, cantidad in lineas
        ]
    return "\n".join(partes)


def agrupar_lineas(
    config: Config,
    *,
    titulo: str,
    descripcion: str | None,
    existentes: dict[str, str],
    por_agrupar: list[list[tuple[int, str, str]]],
) -> dict:
    """{piezas: {linea_id: nombre}, avisos}. `existentes`: {pieza: descripción de una de sus
    líneas}; `por_agrupar`: por oferta, sus líneas sin pieza como (id, descripción, cantidad).
    Solo se devuelven los ids enviados con un nombre no vacío; los que falten se quedan sin
    agrupar. ErrorIA si falla."""
    tarea = {"instrucciones": INSTRUCCIONES_PIEZAS, "formato": FORMATO_PIEZAS}
    datos = ia._pedir_json(config, tarea, _contenido(titulo, descripcion, existentes, por_agrupar))
    enviados = {li_id for lineas in por_agrupar for li_id, _, _ in lineas}
    piezas = {}
    lineas = datos.get("lineas")
    # Un tipo inesperado (aunque el esquema es estricto) no da un 500: nada agrupado.
    for linea in lineas if isinstance(lineas, list) else []:
        if not isinstance(linea, dict):
            continue
        li_id, nombre = linea.get("id"), linea.get("pieza")
        # `type(...) is int`: `True` o `2.0` también estarían «en» los ids enviados.
        # Si un id se repite, vale el primero.
        if (
            type(li_id) is int
            and li_id in enviados
            and li_id not in piezas
            and isinstance(nombre, str)
            and " ".join(nombre.split())
        ):
            piezas[li_id] = " ".join(nombre.split())
    return {"piezas": piezas, "avisos": ia._avisos_de(datos)}
