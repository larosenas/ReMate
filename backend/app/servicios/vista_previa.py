"""Vista previa de los archivos de una oferta, sin descargarlos.

El navegador no sabe mostrar un correo `.msg` o `.eml`, un Word ni un Excel: ReMate saca lo que
ya sabe leer para la IA (`correos_entrada`, `adjuntos_ia`) y lo devuelve para pintarlo en un
panel. Sin el formato original: el correo, con sus cabeceras y su cuerpo en texto; el Word, en
texto; el Excel, en tablas por hoja. Los PDF y las imágenes los muestra el propio navegador; lo
que no se puede leer (planos, `.xls`, `.doc`…) se descarga. No se guarda nada.
"""

from pathlib import Path

from app.integraciones import adjuntos_ia, correos_entrada
from app.modelos.necesidades import Adjunto

# Bastante para leer un correo o un documento largo sin mandar al navegador un texto enorme.
MAXIMO_TEXTO = 100_000

CORREOS = (".eml", ".msg")
WORD = (".docx", ".docm")
EXCEL = (".xlsx", ".xlsm")


def _no_disponible(motivo: str) -> dict:
    return {"tipo": "no_disponible", "motivo": motivo}


def _recortado(texto: str) -> dict:
    return {"texto": texto[:MAXIMO_TEXTO], "recortado": len(texto) > MAXIMO_TEXTO}


def _correo(nombre: str, datos: bytes) -> dict:
    try:
        correo = correos_entrada.leer(nombre, datos)
    except correos_entrada.CorreoNoValido as error:
        return _no_disponible(f"No se ha podido leer el correo: {error}")
    cuerpo = _recortado(correo.cuerpo)
    return {
        "tipo": "correo",
        "de": correo.remitente,
        "fecha": correo.fecha.isoformat() if correo.fecha else None,
        "asunto": correo.asunto,
        "cuerpo": cuerpo["texto"],
        "recortado": cuerpo["recortado"],
        "adjuntos": [a.nombre for a in correo.adjuntos],
    }


def _excel(datos: bytes) -> dict:
    libro = adjuntos_ia.hojas_excel(datos, por_columna=True)
    return {
        "tipo": "tabla",
        "hojas": [
            {"nombre": h.nombre, "filas": h.filas, "mas_filas": h.mas_filas} for h in libro.hojas
        ],
        "mas_hojas": libro.mas_hojas,
    }


def vista(adjunto: Adjunto, ruta: Path) -> dict:
    """Lo que se puede mostrar de un archivo ya comprobado (existe y no ha caducado): `tipo` es
    `pdf`, `imagen`, `correo`, `texto`, `tabla` o `no_disponible`, con sus datos."""
    nombre = adjunto.nombre_archivo
    extension = Path(nombre).suffix.lower()
    if extension == ".pdf":
        return {"tipo": "pdf"}
    if extension in adjuntos_ia.IMAGENES:
        return {"tipo": "imagen"}
    if extension not in (*CORREOS, *WORD, *EXCEL, *adjuntos_ia.TEXTO):
        return _no_disponible("Este tipo de archivo no se puede ver en ReMate: descárgalo.")
    datos = ruta.read_bytes()
    try:
        if extension in CORREOS:
            return _correo(nombre, datos)
        if extension in WORD:
            return {"tipo": "texto", **_recortado(adjuntos_ia.texto_word(datos))}
        if extension in EXCEL:
            return _excel(datos)
        return {"tipo": "texto", **_recortado(datos.decode("utf-8", errors="replace"))}
    except adjuntos_ia.ArchivoIlegible as error:
        return _no_disponible(f"No se ha podido leer el archivo ({error}): descárgalo.")
