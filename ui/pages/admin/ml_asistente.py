"""Asistente guiado del administrador sobre los datos de toda la operación."""

from typing import Any

from nicegui import ui

from components.admin import cliente_admin, conectar_sesion, exigir_admin, montar_admin
from components.asistente_guiado import (
    consultar_estado,
    consultar_guiada,
    consultar_opciones,
    montar_asistente_guiado,
)


def consultar_asistente(
    api: Any, intencion: str, parametros: dict[str, Any]
) -> Any:
    """El administrador puede consultar cualquiera de las seis intenciones."""
    return consultar_guiada(api, intencion, parametros)


@ui.page("/admin/ml/asistente")
async def pagina_asistente_admin() -> None:
    await conectar_sesion()
    if not exigir_admin():
        return
    montar_admin("Asistente de ML", ruta_activa="/admin/ml/asistente")
    api = cliente_admin()
    await montar_asistente_guiado(
        api, rol="admin", consultar_api=consultar_asistente
    )


__all__ = [
    "consultar_asistente",
    "consultar_estado",
    "consultar_opciones",
    "pagina_asistente_admin",
]
