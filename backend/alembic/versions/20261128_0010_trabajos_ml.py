"""seguimiento de reentrenamientos de ML

Revision ID: 20261128_0010
Revises: 20261128_0009
Create Date: 2026-11-28

Tabla nueva y aditiva: guarda el progreso por etapas y épocas de los
reentrenamientos. No toca facturas, totales ni migraciones ya aplicadas.
"""
from alembic import op
import sqlalchemy as sa

revision = "20261128_0010"
down_revision = "20261128_0009"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ml_jobs",
        sa.Column("job_id", sa.String(40), primary_key=True),
        sa.Column("estado", sa.String(40), nullable=False, server_default="pendiente"),
        sa.Column("modelos", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("pasos", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("progreso", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("etapa", sa.String(120), nullable=False, server_default="En cola"),
        sa.Column("detalle", sa.Text(), nullable=True),
        sa.Column("resultado", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("cancelado", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("aviso_bloqueo", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "iniciado_en", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "actualizado_en", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("finalizado_en", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "estado IN ('pendiente', 'en curso', 'completado', "
            "'completado con respaldo', 'completado con avisos', "
            "'omitido', 'error')",
            name="ck_ml_jobs_estado",
        ),
    )
    op.create_index("ix_ml_jobs_iniciado_en", "ml_jobs", ["iniciado_en"])


def downgrade():
    op.drop_index("ix_ml_jobs_iniciado_en", "ml_jobs")
    op.drop_table("ml_jobs")
