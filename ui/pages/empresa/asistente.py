"""Asistente guiado de la empresa: catálogo reducido y sin texto libre."""

from typing import Any

from nicegui import ui

from components.asistente_guiado import (
    consultar_estado,
    consultar_guiada,
    consultar_opciones,
    montar_asistente_guiado,
)
from components.portal import montar_portal
from state import auth


def consultar_asistente(
    api: Any, intencion: str, parametros: dict[str, Any]
) -> Any:
    """El portal usa el mismo endpoint guiado; el backend impone su empresa."""
    return consultar_guiada(api, intencion, parametros)


@ui.page("/portal/asistente")
async def pagina_asistente() -> None:
    await auth.conectar()
    if not auth.exigir_sesion():
        return

    montar_portal("Asistente de tu empresa", ruta_activa="/portal/asistente")
    api = auth.cliente_portal()
    await montar_asistente_guiado(
        api, rol="empresa", consultar_api=consultar_asistente
    )


__all__ = [
    "consultar_asistente",
    "consultar_estado",
    "consultar_opciones",
    "pagina_asistente",
]
