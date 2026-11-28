"""Inicio de sesión: escenario ciruela y tarjeta de acetato."""

import asyncio
from typing import Any

from nicegui import ui

from components.auth import campos_login
from components.forms import boton_enlace, mostrar_error
from components.sesion import destino_sesion
from state import auth
from state.cliente_api import ClienteApi, ErrorApi


def enviar_login(empresa: str, contrasena: str) -> dict[str, Any]:
    return ClienteApi().post(
        "/api/v1/auth/login",
        json={"nombre_empresa": empresa, "contrasena": contrasena},
    )


def cabecera_auth() -> None:
    """Siluetas de pétalo: decoración fija, sin texto y sin interacción."""
    ui.html(
        '<div class="acetato-fondo-petalos" aria-hidden="true">'
        '<span class="acetato-petalo-silueta"></span>'
        '<span class="acetato-petalo-silueta"></span>'
        '<span class="acetato-petalo-silueta"></span></div>',
        sanitize=False,
    )


@ui.page("/login")
def pagina_login() -> None:
    with ui.element("main").classes("acetato-escenario w-full"):
        cabecera_auth()
        with ui.element("section").classes(
            "acetato-tarjeta-acceso acetato-tarjeta-acceso--login"
        ):
            ui.element("span").classes("acetato-resplandor")
            ui.element("span").classes("acetato-haz")
            ui.html(
                '<h1 class="acetato-escenario-titulo">Entrar al portal</h1>',
                sanitize=False,
            )
            ui.label("Usa el nombre de tu empresa y tu contraseña.").classes(
                "acetato-escenario-bajada"
            )

            mensajes = ui.column().classes("w-full")
            campos = campos_login()
            clave_visible = {"valor": False}

            def alternar_clave() -> None:
                clave_visible["valor"] = not clave_visible["valor"]
                tipo = "text" if clave_visible["valor"] else "password"
                campos["contrasena"].props(f"type={tipo}")
                ver_clave.text = "Ocultar clave" if clave_visible["valor"] else "Ver clave"

            ver_clave = ui.button("Ver clave", on_click=alternar_clave).classes(
                "acetato-ver-clave"
            )

            async def entrar() -> None:
                mensajes.clear()
                empresa = str(campos["empresa"].value or "").strip()
                contrasena = str(campos["contrasena"].value or "")
                if not empresa or not contrasena:
                    with mensajes:
                        ui.label("Ingresa la empresa y la contraseña.").classes(
                            "orq-error"
                        )
                    return
                boton.disable()
                boton.props("loading")
                try:
                    respuesta = await asyncio.to_thread(
                        enviar_login, empresa, contrasena
                    )
                except ErrorApi as error:
                    mostrar_error(mensajes, error)
                    return
                except Exception:
                    with mensajes:
                        ui.label(
                            "No pudimos conectar con el sistema. Inténtalo de nuevo."
                        ).classes("orq-error")
                    return
                finally:
                    boton.enable()
                    boton.props("loading: false")
                auth.guardar_sesion(respuesta)
                ui.notify("Sesión iniciada.")
                ui.navigate.to(destino_sesion(respuesta))

            with ui.row().classes("acetato-escenario-acciones w-full"):
                boton = ui.button("Entrar", on_click=entrar).classes(
                    "acetato-boton-carga"
                )
                boton_enlace("Crear una empresa", "/registro", variante="secundario")


__all__ = ["cabecera_auth", "enviar_login", "pagina_login"]
