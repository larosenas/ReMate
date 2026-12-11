"""ADR 0017: necesidades repartidas entre varios proveedores

Estado «repartida», enlace de cada necesidad hija con la original y códigos de 12 caracteres
(AAAAMMDDNN-A).

Revision ID: b7d3f1a9c205
Revises: 42a815165416
Create Date: 2026-11-27 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7d3f1a9c205'
down_revision: Union[str, Sequence[str], None] = '42a815165416'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ANTES = (
    "'necesidad_creada', 'en_cotizacion', 'en_evaluacion', 'pendiente_solicitud_sap', "
    "'pendiente_pedido_sap', 'pendiente_entrega', 'entregado', 'cancelada'"
)


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint('estado_valido', 'necesidades', type_='check')
    op.create_check_constraint('estado_valido', 'necesidades', f"estado IN ({ANTES}, 'repartida')")
    op.alter_column(
        'necesidades', 'codigo', existing_type=sa.String(length=10), type_=sa.String(length=12)
    )
    op.alter_column(
        'codigos_borrados', 'codigo', existing_type=sa.String(length=10), type_=sa.String(length=12)
    )
    op.add_column('necesidades', sa.Column('necesidad_origen_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'necesidades_necesidad_origen_id_fkey',
        'necesidades',
        'necesidades',
        ['necesidad_origen_id'],
        ['id'],
        ondelete='SET NULL',
    )


def downgrade() -> None:
    """Downgrade schema. Falla si ya hay necesidades repartidas o hijas (sus códigos no caben)."""
    op.drop_constraint('necesidades_necesidad_origen_id_fkey', 'necesidades', type_='foreignkey')
    op.drop_column('necesidades', 'necesidad_origen_id')
    op.alter_column(
        'codigos_borrados', 'codigo', existing_type=sa.String(length=12), type_=sa.String(length=10)
    )
    op.alter_column(
        'necesidades', 'codigo', existing_type=sa.String(length=12), type_=sa.String(length=10)
    )
    op.drop_constraint('estado_valido', 'necesidades', type_='check')
    op.create_check_constraint('estado_valido', 'necesidades', f"estado IN ({ANTES})")
