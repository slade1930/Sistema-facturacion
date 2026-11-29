"""Cierre de sesión compartido por el portal y la administración."""

from nicegui import ui

from components.portal import salir
from components.sesion import cabecera_publica


@ui.page("/logout")
async def pagina_logout() -> None:
    cabecera_publica()
    with ui.element("section").classes("acetato-escenario w-full"):
        ui.label("Cerrando sesión…").classes("acetato-escenario-titulo")
        ui.label("Un momento mientras limpiamos tu acceso.").classes(
            "acetato-escenario-bajada"
        )
    await salir()


__all__ = ["pagina_logout"]
