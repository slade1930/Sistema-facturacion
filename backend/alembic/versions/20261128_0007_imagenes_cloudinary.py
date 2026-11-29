"""imágenes de catálogo en Cloudinary

Revision ID: 20261128_0007
Revises: 20261128_0006
Create Date: 2026-11-28

Guarda la URL segura y el public_id de Cloudinary para categorías y productos.
No toca precios, ITBMS, serie ni códigos de verificación.
"""
from alembic import op
import sqlalchemy as sa

revision = "20261128_0007"
down_revision = "20261128_0006"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "producto",
        "imagen",
        existing_type=sa.String(length=100),
        type_=sa.String(length=500),
        existing_nullable=True,
    )
    op.add_column(
        "producto", sa.Column("imagen_public_id", sa.String(255), nullable=True)
    )
    op.add_column("categoria", sa.Column("imagen", sa.String(500), nullable=True))
    op.add_column(
        "categoria", sa.Column("imagen_public_id", sa.String(255), nullable=True)
    )


def downgrade():
    op.drop_column("categoria", "imagen_public_id")
    op.drop_column("categoria", "imagen")
    op.drop_column("producto", "imagen_public_id")
    op.alter_column(
        "producto",
        "imagen",
        existing_type=sa.String(length=500),
        type_=sa.String(length=100),
        existing_nullable=True,
    )
