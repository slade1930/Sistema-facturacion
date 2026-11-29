import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

# Gente, esto es solo para que `pytest` encuentre `app` dentro del contenedor.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Gente, claves fijas de prueba: la app ya no trae ninguna por defecto.
CLAVE_API_PRUEBA = "api-key-de-prueba"
CLAVE_HMAC_PRUEBA = "clave-hmac-de-prueba"

# Regla del equipo: ninguna prueba puede escribir en la base de trabajo.
# La URL de pruebas se entrega por entorno (TEST_DATABASE_URL) y se valida
# antes de que `app.core.config` o `app.db.session` creen el engine.
# Nunca se imprimen las credenciales: solo se miran host y nombre de base.
_SUFIJOS_PERMITIDOS = ("test", "prueba")
_HOSTES_LOCALES = frozenset({"localhost", "127.0.0.1", "db", "postgres"})


def _PARTES(url: str) -> tuple[str, str]:
    try:
        partes = urlsplit(url)
        return (partes.hostname or "").lower(), (partes.path or "").lstrip("/").lower()
    except ValueError:
        return "", ""


def _url_de_pruebas_segura(url: str) -> bool:
    host, base = _PARTES(url)
    if not host or not base:
        return False
    if any(marca in base for marca in _SUFIJOS_PERMITIDOS):
        return True
    return host in _HOSTES_LOCALES and any(
        marca in base for marca in _SUFIJOS_PERMITIDOS
    )


def _preparar_base_de_pruebas() -> None:
    url_pruebas = os.environ.get("TEST_DATABASE_URL", "").strip()
    url_actual = os.environ.get("DATABASE_URL", "").strip()

    if not url_pruebas:
        raise RuntimeError(
            "Las pruebas de backend necesitan TEST_DATABASE_URL apuntando a una "
            "base dedicada. Nunca se ejecutan contra DATABASE_URL (base de trabajo). "
            "Crea la base local con scripts/preparar_db_pruebas.sh y exporta "
            "TEST_DATABASE_URL antes de correr pytest."
        )
    if not _url_de_pruebas_segura(url_pruebas):
        raise RuntimeError(
            "TEST_DATABASE_URL no parece una base de pruebas: usa un nombre de "
            "base con 'test' o 'prueba'. No se imprime la URL para no exponer credenciales."
        )
    if url_actual and _PARTES(url_actual) == _PARTES(url_pruebas):
        # Es la misma base de pruebas: no hay nada que sobrescribir.
        pass

    # Se reemplaza antes de cualquier import de la app: settings es un singleton.
    os.environ["DATABASE_URL"] = url_pruebas
    os.environ["DATABASE_URL_UNPOOLED"] = url_pruebas


_preparar_base_de_pruebas()


def pytest_configure(config):
    # Gente, registramos el mark para que pytest no largue el warning.
    config.addinivalue_line(
        "markers", "integration: prueba que necesita DATABASE_URL"
    )
    os.environ.setdefault("API_KEY", CLAVE_API_PRUEBA)
    os.environ.setdefault("FACTURA_HMAC_KEY", CLAVE_HMAC_PRUEBA)
