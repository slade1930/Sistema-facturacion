"""Campos del inicio de sesión del portal."""

from typing import Any

from components.forms import campo_orquidea


def campo_acceso(etiqueta: str, icono: str, **kwargs: Any) -> Any:
    """Campo con icono y foco propio sobre la tarjeta de vidrio."""
    campo = campo_orquidea(etiqueta, **kwargs)
    campo.props(f"icon={icono}")
    campo.classes("acetato-campo-acceso")
    return campo


def campos_login() -> dict[str, Any]:
    """Devuelve los campos de empresa y contraseña dentro del contexto actual."""
    return {
        "empresa": campo_acceso(
            "Empresa",
            "business",
            placeholder="Nombre con el que te registraste",
        ),
        "contrasena": campo_acceso(
            "Contraseña", "lock", placeholder="Tu contraseña", password=True
        ),
    }


__all__ = ["campos_login"]
