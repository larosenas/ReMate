"""Tipos comunes de las entradas de la API y formato común de sus salidas."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field

# Los id son columnas INTEGER de PostgreSQL: un número mayor daría error 500 al consultar.
# Fuera de rango, la validación responde 400 como con cualquier dato.
MAXIMO_ID = 2**31 - 1


def _sin_booleanos(valor):
    # En modo laxo, pydantic convierte `true` en 1: un id nunca es un booleano.
    if isinstance(valor, bool):
        raise ValueError("Tiene que ser un número.")
    return valor


Id = Annotated[int, BeforeValidator(_sin_booleanos), Field(ge=1, le=MAXIMO_ID)]

# Idioma de un correo a un proveedor: el de la pestaña «Español» o «Inglés».
Idioma = Literal["es", "en"]


class ConsultaIdioma(BaseModel):
    # Sin él, el de siempre: el del proveedor o, si no se sabe, español.
    idioma: Idioma | None = None


def texto_decimal(valor: Decimal | None, minimo: int = 0) -> str | None:
    """Texto decimal exacto sin ceros sobrantes y con al menos `minimo` decimales.

    Ejemplos: «2.5», «12.50».
    """
    if valor is None:
        return None
    texto = f"{valor:f}"
    if "." in texto:
        entero, decimales = texto.split(".")
        decimales = decimales.rstrip("0").ljust(minimo, "0")
        return f"{entero}.{decimales}" if decimales else entero
    return f"{texto}.{'0' * minimo}" if minimo else texto
