import os

import pytest
from sqlalchemy import text

from app.core.config import settings
from app.db.session import get_engine


@pytest.mark.integration
@pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="Sin DATABASE_URL")
def test_conexion_postgres():
    with get_engine().connect() as conexion:
        assert conexion.execute(text("SELECT 1")).scalar_one() == 1


def test_url_de_la_base_viene_del_entorno():
    assert settings.DATABASE_URL.startswith("postgresql+psycopg://")
