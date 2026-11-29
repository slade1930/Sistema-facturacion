"""Menú del administrador sobre el talonario ACETATO compartido."""

from html import escape
from typing import Any

from nicegui import ui

from components.acetato_recursos import inyectar_admin
from components.sesion import (
    ACCION_EMITIR,
    ACCION_SALIR,
    DIRECTAS_ADMIN,
    GRUPOS_ADMIN,
    RUTAS_ADMIN,
    SECCIONES_ADMIN,
    cabecera_html,
    enlaces_moviles_html,
    nombre_negocio,
    navegacion_html,
)

def _activa(ruta_activa: str) -> str:
    if ruta_activa in RUTAS_ADMIN:
        return "/admin/panel" if ruta_activa == "/admin" else ruta_activa
    return "/admin/panel"


def _enlaces_moviles(activa: str) -> str:
    return enlaces_moviles_html(SECCIONES_ADMIN, activa)


def _navegacion(activa: str) -> str:
    return navegacion_html(
        SECCIONES_ADMIN, activa, prefijo="orq-admin", directas=DIRECTAS_ADMIN
    )


def montar_admin(titulo: str, *, ruta_activa: str = "") -> Any:
    """Misma cabecera que la cuenta de empresa, con el menú de administración."""
    activa = _activa(ruta_activa)
    inyectar_admin()
    ui.html(
        cabecera_html(
            SECCIONES_ADMIN,
            activa,
            href="/admin/panel",
            etiqueta="Ir al panel",
            nombre=nombre_negocio(),
            aria_nav="Secciones del administrador",
            aria_cajon="Menú del administrador",
            accion=ACCION_EMITIR + ACCION_SALIR,
            directas=DIRECTAS_ADMIN,
            prefijo="orq-admin",
        ),
        sanitize=False,
    ).classes("acetato-barra orq-header-fijo orq-admin w-full")
    with ui.element("section").classes("orq-encabezado-pagina w-full"):
        ui.html(
            f'<h1 class="orq-titulo acetato-titulo">{escape(titulo)}</h1>',
            sanitize=False,
        )


__all__ = ["GRUPOS_ADMIN", "RUTAS_ADMIN", "SECCIONES_ADMIN", "montar_admin"]
