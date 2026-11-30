"""Asistente guiado del administrador sobre los datos de toda la operación."""

from typing import Any

from nicegui import ui

from components.admin import cliente_admin, conectar_sesion, exigir_admin
from components.asistente_guiado import (
    consultar_estado,
    consultar_guiada,
    consultar_opciones,
    leer_recientes,
    montar_asistente_guiado,
    preguntas_para,
)
from components.dashboard import dashboard, kpi


def consultar_asistente(
    api: Any, intencion: str, parametros: dict[str, Any]
) -> Any:
    """El administrador puede consultar todo el catálogo de preguntas."""
    return consultar_guiada(api, intencion, parametros)


@ui.page("/admin/ml/asistente")
async def pagina_asistente_admin() -> None:
    await conectar_sesion()
    if not exigir_admin():
        return
    api = cliente_admin()
    with dashboard(
        "Asistente de ML",
        ruta_activa="/admin/ml/asistente",
        subtitulo="Preguntas cerradas sobre los datos de toda la operación.",
        migas=(("Panel", "/admin/panel"), ("ML", "/admin/ml"), ("Asistente", None)),
        rol="admin",
        buscador=False,
    ):
        with ui.element("div").classes("db-ml w-full db-grilla"):
            kpi(
                "Preguntas sugeridas",
                len(preguntas_para("admin")),
                icono="quiz",
                pie="Catálogo cerrado",
                mostrar_variacion=False,
                columna=6,
            )
            kpi(
                "Historial",
                len(leer_recientes("admin")),
                icono="history",
                pie="De 5 como máximo",
                mostrar_variacion=False,
                columna=6,
            )
        with ui.element("div").classes("db-ml w-full"):
            await montar_asistente_guiado(
                api, rol="admin", consultar_api=consultar_asistente
            )


__all__ = [
    "consultar_asistente",
    "consultar_estado",
    "consultar_opciones",
    "pagina_asistente_admin",
]
