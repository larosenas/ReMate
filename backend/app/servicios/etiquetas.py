"""Etiquetas de proveedores.

Reglas:
- Las pone ingeniería en «Listas» (mecanizado, utillajes, soldadura…), para filtrar al pedir
  ofertas. Un proveedor lleva como mucho MAXIMO_POR_PROVEEDOR, de MAXIMO_NOMBRE caracteres.
- No se repiten: la clave es el nombre sin mayúsculas, tildes ni espacios sobrantes. Al escribir
  una que ya existe («estampacion»), se usa la que hay, con su nombre («Estampación»).
- Una etiqueta que ya no lleva nadie se queda, para sugerirla; se borra a mano, y al borrarla o
  renombrarla cambia en todos sus proveedores.
- Cada una tiene un color de la paleta COLORES: al crearla, uno que no tenga otra (o de los menos
  usados), al azar; se cambia en «Listas». Son tonos suaves con texto
  oscuro: se leen bien todos (los pinta el frontend).
"""

import secrets

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modelos.listas import Etiqueta, Proveedor, proveedor_etiquetas
from app.servicios.listas import DatosNoValidos, caracteres_guardables, clave_orden

MAXIMO_NOMBRE = 50
MAXIMO_POR_PROVEEDOR = 20
COLORES = (
    "azul",
    "verde",
    "ambar",
    "violeta",
    "rosa",
    "turquesa",
    "indigo",
    "lima",
    "naranja",
    "gris",
)


MAXIMO_CLAVE = 100  # el de la columna `etiquetas.clave`


def _normalizar(nombre: str, campo: str) -> str:
    limpio = caracteres_guardables(" ".join((nombre or "").split()), campo)
    if len(limpio) > MAXIMO_NOMBRE:
        raise DatosNoValidos(
            campo, f"«{limpio[:20]}…»: una etiqueta tiene como mucho {MAXIMO_NOMBRE} caracteres."
        )
    return limpio


def _clave(limpio: str, campo: str) -> str:
    """La clave de un nombre ya normalizado. Al quitar mayúsculas, alguna letra se alarga («ﬃ» →
    «ffi»); y una sin letras ni números (solo un acento, un espacio de ancho cero) no se vería."""
    clave = clave_orden(limpio)
    if not any(c.isalnum() for c in clave):
        raise DatosNoValidos(
            campo, f"«{limpio}»: una etiqueta tiene que llevar alguna letra o número."
        )
    if len(clave) > MAXIMO_CLAVE:
        raise DatosNoValidos(
            campo, f"«{limpio[:20]}…»: el nombre de la etiqueta es demasiado largo."
        )
    return clave


def ordenadas(etiquetas: list[Etiqueta]) -> list[Etiqueta]:
    return sorted(etiquetas, key=lambda e: clave_orden(e.nombre))


def _buscar(sesion: Session, clave: str, bloquear: bool = False) -> Etiqueta | None:
    """Con `bloquear`, nadie la borra hasta guardar (FOR KEY SHARE). Renombrarla espera también,
    porque `cambiar` la bloquea con FOR UPDATE y cambia `clave`, que es única;
    es una espera corta, sin error."""
    consulta = select(Etiqueta).where(Etiqueta.clave == clave)
    if bloquear:
        consulta = consulta.with_for_update(read=True, key_share=True)
    return sesion.scalar(consulta)


def _color_libre(sesion: Session) -> str:
    """Al azar entre los que no tiene ninguna etiqueta; con todos ocupados, entre los menos usados.
    Cuenta también las creadas antes en la misma petición."""
    usados = dict(
        sesion.execute(select(Etiqueta.color, func.count()).group_by(Etiqueta.color)).all()
    )
    menos = min(usados.get(c, 0) for c in COLORES)
    return secrets.choice([c for c in COLORES if usados.get(c, 0) == menos])


def resolver(sesion: Session, nombres: list[str]) -> list[Etiqueta]:
    """Las etiquetas de esos nombres, sin repetir; las que no existen se crean. Los nombres vacíos
    no cuentan."""
    por_clave: dict[str, str] = {}
    for nombre in nombres:
        limpio = _normalizar(nombre, "etiquetas")
        if limpio:
            por_clave.setdefault(_clave(limpio, "etiquetas"), limpio)
    if len(por_clave) > MAXIMO_POR_PROVEEDOR:
        raise DatosNoValidos(
            "etiquetas", f"Un proveedor lleva como mucho {MAXIMO_POR_PROVEEDOR} etiquetas."
        )
    etiquetas = []
    for clave, nombre in por_clave.items():
        etiqueta = _buscar(sesion, clave, bloquear=True)
        if etiqueta is None:
            # Otra persona puede crear la misma a la vez: si la clave ya está, se usa la suya.
            try:
                with sesion.begin_nested():
                    etiqueta = Etiqueta(nombre=nombre, clave=clave, color=_color_libre(sesion))
                    sesion.add(etiqueta)
            except IntegrityError:
                etiqueta = _buscar(sesion, clave, bloquear=True)
        etiquetas.append(etiqueta)
    return etiquetas


def _proveedores(sesion: Session, etiqueta_id: int) -> int:
    """Proveedores no eliminados que la llevan (también los desactivados: se pueden reactivar)."""
    return sesion.scalar(
        select(func.count())
        .select_from(proveedor_etiquetas)
        .join(Proveedor, Proveedor.id == proveedor_etiquetas.c.proveedor_id)
        .where(
            proveedor_etiquetas.c.etiqueta_id == etiqueta_id,
            Proveedor.eliminado_en.is_(None),
        )
    )


def listar(sesion: Session) -> list[tuple[Etiqueta, int]]:
    """Todas las etiquetas de la A a la Z, con cuántos proveedores las llevan."""
    cuantos = (
        select(proveedor_etiquetas.c.etiqueta_id, func.count().label("n"))
        .join(Proveedor, Proveedor.id == proveedor_etiquetas.c.proveedor_id)
        .where(Proveedor.eliminado_en.is_(None))
        .group_by(proveedor_etiquetas.c.etiqueta_id)
        .subquery()
    )
    filas = sesion.execute(
        select(Etiqueta, func.coalesce(cuantos.c.n, 0)).outerjoin(
            cuantos, cuantos.c.etiqueta_id == Etiqueta.id
        )
    ).all()
    return sorted(((e, n) for e, n in filas), key=lambda fila: clave_orden(fila[0].nombre))


def cambiar(
    sesion: Session, etiqueta_id: int, nombre: str | None = None, color: str | None = None
) -> tuple[Etiqueta, int] | None:
    """Cambia el nombre (en todos sus proveedores) o el color. None si no existe."""
    etiqueta = sesion.get(Etiqueta, etiqueta_id, with_for_update=True)
    if etiqueta is None:
        sesion.rollback()
        return None
    if color is not None:
        if color not in COLORES:
            raise DatosNoValidos("color", "Elige uno de los colores de la lista.")
        etiqueta.color = color
    if nombre is not None:
        limpio = _normalizar(nombre, "nombre")
        if not limpio:
            raise DatosNoValidos("nombre", "Escribe el nombre de la etiqueta.")
        clave = _clave(limpio, "nombre")
        otra = _buscar(sesion, clave)
        if otra is not None and otra.id != etiqueta.id:
            raise DatosNoValidos("nombre", f"Ya existe la etiqueta «{otra.nombre}».")
        etiqueta.nombre, etiqueta.clave = limpio, clave
    nuevo_nombre = etiqueta.nombre
    try:
        sesion.commit()
    except IntegrityError:
        # Otra persona ha creado o renombrado otra con la misma clave a la vez.
        sesion.rollback()
        raise DatosNoValidos("nombre", f"Ya existe la etiqueta «{nuevo_nombre}».") from None
    return etiqueta, _proveedores(sesion, etiqueta.id)


def borrar(sesion: Session, etiqueta_id: int) -> Etiqueta | None:
    """La borra y la quita de todos sus proveedores. None si no existe."""
    etiqueta = sesion.get(Etiqueta, etiqueta_id)
    if etiqueta is None:
        return None
    sesion.delete(etiqueta)
    sesion.commit()
    return etiqueta
