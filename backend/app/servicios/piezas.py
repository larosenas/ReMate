"""ADR 0019 — Comparar por pieza las líneas de las ofertas al repartir.

Para repartir (ADR 0017) el ingeniero elige la mejor oferta para cada pieza, y para eso hace
falta saber qué líneas de ofertas distintas son el mismo componente. La IA lo propone
(`agrupar`) y el ingeniero lo corrige línea a línea (`cambiar`). La pieza se guarda en cada
línea (`lineas_oferta.pieza`); la comparación (mejor y peor precio unitario y entrega de cada
pieza) la hace la pantalla, con las mismas reglas que la comparativa.

Reglas:
- Solo en «En evaluación» y no en una parte de un reparto, que ya no se reparte.
- Una línea sin pieza está «aún sin agrupar». El ingeniero no puede dejar una línea sin pieza:
  la pasa a otra pieza o a una pieza aparte (si no, la IA volvería a agrupar lo que él ha
  separado, y se pagaría otra vez).
- La IA solo agrupa las líneas sin pieza (las nuevas o las de una oferta que ha cambiado de
  descripción), con las piezas que ya hay: así no deshace lo que ha corregido el ingeniero.
- No se llama a la IA si no hay líneas sin pieza o si solo una oferta tiene líneas (no hay nada
  que comparar). Una segunda petición mientras dura la primera no vuelve a llamarla.
- Durante la llamada no se tiene abierta la transacción (como `ofertas.analizar`). Al volver se
  bloquea la necesidad, se comprueba que sigue en «En evaluación» y solo se guarda la pieza de
  las líneas que siguen existiendo y siguen sin pieza.
"""

import threading

from sqlalchemy.orm import Session

from app.config import Config
from app.integraciones import ia, ia_piezas
from app.modelos.necesidades import Necesidad
from app.modelos.ofertas import LineaOferta, Oferta
from app.servicios import ofertas as servicio_ofertas
from app.servicios.listas import DatosNoValidos, caracteres_guardables
from app.servicios.necesidades import TransicionNoPermitida

LARGO_PIEZA = 200  # lo que cabe en `lineas_oferta.pieza`
AVISO_SIN_IA = (
    "No se han podido agrupar las líneas por pieza con la IA: ponlas tú en su pieza con «Corregir "
    "la agrupación» o vuelve a intentarlo."
)
AVISO_SIN_AGRUPAR = (
    "La IA no ha agrupado {n}: {sale} como «Sin agrupar». Ponlas en su pieza con «Corregir la "
    "agrupación»."
)
AVISO_CAMBIO = (
    "La necesidad ha cambiado de estado mientras la IA agrupaba las líneas: no se ha guardado la "
    "agrupación."
)

# Necesidades que se están agrupando ahora (como en `comparativa.py`: ReMate es un solo proceso).
_agrupando: set[int] = set()
_cerrojo = threading.Lock()


def nombre(texto: str | None) -> str:
    """La pieza sin espacios de más. DatosNoValidos si está vacía, no cabe o lleva caracteres
    que no se pueden guardar (darían un 500)."""
    limpio = caracteres_guardables(" ".join((texto or "").split()), "pieza")
    if not limpio:
        raise DatosNoValidos("pieza", "Elige la pieza de la línea.")
    if len(limpio) > LARGO_PIEZA:
        raise DatosNoValidos("pieza", f"El nombre de la pieza tiene más de {LARGO_PIEZA} letras.")
    return limpio


def _en_evaluacion(sesion: Session, necesidad_id: int) -> Necesidad | None:
    necesidad = sesion.get(Necesidad, necesidad_id)
    if necesidad is None:
        return None
    if necesidad.estado != "en_evaluacion":
        raise TransicionNoPermitida("Las líneas se agrupan por pieza en «En evaluación».")
    servicio_ofertas._no_es_parte(necesidad)
    return necesidad


def _con_lineas(sesion: Session, necesidad_id: int) -> list[Oferta]:
    return [o for o in servicio_ofertas.vigentes(sesion, necesidad_id) if o.lineas]


def _existentes(ofertas: list[Oferta], sin_linea: int | None = None) -> dict[str, str]:
    """{pieza: descripción de su primera línea}, en el orden en que aparecen. Una pieza que
    difiere de otra solo en mayúsculas cuenta como la misma. `sin_linea`: sin contar esa línea
    (al corregirla, para poder cambiar solo las mayúsculas de su pieza)."""
    piezas: dict[str, str] = {}
    for o in ofertas:
        for li in o.lineas:
            if li.id == sin_linea:
                continue
            if li.pieza and li.pieza.casefold() not in {p.casefold() for p in piezas}:
                piezas[li.pieza] = li.descripcion
    return piezas


def agrupar(sesion: Session, config: Config, necesidad_id: int) -> dict | None:
    """{ofertas (vigentes), avisos}. Agrupa con la IA las líneas sin pieza; si la IA falla, las
    deja sin agrupar y avisa. None si la necesidad no existe."""
    if _en_evaluacion(sesion, necesidad_id) is None:
        return None
    with _cerrojo:
        if necesidad_id in _agrupando:
            raise TransicionNoPermitida(
                "Ya se están agrupando las líneas de esta necesidad: espera a que termine."
            )
        _agrupando.add(necesidad_id)
    try:
        avisos = _agrupar(sesion, config, necesidad_id)
    finally:
        with _cerrojo:
            _agrupando.discard(necesidad_id)
    return {"ofertas": servicio_ofertas.vigentes(sesion, necesidad_id), "avisos": avisos}


def _agrupar(sesion: Session, config: Config, necesidad_id: int) -> list[str]:
    necesidad = sesion.get(Necesidad, necesidad_id)
    titulo, descripcion = necesidad.titulo, necesidad.descripcion
    ofertas = _con_lineas(sesion, necesidad_id)
    por_agrupar = [
        [
            (li.id, li.descripcion, format(li.cantidad.normalize(), "f"))
            for li in o.lineas
            if not li.pieza
        ]
        for o in ofertas
    ]
    por_agrupar = [lineas for lineas in por_agrupar if lineas]
    if len(ofertas) < 2 or not por_agrupar:
        return []
    existentes = _existentes(ofertas)
    # La llamada puede tardar un minuto: no se tiene abierta la transacción mientras tanto.
    sesion.rollback()
    try:
        resultado = ia_piezas.agrupar_lineas(
            config,
            titulo=titulo,
            descripcion=descripcion,
            existentes=existentes,
            por_agrupar=por_agrupar,
        )
    except ia.ErrorIA as error:
        return [ia.aviso_sin_ia(error, AVISO_SIN_IA)]
    # Al volver, con la necesidad bloqueada, como cualquier otro cambio en sus ofertas: otra
    # petición ha podido repartirla, cancelarla o cambiar sus líneas mientras tanto.
    try:
        necesidad = servicio_ofertas._necesidad_con_ofertas(sesion, necesidad_id)
    except TransicionNoPermitida:
        necesidad = None
    if necesidad is None or necesidad.estado != "en_evaluacion":
        sesion.rollback()
        raise TransicionNoPermitida(AVISO_CAMBIO)
    ofertas = _con_lineas(sesion, necesidad_id)
    nombres = {p.casefold(): p for p in _existentes(ofertas)}
    sin_agrupar = 0
    for o in ofertas:
        for li in o.lineas:
            if li.pieza:
                continue
            propuesta = resultado["piezas"].get(li.id)
            if propuesta is None:
                sin_agrupar += 1
                continue
            # El nombre exacto de una pieza que ya existe, aunque la IA cambie las mayúsculas.
            pieza = propuesta[:LARGO_PIEZA].strip()
            li.pieza = nombres.setdefault(pieza.casefold(), pieza)
    sesion.commit()
    avisos = list(resultado["avisos"])
    if sin_agrupar:
        avisos.append(
            AVISO_SIN_AGRUPAR.format(
                n="1 línea" if sin_agrupar == 1 else f"{sin_agrupar} líneas",
                sale="sale" if sin_agrupar == 1 else "salen",
            )
        )
    return avisos


def _aparte(linea: LineaOferta, oferta: Oferta, ocupados: set[str]) -> str:
    """Nombre de una pieza nueva solo para esta línea: su descripción y, si ya hay una pieza que
    se llama así, con el proveedor y, si hace falta, un número (con solo la descripción la
    línea se quedaría en la misma pieza, porque la IA suele llamarla así)."""
    base = " ".join(linea.descripcion.split())
    for extra in ["", f" ({oferta.proveedor.nombre})"] + [
        f" ({oferta.proveedor.nombre}, {n})" for n in range(2, 100)
    ]:
        candidato = (base[: LARGO_PIEZA - len(extra)].strip() + extra)[:LARGO_PIEZA]
        if candidato.casefold() not in ocupados:
            return candidato
    raise DatosNoValidos("pieza", "No se ha podido dar un nombre a la pieza: escríbelo tú.")


def cambiar(
    sesion: Session,
    necesidad_id: int,
    oferta_id: int,
    linea_id: int,
    pieza: str | None,
    aparte: bool = False,
) -> Oferta | None:
    """Pasa una línea a otra pieza (`pieza`) o a una pieza nueva solo para ella (`aparte`). No
    cambia los datos de la oferta, así que no deja de estar revisada. None si la necesidad, la
    oferta o la línea no existen."""
    if _en_evaluacion(sesion, necesidad_id) is None:
        return None
    oferta = servicio_ofertas.oferta_vigente(sesion, necesidad_id, oferta_id)
    linea = sesion.get(LineaOferta, linea_id)
    if oferta is None or linea is None or linea.oferta_id != oferta.id:
        return None
    nombres = {
        p.casefold(): p for p in _existentes(_con_lineas(sesion, necesidad_id), sin_linea=linea.id)
    }
    if aparte:
        linea.pieza = _aparte(linea, oferta, set(nombres))
    else:
        # Si ya hay una pieza con ese nombre salvo mayúsculas, la misma.
        limpio = nombre(pieza)
        linea.pieza = nombres.get(limpio.casefold(), limpio)
    sesion.commit()
    return oferta
