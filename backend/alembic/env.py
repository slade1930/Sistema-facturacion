import os
from logging.config import fileConfig
from urllib.parse import urlsplit, urlunsplit

from alembic import context
from sqlalchemy import engine_from_config, pool

import app.models  # noqa: F401
from app.core.config import settings
from app.db.base import Base

config = context.config


def _url_para_migraciones() -> str:
    """Usa la conexión directa de Neon; el pooler es solo para la app."""
    directa = os.getenv("DATABASE_URL_UNPOOLED")
    if directa and directa.strip():
        return directa.strip()

    partes = urlsplit(settings.DATABASE_URL)
    credenciales, separador, host_y_puerto = partes.netloc.rpartition("@")
    host, puerto_sep, puerto = host_y_puerto.partition(":")
    if host.endswith("-pooler"):
        host = host[: -len("-pooler")]
    host_y_puerto = host + (puerto_sep + puerto if puerto_sep else "")
    netloc = (credenciales + separador if separador else "") + host_y_puerto
    return urlunsplit(
        (partes.scheme, netloc, partes.path, partes.query, partes.fragment)
    )


config.set_main_option("sqlalchemy.url", _url_para_migraciones())

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
