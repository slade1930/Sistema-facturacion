"""Campos del registro de empresa del portal."""

from typing import Any

from components.auth.formulario_login import campo_acceso
from components.auth.indicador_clave import indicador_clave
from components.forms import selector_orquidea
from state.auth import SECTORES


def campos_registro() -> dict[str, Any]:
    """Devuelve los campos necesarios para crear la cuenta de la empresa."""
    empresa = campo_acceso("Nombre de la empresa", "business")
    ruc = campo_acceso("RUC", "badge")
    correo = campo_acceso("Correo electrónico", "mail")
    direccion = campo_acceso("Dirección", "place")
    telefono = campo_acceso("Teléfono", "phone")
    sucursal = campo_acceso("Sucursal", "storefront")
    sector = selector_orquidea("Sector", SECTORES)
    sector.props("icon=category")
    sector.classes("acetato-campo-acceso")
    contrasena = campo_acceso("Contraseña", "lock", password=True)
    indicador_clave(contrasena)
    return {
        "nombre_empresa": empresa,
        "ruc": ruc,
        "correo": correo,
        "direccion": direccion,
        "telefono": telefono,
        "sucursal": sucursal,
        "sector": sector,
        "contrasena": contrasena,
    }


__all__ = ["campos_registro"]
