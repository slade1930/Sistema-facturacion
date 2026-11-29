"""Registro de empresas: escenario ciruela y reglas de clave visibles."""

import asyncio
from typing import Any

from nicegui import ui

from components.auth import campos_registro
from components.forms import boton_enlace, mostrar_error
from pages.auth.login import cabecera_auth
from state import auth
from state.cliente_api import ClienteApi, ErrorApi


def enviar_registro(datos: dict[str, Any]) -> dict[str, Any]:
    return ClienteApi().post("/api/v1/auth/registro", json=datos)


@ui.page("/registro")
def pagina_registro() -> None:
    with ui.element("main").classes("acetato-escenario w-full"):
        cabecera_auth()
        with ui.element("section").classes(
            "acetato-tarjeta-acceso acetato-tarjeta-acceso--registro"
        ):
            ui.element("span").classes("acetato-resplandor")
            ui.element("span").classes("acetato-haz")
            ui.html(
                '<h1 class="acetato-escenario-titulo">Crear una empresa</h1>',
                sanitize=False,
            )
            ui.label("Tu contraseña la eliges tú; no hay valores por defecto.").classes(
                "acetato-escenario-bajada"
            )

            mensajes = ui.column().classes("w-full")
            with ui.element("div").classes("acetato-registro-rejilla w-full"):
                campos = campos_registro()
            clave_visible = {"valor": False}

            def alternar_clave() -> None:
                clave_visible["valor"] = not clave_visible["valor"]
                tipo = "text" if clave_visible["valor"] else "password"
                campos["contrasena"].props(f"type={tipo}")
                ver_clave.text = "Ocultar clave" if clave_visible["valor"] else "Ver clave"

            ver_clave = ui.button("Ver clave", on_click=alternar_clave).classes(
                "acetato-ver-clave"
            )

            async def registrar() -> None:
                mensajes.clear()
                sector = campos["sector"].value
                if not sector:
                    with mensajes:
                        ui.label("Elige un sector para continuar.").classes("orq-error")
                    return
                datos = {
                    "nombre_empresa": str(
                        campos["nombre_empresa"].value or ""
                    ).strip(),
                    "ruc": str(campos["ruc"].value or "").strip(),
                    "correo": str(campos["correo"].value or "").strip(),
                    "direccion": str(campos["direccion"].value or "").strip() or None,
                    "telefono": str(campos["telefono"].value or "").strip() or None,
                    "sucursal": str(campos["sucursal"].value or "").strip() or None,
                    "sector": str(sector),
                    "contrasena": str(campos["contrasena"].value or ""),
                }
                boton.disable()
                boton.props("loading")
                try:
                    respuesta = await asyncio.to_thread(enviar_registro, datos)
                except ErrorApi as error:
                    if error.status_code == 409:
                        with mensajes:
                            ui.label(
                                "No pudimos crear la empresa. Revisa los datos o entra con tu cuenta."
                            ).classes("orq-error")
                    else:
                        mostrar_error(mensajes, error)
                    return
                except Exception:
                    with mensajes:
                        ui.label(
                            "No pudimos completar el registro. Inténtalo de nuevo."
                        ).classes("orq-error")
                    return
                finally:
                    boton.enable()
                    boton.props("loading: false")
                auth.guardar_sesion(respuesta)
                ui.notify("Empresa creada. Bienvenida a tu portal.")
                ui.navigate.to("/portal/inicio")

            with ui.row().classes("acetato-escenario-acciones w-full"):
                boton = ui.button("Crear empresa", on_click=registrar).classes(
                    "acetato-boton-carga"
                )
                boton_enlace("Ya tengo cuenta", "/login", variante="secundario")


__all__ = ["enviar_registro", "pagina_registro"]
