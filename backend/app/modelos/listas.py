"""CU-003 — Listas maestras: proveedores, peticionarios y avisados del pedido SAP (modelo de datos).

Un registro desactivado se puede eliminar después (baja definitiva): no se borra, porque aparece
en necesidades antiguas, sino que se marca con la fecha y el motivo y deja de salir en las listas.
El correo solo es único entre los no eliminados, para poder dar de alta otro registro con el
correo de uno eliminado.

Etiquetas de proveedores: las pone ingeniería (mecanizado, utillajes, soldadura…) para filtrar
al pedir ofertas. Están en su propia tabla, con una clave sin mayúsculas ni tildes única:
«Estampación» y «estampacion» son la misma, y se renombran o borran para todos.
"""

from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, String, Table, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.base_de_datos import Base

proveedor_etiquetas = Table(
    "proveedor_etiquetas",
    Base.metadata,
    Column("proveedor_id", ForeignKey("proveedores.id", ondelete="CASCADE"), primary_key=True),
    Column("etiqueta_id", ForeignKey("etiquetas.id", ondelete="CASCADE"), primary_key=True),
    # Para contar los proveedores de una etiqueta y quitarla de todos al borrarla.
    Index("proveedor_etiquetas_etiqueta", "etiqueta_id"),
)


class Etiqueta(Base):
    __tablename__ = "etiquetas"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(50))
    # El nombre sin mayúsculas, tildes ni espacios sobrantes: no se repite.
    # Hasta 100: sin mayúsculas, alguna letra pasa a dos («ß» → «ss»).
    clave: Mapped[str] = mapped_column(String(100), unique=True)
    # Uno de la paleta (`servicios.etiquetas.COLORES`): al azar al crearla; se cambia en «Listas».
    color: Mapped[str] = mapped_column(String(20), server_default="azul")
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Proveedor(Base):
    __tablename__ = "proveedores"
    __table_args__ = (
        Index(
            "proveedores_email_vigente",
            "email",
            unique=True,
            postgresql_where=text("eliminado_en IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(200))
    # Se guarda normalizado (minúsculas, sin espacios): así el índice único
    # no distingue mayúsculas.
    email: Mapped[str] = mapped_column(String(254))
    activo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    eliminado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    motivo_eliminacion: Mapped[str | None] = mapped_column(Text)
    # Sin cargarlas con cada proveedor (el de una oferta no las usa); la lista de proveedores las
    # pide todas de una vez con `selectinload`.
    etiquetas: Mapped[list[Etiqueta]] = relationship(secondary=proveedor_etiquetas)


class Peticionario(Base):
    __tablename__ = "peticionarios"
    __table_args__ = (
        Index(
            "peticionarios_email_vigente",
            "email",
            unique=True,
            postgresql_where=text("eliminado_en IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre_completo: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(254))
    activo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    eliminado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    motivo_eliminacion: Mapped[str | None] = mapped_column(Text)


class AvisadoPedidoSap(Base):
    """Quién recibe el aviso al entrar en el paso 5 (pedido en SAP) y su recordatorio semanal.
    Se gestiona en «Listas» como las otras dos; sus datos no van en el repositorio."""

    __tablename__ = "avisados_pedido_sap"
    __table_args__ = (
        Index(
            "avisados_pedido_sap_email_vigente",
            "email",
            unique=True,
            postgresql_where=text("eliminado_en IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(254))
    activo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    eliminado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    motivo_eliminacion: Mapped[str | None] = mapped_column(Text)
