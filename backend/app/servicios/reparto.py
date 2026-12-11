"""ADR 0017 — Repartir una necesidad entre varios proveedores.

Reglas:
- Solo desde «En evaluación» y con todas las ofertas revisadas, como al adjudicar.
- Se reparten líneas enteras de las ofertas vigentes, al menos entre dos proveedores (con uno,
  se adjudica como siempre). Cada oferta, una sola vez y con al menos una línea.
- Por cada proveedor se crea una necesidad hija («En evaluación»), con el código de la original
  y una letra (AAAAMMDDNN-A), los mismos datos, los mismos proveedores consultados (para el
  texto para SAP) y una copia revisada de su oferta solo con esas líneas. La original pasa a
  «Repartida», que es final. Cada hija se adjudica y sigue sola los pasos 5 a 7.
- Los archivos no se copian: se quedan en la original, enlazada desde la hija.
- La copia de la oferta: el importe es la suma de sus líneas (redondeada como en el resto de
  ReMate); la entrega, la más tardía de sus líneas. Una línea sin fecha propia lleva en la copia
  la entrega propia de su oferta, con su plazo o su texto («4 semanas», «KW 50»), para que al
  adjudicar se cuente igual que en la oferta entera (`_plazos` de `adjudicacion.py`).
- Las letras no se repiten nunca, tampoco tras deshacer un reparto: con ese código puede haberse
  enviado ya un correo (ADR 0015).

ReMate no puede saber si dos líneas de ofertas distintas son lo mismo: lo revisa el ingeniero.
"""

import string
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.modelos.necesidades import (
    ESTADOS,
    CambioEstado,
    CodigoBorrado,
    Necesidad,
    ProveedorSolicitado,
)
from app.modelos.ofertas import LineaOferta, Oferta
from app.servicios import adjudicacion as servicio_adjudicacion
from app.servicios import ofertas as servicio_ofertas
from app.servicios.listas import DatosNoValidos, peticionario_activo
from app.servicios.necesidades import necesidad_en

MINIMO_PROVEEDORES = 2
LETRAS = string.ascii_uppercase
# Lo que cabe en `ofertas.importe_sin_iva` (Numeric(14, 2)).
MAXIMO_IMPORTE = Decimal(10) ** 12
AVISO_IMPORTE = (
    "El importe de la oferta de {proveedor} no era la suma de sus líneas (portes, un descuento "
    "general…): revisa el importe de su parte."
)


@dataclass(frozen=True)
class Parte:
    oferta_id: int
    linea_ids: list[int]


def entrega_propia(oferta: Oferta):
    """(fecha, plazo) de la oferta para sus líneas sin fecha: como la cuenta `_plazos` al
    adjudicar. Si es un plazo («4 semanas»), contado desde el correo, también cuando la fecha de
    la oferta salió de una línea con fecha fija; si no, su fecha, con el texto que dio el
    proveedor («KW 50», «diciembre»)."""
    plazo = oferta.plazo_entrega_texto
    contada = servicio_ofertas.fecha_desde_plazo(plazo, servicio_ofertas.dia_del_correo(oferta))
    if contada is not None and (
        servicio_ofertas.fecha_calculada(oferta) or servicio_adjudicacion._de_las_lineas(oferta)
    ):
        return contada, plazo
    return oferta.fecha_entrega_estimada, plazo


def _lineas_de_la_copia(oferta: Oferta, lineas: list[LineaOferta]) -> list[LineaOferta]:
    fecha, plazo = entrega_propia(oferta)
    copias = []
    for i, li in enumerate(lineas, start=1):
        sin_fecha = li.fecha_entrega is None and fecha is not None
        copias.append(
            LineaOferta(
                orden=i,
                descripcion=li.descripcion,
                cantidad=li.cantidad,
                precio_unitario=li.precio_unitario,
                fecha_entrega=fecha if sin_fecha else li.fecha_entrega,
                plazo_entrega_texto=(li.plazo_entrega_texto or plazo)
                if sin_fecha
                else li.plazo_entrega_texto,
            )
        )
    return copias


def _entrega_de_la_parte(oferta: Oferta, lineas: list[LineaOferta]):
    """(fecha, plazo) de la copia: la de la más tardía de sus líneas (ya con la entrega propia
    de la oferta en las que no traían fecha), con su plazo o su texto."""
    con_fecha = [li for li in lineas if li.fecha_entrega is not None]
    if not con_fecha:
        return oferta.fecha_entrega_estimada, oferta.plazo_entrega_texto
    ultima = max(con_fecha, key=lambda li: li.fecha_entrega)
    return ultima.fecha_entrega, ultima.plazo_entrega_texto


def _copia(oferta: Oferta, lineas: list[LineaOferta]) -> Oferta:
    nuevas = _lineas_de_la_copia(oferta, lineas)
    fecha, plazo = _entrega_de_la_parte(oferta, nuevas)
    # Lo que avisaban sus lecturas ya se revisó en la original: no vuelve a salir (descuentos,
    # importe sumado). Se conserva para saber el idioma del proveedor.
    datos_ia = dict(oferta.datos_ia or {})
    datos_ia.pop("importe_sumado", None)
    if datos_ia:
        datos_ia["lecturas_revisadas"] = len(servicio_ofertas._lecturas(oferta))
    # El aviso del importe se queda en la parte hasta que se corrija (si solo
    # viniera en la respuesta del reparto, se perdería al recargar).
    if _importe_no_era_la_suma(oferta):
        datos_ia["aviso_reparto"] = AVISO_IMPORTE.format(proveedor=oferta.proveedor.nombre)
    return Oferta(
        proveedor_id=oferta.proveedor_id,
        fecha_correo=oferta.fecha_correo,
        remitente=oferta.remitente,
        asunto=oferta.asunto,
        numero_oferta=oferta.numero_oferta,
        moneda=oferta.moneda,
        importe_sin_iva=servicio_ofertas._suma_lineas(lineas),
        plazo_entrega_texto=plazo,
        fecha_entrega_estimada=fecha,
        condiciones_pago=oferta.condiciones_pago,
        otros=oferta.otros,
        condiciones=oferta.condiciones,
        datos_ia=datos_ia or None,
        revisada=True,
        estado_oferta="vigente",
        lineas=nuevas,
    )


def _elegidas(sesion: Session, necesidad_id: int, partes: list[Parte]):
    """[(oferta, líneas elegidas)] comprobadas. DatosNoValidos (campo `partes`) si algo no vale."""
    vigentes = {o.id: o for o in servicio_ofertas.vigentes(sesion, necesidad_id)}
    sin_revisar = [o.proveedor.nombre for o in vigentes.values() if not o.revisada]
    if sin_revisar:
        raise DatosNoValidos(
            "partes",
            f"Revisa todas las ofertas antes de repartir. Falta: {', '.join(sin_revisar)}.",
        )
    elegidas, vistas, proveedores = [], set(), set()
    for parte in partes:
        oferta = vigentes.get(parte.oferta_id)
        if oferta is None:
            raise DatosNoValidos("partes", "Alguna oferta no es de esta necesidad o ya no vale.")
        if oferta.id in vistas or oferta.proveedor_id in proveedores:
            raise DatosNoValidos("partes", "Cada proveedor solo puede salir una vez en el reparto.")
        vistas.add(oferta.id)
        proveedores.add(oferta.proveedor_id)
        suyas = {li.id: li for li in oferta.lineas}
        ids = list(dict.fromkeys(parte.linea_ids))
        if any(i not in suyas for i in ids):
            raise DatosNoValidos("partes", "Alguna línea no es de su oferta.")
        if not ids:
            raise DatosNoValidos(
                "partes", f"Elige al menos una línea de {oferta.proveedor.nombre} o quítalo."
            )
        # En el orden de la oferta, no en el que se marcaron.
        lineas = [li for li in oferta.lineas if li.id in ids]
        if servicio_ofertas._suma_lineas(lineas) >= MAXIMO_IMPORTE:
            raise DatosNoValidos(
                "partes", f"El importe de la parte de {oferta.proveedor.nombre} es demasiado alto."
            )
        elegidas.append((oferta, lineas))
    if len(elegidas) < MINIMO_PROVEEDORES:
        raise DatosNoValidos(
            "partes",
            "Para repartir hacen falta al menos dos proveedores; con uno, adjudica su oferta.",
        )
    if len(elegidas) > len(LETRAS):
        raise DatosNoValidos("partes", f"Como mucho se reparte entre {len(LETRAS)} proveedores.")
    return elegidas


def _importe_no_era_la_suma(oferta: Oferta) -> bool:
    """El importe de la parte es la suma de sus líneas: si la oferta no era la suma de todas las
    suyas (portes, un descuento general…), hay que revisarlo en la hija."""
    return oferta.importe_sin_iva is not None and (
        servicio_ofertas._suma_lineas(oferta.lineas) != oferta.importe_sin_iva
    )


def avisos_del_reparto(elegidas) -> list[str]:
    return [
        AVISO_IMPORTE.format(proveedor=oferta.proveedor.nombre)
        for oferta, _ in elegidas
        if _importe_no_era_la_suma(oferta)
    ]


def _letras_libres(sesion: Session, codigo: str) -> list[str]:
    """Las letras que no ha usado nunca una parte de esta necesidad (ni una borrada)."""
    usados = set(
        sesion.scalars(select(Necesidad.codigo).where(Necesidad.codigo.startswith(f"{codigo}-")))
    ) | set(
        sesion.scalars(
            select(CodigoBorrado.codigo).where(CodigoBorrado.codigo.startswith(f"{codigo}-"))
        )
    )
    return [letra for letra in LETRAS if f"{codigo}-{letra}" not in usados]


def repartir(
    sesion: Session, necesidad_id: int, partes: list[Parte], peticionario_id: int | None
) -> tuple[Necesidad, list[str]] | None:
    """Crea una necesidad hija por proveedor y pasa la original a «Repartida». Devuelve (la
    original, avisos). None si la necesidad no existe."""
    necesidad = necesidad_en(sesion, necesidad_id, "en_evaluacion", bloquear=True)
    if necesidad is None:
        return None
    if necesidad.necesidad_origen_id is not None:
        raise DatosNoValidos(
            "partes", "Una parte de una necesidad repartida no se vuelve a repartir."
        )
    peticionario = peticionario_activo(sesion, peticionario_id, "Elige quién hace el reparto.")
    elegidas = _elegidas(sesion, necesidad_id, partes)
    letras = _letras_libres(sesion, necesidad.codigo)
    if len(elegidas) > len(letras):
        raise DatosNoValidos(
            "partes", f"Ya no quedan códigos para tantas partes: como mucho, {len(letras)}."
        )
    avisos = avisos_del_reparto(elegidas)
    for letra, (oferta, lineas) in zip(letras, elegidas, strict=False):
        hija = Necesidad(
            codigo=f"{necesidad.codigo}-{letra}",
            titulo=necesidad.titulo,
            proyecto=necesidad.proyecto,
            descripcion=necesidad.descripcion,
            estado="en_evaluacion",
            peticionario_id=necesidad.peticionario_id,
            motivo_pocos_proveedores=necesidad.motivo_pocos_proveedores,
            origen=necesidad,
        )
        sesion.add(hija)
        hija.historial.append(CambioEstado(estado_nuevo="en_evaluacion", peticionario=peticionario))
        hija.solicitados = [
            ProveedorSolicitado(proveedor_id=s.proveedor_id) for s in necesidad.solicitados
        ]
        copia = _copia(oferta, lineas)
        copia.necesidad = hija
        sesion.add_all([hija, copia])
    necesidad.historial.append(
        CambioEstado(
            estado_anterior=necesidad.estado, estado_nuevo="repartida", peticionario=peticionario
        )
    )
    necesidad.estado = "repartida"
    sesion.commit()
    return necesidad, avisos


TEXTO_CIERRE = {"entregado": "Entregado y repartido", "cancelada": "Cancelada y repartida"}


def cierre(necesidad: Necesidad) -> str | None:
    """Con todas sus partes cerradas, una repartida se ve como una sola necesidad cerrada:
    «entregado» si se entregó alguna parte y «cancelada» si se cancelaron
    todas. None si no es una repartida, no tiene partes o queda alguna abierta. Solo cambia cómo
    se ve: en la base de datos sigue «repartida» y las partes no se tocan. Una repartida sin
    partes (borradas en el modo admin) se sigue viendo «Repartida», aunque para la caducidad de
    sus archivos cuente como cerrada desde el reparto (`caducidad.cerrada_el`): sin partes no hay
    nada que contar en «Cómo se repartió»."""
    if necesidad.estado != "repartida" or not necesidad.partes:
        return None
    estados = {parte.estado for parte in necesidad.partes}
    if not estados <= {"entregado", "cancelada"}:
        return None
    return "entregado" if "entregado" in estados else "cancelada"


def texto_estado(necesidad: Necesidad) -> str:
    cerrada = cierre(necesidad)
    return TEXTO_CIERRE[cerrada] if cerrada else ESTADOS[necesidad.estado]


def cerrada_desde(necesidad: Necesidad) -> datetime | None:
    """Cuándo se cerró la última parte de una repartida cerrada (None si no lo está): desde
    entonces se ve cerrada, no desde el reparto."""
    if cierre(necesidad) is None:
        return None
    cambios = [p.historial[-1].cambiado_en for p in necesidad.partes if p.historial]
    return max(cambios, default=None)


def ofertas_de_las_partes(sesion: Session, partes: list[Necesidad]) -> dict[int, Oferta]:
    """{id de la parte: su oferta}, con una sola consulta para todas (y no dos
    por cada parte)."""
    ids = [parte.id for parte in partes]
    if not ids:
        return {}
    consulta = (
        select(Oferta)
        .where(Oferta.necesidad_id.in_(ids), Oferta.estado_oferta == "vigente")
        .options(joinedload(Oferta.proveedor))
        .order_by(Oferta.id)
    )
    ofertas: dict[int, Oferta] = {}
    for oferta in sesion.scalars(consulta):
        ofertas.setdefault(oferta.necesidad_id, oferta)
    return ofertas


def proveedores_con_parte(necesidad: Necesidad) -> set[int]:
    """Proveedores que reciben alguna línea de una necesidad repartida (para el correo de no
    selección: solo a los demás, ADR 0017)."""
    ids = set()
    for hija in necesidad.partes:
        sesion = Session.object_session(hija)
        ids |= set(
            sesion.scalars(
                select(Oferta.proveedor_id).where(
                    Oferta.necesidad_id == hija.id, Oferta.estado_oferta == "vigente"
                )
            )
        )
    return ids
