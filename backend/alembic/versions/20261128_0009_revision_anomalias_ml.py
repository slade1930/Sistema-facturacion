"""seguimiento humano de sugerencias de anomalías

Revision ID: 20261128_0009
Revises: 20261128_0008
Create Date: 2026-11-28

Tabla nueva y aditiva: guarda quién y cuándo revisó una sugerencia de ML.
No toca Factura.estado, totales, series ni migraciones ya aplicadas.
"""
from alembic import op
import sqlalchemy as sa

revision = "20261128_0009"
down_revision = "20261128_0008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ml_revision_anomalia",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "factura_id",
            sa.BigInteger(),
            sa.ForeignKey("factura.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "estado",
            sa.Enum(
                "pendiente", "revisada_legitima", "escalada",
                name="estado_revision_anomalia",
            ),
            nullable=False,
            server_default="pendiente",
        ),
        sa.Column(
            "cuenta_id",
            sa.BigInteger(),
            sa.ForeignKey("cuenta.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("nombre_usuario", sa.String(80), nullable=True),
        sa.Column("nota", sa.Text(), nullable=True),
        sa.Column(
            "fecha",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "estado IN ('pendiente', 'revisada_legitima', 'escalada')",
            name="ck_ml_revision_anomalia_estado",
        ),
    )
    op.create_index(
        "ix_ml_revision_anomalia_fecha", "ml_revision_anomalia", ["fecha"]
    )


def downgrade():
    op.drop_index("ix_ml_revision_anomalia_fecha", "ml_revision_anomalia")
    op.drop_table("ml_revision_anomalia")
    sa.Enum(name="estado_revision_anomalia").drop(op.get_bind(), checkfirst=True)
