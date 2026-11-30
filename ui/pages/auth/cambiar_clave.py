"""Cambio de contraseña de la cuenta del portal, con diseño db-*."""

import asyncio
from typing import Any

from nicegui import ui

from components.auth import indicador_clave
from components.dashboard import dashboard, tarjeta
from components.forms import campo_orquidea, mostrar_error, notificar
from state import auth
from state.cliente_api import ErrorApi


def enviar_cambio(actual: str, nueva: str) -> dict[str, Any]:
    return auth.cliente_portal().post(
        "/api/v1/auth/cambiar-clave",
        json={"contrasena_actual": actual, "contrasena_nueva": nueva},
    )


@ui.page("/portal/cambiar-clave")
async def pagina_cambiar_clave() -> None:
    await auth.conectar()
    if not auth.exigir_sesion():
        return
    with dashboard(
        "Cambiar contraseña",
        ruta_activa="/portal/mi-cuenta",
        subtitulo="Actualiza la clave de acceso de tu cuenta.",
        migas=(("Mi cuenta", "/portal/mi-cuenta"), ("Cambiar contraseña", None)),
        rol="empresa",
    ):
        mensajes = ui.element("div").classes("w-full")
        with tarjeta("Tu contraseña", columna=6):
            actual = campo_orquidea(
                "Contraseña actual", password=True
            ).classes("db-campo")
            nueva = campo_orquidea("Nueva contraseña", password=True).classes("db-campo")
            indicador_clave(nueva)

            async def cambiar() -> None:
                mensajes.clear()
                if not (actual.value or "") or not (nueva.value or ""):
                    with mensajes:
                        ui.label("Completa las dos contraseñas.").classes("orq-error")
                    return
                try:
                    await asyncio.to_thread(
                        enviar_cambio, str(actual.value), str(nueva.value)
                    )
                except ErrorApi as error:
                    mostrar_error(mensajes, error)
                    return
                except Exception:
                    with mensajes:
                        ui.label("No pudimos actualizar la contraseña.").classes(
                            "orq-error"
                        )
                    return
                actual.value = ""
                nueva.value = ""
                actual.update()
                nueva.update()
                notificar("Contraseña actualizada. Vuelve a iniciar sesión.")
                ui.navigate.to("/portal/inicio")

            ui.label("Usa tu contraseña nueva al volver a entrar.").classes(
                "db-campo-ayuda"
            )
            ui.button("Guardar contraseña", icon="lock", on_click=cambiar).classes(
                "db-boton-suave"
            )


__all__ = ["enviar_cambio", "pagina_cambiar_clave"]
