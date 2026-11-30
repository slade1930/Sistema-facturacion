"""Asistente guiado de la empresa: catálogo reducido y sin texto libre."""

from typing import Any

from nicegui import ui

from components.asistente_guiado import (
    consultar_estado,
    consultar_guiada,
    consultar_opciones,
    leer_recientes,
    montar_asistente_guiado,
    preguntas_para,
)
from components.dashboard import dashboard, kpi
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

    api = auth.cliente_portal()
    with dashboard(
        "Asistente de tu empresa",
        ruta_activa="/portal/asistente",
        subtitulo="Preguntas cerradas sobre tus propios datos.",
        migas=(("Inicio", "/portal/inicio"), ("Asistente", None)),
        rol="empresa",
        buscador=False,
    ):
        with ui.element("div").classes("db-ml w-full db-grilla"):
            kpi(
                "Preguntas sugeridas",
                len(preguntas_para("empresa")),
                icono="quiz",
                pie="Catálogo cerrado",
                mostrar_variacion=False,
                columna=6,
            )
            kpi(
                "Historial",
                len(leer_recientes("empresa")),
                icono="history",
                pie="De 5 como máximo",
                mostrar_variacion=False,
                columna=6,
            )
        with ui.element("div").classes("db-ml w-full"):
            await montar_asistente_guiado(
                api, rol="empresa", consultar_api=consultar_asistente
            )


__all__ = [
    "consultar_asistente",
    "consultar_estado",
    "consultar_opciones",
    "pagina_asistente",
]
