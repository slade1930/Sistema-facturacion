"""ampliar el catálogo de sectores para recomendaciones de arranque en frío

Revision ID: 20261128_0008
Revises: 20261128_0007
Create Date: 2026-11-28

Conserva `tecnologia`, `turismo` y `supermercado` (ya hay datos con esos
valores), agrega los sectores nuevos y marca como `otros` solo las empresas
que no tenían sector. La columna sigue nullable: no se inventa el rubro de
nadie, se avisa al administrador para que lo corrija.
"""
from alembic import op

revision = "20261128_0008"
down_revision = "20261128_0007"
branch_labels = None
depends_on = None

# Los valores viejos van primero para no perder ninguna fila al convertir.
VALORES = (
    "tecnologia",
    "turismo",
    "supermercado",
    "alimentos",
    "construccion",
    "salud",
    "educacion",
    "comercio",
    "otros",
)


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        # SQLite no tiene tipos ENUM: basta con el catálogo del modelo.
        return

    # Postgres no permite usar un valor recién agregado en la misma
    # transacción. Creamos el tipo completo y convertimos las columnas con
    # USING para conservar los valores existentes sin tocar las migrationes
    # ya aplicadas.
    op.execute("ALTER TYPE sector_empresa RENAME TO sector_empresa_legacy")
    valores_sql = ", ".join(f"'{valor}'" for valor in VALORES)
    op.execute(f"CREATE TYPE sector_empresa AS ENUM ({valores_sql})")
    for tabla in ("cliente_b2b", "categoria"):
        op.execute(
            f"ALTER TABLE {tabla} "
            "ALTER COLUMN sector TYPE sector_empresa "
            "USING sector::text::sector_empresa"
        )
    op.execute("DROP TYPE sector_empresa_legacy")

    # Solo se completan los nulos; ningún sector ya cargado se sobrescribe.
    op.execute("UPDATE cliente_b2b SET sector = 'otros' WHERE sector IS NULL")


def downgrade():
    # Los valores nuevos no se pueden quitar de un ENUM de Postgres sin
    # perder datos. No hay reversa segura: se documenta acá y punto.
    return
