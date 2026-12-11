"""CU-005 — Todas las ofertas recibidas de una necesidad en un ZIP, para adjuntarlas en SAP.

Van los archivos que mandaron los proveedores (el correo de la oferta, sus adjuntos y las
respuestas a la petición de datos), en una carpeta por proveedor. En una parte de un reparto, las
de la necesidad original, que es donde están los archivos (ADR 0017). Solo las ofertas vigentes,
las que se comparan: no las borradas ni las sustituidas. Lo borrado por antigüedad (ADR 0014), lo
que falta en el disco o no se puede leer no va, y se dice en «ARCHIVOS QUE FALTAN.txt»."""

import logging
import re
import tempfile
import zipfile
from pathlib import Path, PurePath

from sqlalchemy.orm import Session

from app.integraciones import archivos
from app.modelos.listas import Proveedor
from app.modelos.necesidades import Adjunto, Necesidad
from app.modelos.ofertas import Oferta

log = logging.getLogger("app")

TIPOS_RECIBIDOS = ("correo_oferta", "adjunto_oferta", "respuesta_oferta")
AVISO = "ARCHIVOS QUE FALTAN.txt"
# Hasta aquí el ZIP se arma en memoria; si crece, en un archivo temporal.
EN_MEMORIA = 10 * 1024 * 1024
# Largo máximo de un nombre de archivo o carpeta en Windows.
MAXIMO_NOMBRE = 255

_NO_ADMITIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVADOS = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10))} | {
    f"LPT{i}" for i in range(1, 10)
}


def nombre_seguro(nombre: str) -> str:
    """Un nombre que se puede descomprimir en Windows: sin caracteres prohibidos, sin espacios ni
    puntos al final y sin nombres reservados (CON, NUL…)."""
    limpio = _NO_ADMITIDOS.sub("_", nombre).strip().rstrip(". ")
    if not limpio:
        return "archivo"
    if limpio.split(".")[0].upper() in _RESERVADOS:
        limpio = f"_{limpio}"
    return _recortar(limpio, MAXIMO_NOMBRE)


def _recortar(nombre: str, largo: int, detras: str = "") -> str:
    """`nombre` con `detras` antes de la extensión, en `largo` caracteres como mucho: se recorta
    el nombre, no la extensión."""
    base, extension = PurePath(nombre).stem, PurePath(nombre).suffix
    if len(extension) > 20:
        base, extension = nombre, ""
    sitio = largo - len(detras) - len(extension)
    return f"{base[:sitio].rstrip('. ')}{detras}{extension}"


def _sin_repetir(carpeta: str, nombre: str, usados: set[str]) -> str:
    """`carpeta/nombre`, o `carpeta/nombre (2).ext`… si ya está (sin distinguir mayúsculas,
    como Windows)."""
    ruta, n = f"{carpeta}/{nombre}", 1
    while ruta.casefold() in usados:
        n += 1
        ruta = f"{carpeta}/{_recortar(nombre, MAXIMO_NOMBRE, f' ({n})')}"
    usados.add(ruta.casefold())
    return ruta


def recibidos(sesion: Session, necesidad: Necesidad) -> list[tuple[Adjunto, str]]:
    """(archivo, carpeta) de cada archivo recibido de una oferta vigente, en el orden en que
    llegaron. La carpeta es el nombre del proveedor; si dos proveedores se llaman igual, el
    segundo lleva detrás su correo."""
    fuente = necesidad.origen or necesidad
    ofertas = {
        o.id: o
        for o in sesion.query(Oferta).filter_by(necesidad_id=fuente.id, estado_oferta="vigente")
    }
    carpetas: dict[int, str] = {}
    usadas: set[str] = set()

    def carpeta(proveedor: Proveedor) -> str:
        if proveedor.id not in carpetas:
            nombre = nombre_seguro(proveedor.nombre)
            if nombre.casefold() in usadas:
                nombre = nombre_seguro(f"{proveedor.nombre} ({proveedor.email})")
            usadas.add(nombre.casefold())
            carpetas[proveedor.id] = nombre
        return carpetas[proveedor.id]

    return [
        (a, carpeta(ofertas[a.oferta_id].proveedor))
        for a in fuente.adjuntos
        if a.tipo in TIPOS_RECIBIDOS and a.oferta_id in ofertas
    ]


def _meter(zip_: zipfile.ZipFile, raiz: Path, adjunto: Adjunto, carpeta: str, usados) -> str:
    """Mete el archivo en el ZIP; devuelve "" o el motivo por el que no va."""
    if adjunto.caducado_en:
        return "borrado por antigüedad"
    try:
        ruta = archivos.ruta_absoluta(raiz, adjunto.ruta)
        if not ruta.is_file():
            return "no está en ReMate"
        zip_.write(ruta, _sin_repetir(carpeta, nombre_seguro(adjunto.nombre_archivo), usados))
    except (OSError, ValueError) as error:
        log.warning("No se ha podido meter el archivo %s en el ZIP: %r", adjunto.id, error)
        return "no se ha podido leer"
    return ""


def armar(raiz: Path, lista: list[tuple[Adjunto, str]]):
    """El ZIP en un archivo temporal (al principio), o None si no hay ningún archivo que meter.
    `lista` es la de `recibidos`: (archivo, carpeta)."""
    salida = tempfile.SpooledTemporaryFile(max_size=EN_MEMORIA)  # noqa: SIM115 (lo cierra Flask)
    usados: set[str] = set()
    faltan: list[str] = []
    metidos = 0
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as zip_:
        for adjunto, carpeta in lista:
            if motivo := _meter(zip_, raiz, adjunto, carpeta, usados):
                faltan.append(f"- {carpeta}: {adjunto.nombre_archivo} ({motivo})")
            else:
                metidos += 1
        if faltan and metidos:
            texto = "No se han incluido estos archivos (búscalos en Outlook):\r\n" + "\r\n".join(
                faltan
            )
            zip_.writestr(AVISO, texto.encode("utf-8"))
    if not metidos:
        salida.close()
        return None
    salida.seek(0)
    return salida
