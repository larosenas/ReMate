"""Versión de ReMate (ADR 0018): el número está solo en el archivo VERSION de la raíz.

En el servidor, VERSION va en la raíz del paquete (`app\\`), junto a `backend\\`.
"""

import re
from pathlib import Path

ARCHIVO = Path(__file__).resolve().parents[2] / "VERSION"
DESCONOCIDA = "desconocida"
_FORMATO = re.compile(r"\d+\.\d+\.\d+")


def leer_version(archivo: Path = ARCHIVO) -> str:
    """El número `MAYOR.MENOR.PARCHE`, o «desconocida» si falta el archivo o no tiene ese formato.

    No se para la aplicación por esto: el arranque deja un aviso en el registro (`servir.py`).
    """
    try:
        texto = archivo.read_text(encoding="utf-8").strip()
    except OSError:
        return DESCONOCIDA
    return texto if _FORMATO.fullmatch(texto) else DESCONOCIDA
