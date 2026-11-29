import hashlib
import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.constants import API_KEY_ENV

_RAIZ = Path(__file__).resolve().parents[3]
_BACKEND = Path(__file__).resolve().parents[2]


# La URL de Neon se lee solo del entorno: no hay base local por defecto.
# Se aceptan .env y .env.local; .env.local manda porque se carga al final.
class Settings(BaseSettings):
    DATABASE_URL: str
    # URL pública base del backend para el QR de verificación de facturas.
    # pdf.py le agrega /api/v1/verificar/<serie>/<codigo>.
    FACTURA_VERIFICACION_BASE_URL: str = "http://localhost:8000"
    # Iteraciones de PBKDF2 para las claves del portal. Solo bajar en pruebas.
    AUTH_PBKDF2_ITERATIONS: int = 600_000

    # Recomendaciones de arranque en frío. Valores por defecto productivos;
    # se pueden ajustar en .env.local sin tocar código ni subir secretos.
    MIN_EMPRESAS: int = 3  # empresas distintas para usar un ranking agregado
    K: int = 5  # peso del historial propio = pedidos / (pedidos + K)
    DECAIMIENTO_DIAS: int = 90  # semivida de un pedido en el puntaje por sector
    VENTANA_DIAS: int = 365  # antigüedad máxima que entra al ranking

    model_config = SettingsConfigDict(
        env_file=(
            _RAIZ / ".env",
            _BACKEND / ".env",
            _RAIZ / ".env.local",
            _BACKEND / ".env.local",
        ),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()

# Guardo solo el hash del valor viejo de desarrollo para no dejarlo escrito.
HASH_CLAVE_VIEJA = "0d050a511946337c5a00791a33d6c26a6c852d04a00ddbdb0e7567f447d48415"


def validar_api_key() -> None:
    """Comprueba la API_KEY al arrancar, sin mostrarla ni guardarla en logs."""
    if not (os.getenv(API_KEY_ENV) or "").strip():
        raise RuntimeError(
            "API_KEY no está configurada; no se puede arrancar la API."
        )


def validar_factura_hmac_key() -> None:
    """Comprueba la clave HMAC al arrancar, sin mostrarla ni guardarla en logs."""
    clave = (os.getenv("FACTURA_HMAC_KEY") or "").strip()
    if not clave:
        raise RuntimeError(
            "FACTURA_HMAC_KEY no está configurada; no se pueden firmar facturas."
        )
    if hashlib.sha256(clave.encode("utf-8")).hexdigest() == HASH_CLAVE_VIEJA:
        raise RuntimeError(
            "FACTURA_HMAC_KEY usa el valor viejo de desarrollo; definí una clave propia."
        )
