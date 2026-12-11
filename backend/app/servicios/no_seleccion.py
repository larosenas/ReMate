"""CU-005 — Correo a los proveedores cuya oferta no se ha elegido.

Reglas:

- Desde la adjudicación hasta la entrega, cada proveedor con oferta vigente que no se eligió puede
  recibir un correo que le explica por qué. Uno por proveedor; se revisa en pantalla y se descarga
  como `.eml`, como la petición de los datos que faltan. No se guarda.
- Solo se habla de lo que fue **peor** que la oferta elegida, en precio total sin IVA y en fecha
  de entrega. Si era más barata pero entregaba más tarde, solo se habla de la entrega.
- **Nunca se da el importe de la elegida**: solo el porcentaje que la suya era más cara,
  redondeado a la unidad y calculado sobre la elegida. La entrega, en días de diferencia.
- Con monedas distintas no se comparan importes (ADR 0010); si falta un dato, de eso no se habla.
- Si no fue peor en nada de eso, el correo va sin motivos y se avisa al ingeniero.

Los motivos los calcula y los escribe siempre el código, tal cual. La IA solo redacta una frase de
introducción que va delante: si redactara los motivos podría cambiar las cifras, saltárselos o
nombrar al elegido, y un filtro no lo evitaría. Recibe el título
de la necesidad, el idioma y de qué se habla (precio, entrega), sin ninguna cifra. Su frase se
descarta si trae cifras (en número o en letra) o el nombre de un proveedor de la necesidad. Que no
invente otro motivo sin cifras lo dicen sus instrucciones y lo revisa el ingeniero.

Las fechas de entrega se comparan como si las dos ofertas se pidieran el mismo día, el de la
adjudicación: dos ofertas con el mismo plazo («4 semanas») no se llevan días aunque sus correos
llegaran en días distintos.
"""

import logging
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.orm import Session

from app import fechas
from app.config import Config
from app.integraciones import eml, ia
from app.modelos.necesidades import Necesidad
from app.modelos.ofertas import Oferta
from app.servicios import ofertas as servicio_ofertas
from app.servicios import reparto
from app.servicios.adjudicacion import entrega_si_se_pide
from app.servicios.listas import DatosNoValidos
from app.servicios.necesidades import TransicionNoPermitida, asunto_correos, firma

log = logging.getLogger(__name__)

ESTADOS = ("pendiente_solicitud_sap", "pendiente_pedido_sap", "pendiente_entrega", "entregado")

AVISO_SIN_IA = (
    "No se ha podido usar la IA: se han puesto los motivos tal cual. Revisa el correo antes de "
    "descargarlo."
)
# ADR 0017: en una repartida no hay una única oferta elegida con la que comparar.
AVISO_REPARTIDA = (
    "La necesidad se ha repartido entre varios proveedores: no hay una única oferta elegida con "
    "la que comparar. Si quieres, escribe tú el motivo."
)
AVISO_SIN_MOTIVOS = (
    "Esta oferta no era peor en precio ni en entrega que la elegida: el correo va sin motivos. "
    "Añade tú el motivo si quieres darlo."
)
AVISO_INTRODUCCION = (
    "La frase de la IA traía cifras o el nombre de un proveedor: se ha quitado y quedan solo los "
    "motivos calculados."
)
AVISO_INGLES = "El proveedor escribe en otro idioma: el correo va en inglés."
MAXIMO_INTRODUCCION = 300

# Cifras en número o en letra (español e inglés): la introducción no puede llevar ninguna. Sin
# «un», «una», «medio» ni «one», que salen en cualquier frase («un correo», «the selected one»).
_CIFRAS = re.compile(
    r"\d|%|\b(dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|"
    r"quince|dieci\w+|veinte|veinti\w+|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|"
    r"noventa|cien|ciento|cientos|mil|millón|millones|doble|triple|mitad|"
    r"two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|twenty|thirty|"
    r"forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|half|twice|double)\b",
    re.IGNORECASE,
)


def _porcentaje_mas_cara(oferta: Oferta, elegida: Oferta) -> int | None:
    """Cuánto más cara, en % sobre la elegida y redondeado a la unidad. None si no lo era o no se
    puede comparar (falta un importe, monedas distintas o la elegida a 0)."""
    propio, ganador = oferta.importe_sin_iva, elegida.importe_sin_iva
    if propio is None or ganador is None or ganador <= 0 or oferta.moneda != elegida.moneda:
        return None
    if propio <= ganador:
        return None
    exacto = (propio - ganador) / ganador * 100
    return int(exacto.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _entrega(oferta: Oferta, dia: date | None) -> date | None:
    """Fecha de entrega si se pide el día `dia` (un plazo se cuenta desde ese día); sin `dia`,
    la estimada de la oferta."""
    return entrega_si_se_pide(oferta, dia) if dia else oferta.fecha_entrega_estimada


def _dias_mas_tarde(oferta: Oferta, elegida: Oferta, dia: date | None) -> int | None:
    """Días naturales que entregaba más tarde que la elegida. None si no entregaba más tarde o
    falta una fecha."""
    propia, ganadora = _entrega(oferta, dia), _entrega(elegida, dia)
    if propia is None or ganadora is None or propia <= ganadora:
        return None
    return (propia - ganadora).days


def _frase_precio(porcentaje: int, ingles: bool) -> str:
    if porcentaje == 0:
        # Más cara, pero menos de un 0,5 %: «un 0 %» no tendría sentido.
        if ingles:
            return (
                "Your quotation was slightly more expensive than the selected one (less than 1%)."
            )
        return "Su oferta era algo más cara que la seleccionada (menos de un 1 %)."
    if ingles:
        return f"Your quotation was {porcentaje}% more expensive than the selected one."
    return f"Su oferta era un {porcentaje} % más cara que la seleccionada."


def _frase_entrega(dias: int, ingles: bool) -> str:
    if ingles:
        unidad = "day" if dias == 1 else "days"
        return f"Your delivery date was {dias} {unidad} later than the selected one."
    unidad = "día" if dias == 1 else "días"
    return f"Su fecha de entrega era {dias} {unidad} más tarde que la de la seleccionada."


def _motivos_por_tema(
    oferta: Oferta, elegida: Oferta, ingles: bool, dia: date | None
) -> dict[str, str]:
    """{tema: frase} de lo que fue peor que la elegida, con tema «precio» o «entrega»."""
    motivos = {}
    porcentaje = _porcentaje_mas_cara(oferta, elegida)
    if porcentaje is not None:
        motivos["precio"] = _frase_precio(porcentaje, ingles)
    dias = _dias_mas_tarde(oferta, elegida, dia)
    if dias is not None:
        motivos["entrega"] = _frase_entrega(dias, ingles)
    return motivos


def motivos(
    oferta: Oferta, elegida: Oferta, ingles: bool = False, dia: date | None = None
) -> list[str]:
    """Las frases con lo que fue peor que la elegida (vacía si nada). `dia`: el de la
    adjudicación, desde el que se cuentan los plazos de las dos."""
    return list(_motivos_por_tema(oferta, elegida, ingles, dia).values())


def componer_cuerpo(oferta: Oferta, texto: str, ingles: bool = False, empresa: str = "") -> str:
    """Plantilla del correo con la parte central (los motivos); sin motivos, sin ese párrafo."""
    necesidad = oferta.necesidad
    numero = f" {oferta.numero_oferta}" if oferta.numero_oferta else ""
    centro = f"{texto.strip()}\n\n" if texto.strip() else ""
    if ingles:
        return (
            "Good morning,\n\n"
            f"Thank you for your quotation{numero} for “{necesidad.titulo}”. After comparing all "
            "the quotations received, we have decided to award the order to another supplier."
            f"\n\n{centro}"
            "Thank you for the time you spent preparing your quotation. We hope to count on you "
            "on future occasions.\n\n"
            f"{firma(necesidad, empresa, 'Best regards,')}"
        )
    return (
        "Buenos días:\n\n"
        f"Gracias por su oferta{numero} para «{necesidad.titulo}». Tras comparar todas las "
        "ofertas recibidas, hemos decidido adjudicar el pedido a otro proveedor."
        f"\n\n{centro}"
        "Agradecemos el tiempo dedicado a preparar la oferta y esperamos contar con ustedes en "
        "próximas ocasiones.\n\n"
        f"{firma(necesidad, empresa)}"
    )


def _oferta_no_elegida(
    sesion: Session, necesidad_id: int, oferta_id: int
) -> tuple[Oferta, Oferta | None] | None:
    """(oferta no elegida, elegida). En una repartida no hay una elegida: None (ADR 0017). None
    si la necesidad o la oferta no existen."""
    necesidad = sesion.get(Necesidad, necesidad_id)
    if necesidad is None:
        return None
    if necesidad.estado == "repartida":
        return _sin_parte(sesion, necesidad, oferta_id)
    if necesidad.estado not in ESTADOS or necesidad.oferta_adjudicada is None:
        raise TransicionNoPermitida(
            "El correo a los proveedores no elegidos solo se prepara con la necesidad adjudicada "
            "y sin cancelar."
        )
    oferta = sesion.get(Oferta, oferta_id)
    if oferta is None or oferta.necesidad_id != necesidad_id:
        return None
    if oferta.estado_oferta != "vigente":
        raise TransicionNoPermitida("La oferta ya no está vigente (sustituida o borrada).")
    if oferta.id == necesidad.oferta_adjudicada_id:
        raise DatosNoValidos("oferta_id", "Esta es la oferta elegida.")
    return oferta, necesidad.oferta_adjudicada


def _sin_parte(sesion: Session, necesidad: Necesidad, oferta_id: int):
    """En una repartida, solo a los proveedores que no reciben ninguna línea (ADR 0017)."""
    oferta = sesion.get(Oferta, oferta_id)
    if oferta is None or oferta.necesidad_id != necesidad.id:
        return None
    if oferta.estado_oferta != "vigente":
        raise TransicionNoPermitida("La oferta ya no está vigente (sustituida o borrada).")
    if oferta.proveedor_id in reparto.proveedores_con_parte(necesidad):
        raise DatosNoValidos("oferta_id", "Este proveedor tiene una parte de la necesidad.")
    return oferta, None


def _dia_de_la_adjudicacion(necesidad: Necesidad) -> date:
    for cambio in reversed(necesidad.historial):
        if cambio.estado_nuevo == "pendiente_solicitud_sap" and cambio.cambiado_en:
            return cambio.cambiado_en.astimezone(fechas.ZONA).date()
    return fechas.hoy()


def _introduccion_valida(texto: str, sesion: Session, necesidad: Necesidad) -> bool:
    """Breve, sin cifras y sin el nombre de ningún proveedor con oferta en la necesidad."""
    if not texto or len(texto) > MAXIMO_INTRODUCCION or _CIFRAS.search(texto):
        return False
    nombres = {
        o.proveedor.nombre.casefold() for o in servicio_ofertas.vigentes(sesion, necesidad.id)
    }
    return not any(nombre in texto.casefold() for nombre in nombres if nombre)


def borrador(
    sesion: Session, config: Config, necesidad_id: int, oferta_id: int, idioma: str | None = None
) -> dict | None:
    """Correo propuesto: {para, asunto, cuerpo, idioma, motivos, avisos, con_ia}. No guarda
    nada. `idioma` («es» o «en»): el de la pestaña del correo; sin él, el del proveedor."""
    encontradas = _oferta_no_elegida(sesion, necesidad_id, oferta_id)
    if encontradas is None:
        return None
    oferta, elegida = encontradas
    necesidad = oferta.necesidad
    ingles = servicio_ofertas.correo_en_ingles(oferta, idioma)
    por_tema = (
        {}
        if elegida is None
        else _motivos_por_tema(oferta, elegida, ingles, _dia_de_la_adjudicacion(necesidad))
    )
    frases = list(por_tema.values())
    texto, avisos, con_ia = " ".join(frases), [], False
    if elegida is None:
        avisos.append(AVISO_REPARTIDA)
    elif not frases:
        # Sin motivos no hay nada que redactar: no se llama a la IA.
        avisos.append(AVISO_SIN_MOTIVOS)
    else:
        try:
            redactado = ia.redactar_no_seleccion(
                config, titulo=necesidad.titulo, temas=list(por_tema), ingles=ingles
            )
        except ia.ErrorIA as error:
            avisos.append(ia.aviso_sin_ia(error, AVISO_SIN_IA))
        else:
            introduccion = redactado["introduccion"].strip()
            if _introduccion_valida(introduccion, sesion, necesidad):
                texto, avisos, con_ia = f"{introduccion} {texto}", redactado["avisos"], True
            else:
                log.warning("No selección: frase de la IA descartada (oferta %s)", oferta.id)
                avisos.append(AVISO_INTRODUCCION)
    if ingles and idioma is None:
        avisos.append(AVISO_INGLES)
    return {
        "para": ", ".join(servicio_ofertas.destinatarios(oferta)),
        "asunto": asunto_correos(necesidad),
        "cuerpo": componer_cuerpo(oferta, texto, ingles, config.empresa_nombre),
        "idioma": "en" if ingles else "es",
        "motivos": frases,
        "avisos": avisos,
        "con_ia": con_ia,
    }


def _para_nombre_de_archivo(texto: str) -> str:
    return re.sub(r"[^\w .-]", "", texto).strip()[:60] or "proveedor"


def generar(
    sesion: Session, necesidad_id: int, oferta_id: int, cuerpo: str | None
) -> tuple[str, bytes] | None:
    """El `.eml` con el cuerpo revisado: (nombre del archivo, contenido). No se guarda."""
    if not (cuerpo or "").strip():
        raise DatosNoValidos("cuerpo", "El cuerpo del correo está vacío.")
    encontradas = _oferta_no_elegida(sesion, necesidad_id, oferta_id)
    if encontradas is None:
        return None
    oferta, _ = encontradas
    contenido = eml.componer(
        asunto_correos(oferta.necesidad),
        cuerpo.strip() + "\n",
        para=servicio_ofertas.destinatarios(oferta),
    )
    log.info(
        "Correo de no selección generado (oferta %s, necesidad %s)",
        oferta.id,
        oferta.necesidad.codigo,
    )
    proveedor = _para_nombre_de_archivo(oferta.proveedor.nombre)
    return f"{oferta.necesidad.codigo} no seleccionada {proveedor}.eml", contenido
