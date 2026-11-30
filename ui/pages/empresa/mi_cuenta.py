"""Datos y clave de la cuenta de la empresa, con diseño db-*."""

import asyncio
from typing import Any

from nicegui import ui

from components.cliente import documento_cliente
from components.dashboard import dashboard, estado_vacio_dashboard, esqueleto_dashboard
from components.forms import boton_enlace, boton_orquidea, mostrar_error
from components.portal import salir
from state import auth
from state.cliente_api import ErrorApi

SECTORES = auth.SECTORES


def consultar(api: Any) -> dict[str, Any]:
    return api.get("/api/v1/auth/yo")


@ui.page("/portal/mi-cuenta")
async def pagina_mi_cuenta() -> None:
    await auth.conectar()
    if not auth.exigir_sesion():
        return
    with dashboard(
        "Mi cuenta",
        ruta_activa="/portal/mi-cuenta",
        subtitulo="Datos de tu empresa y acceso a la seguridad de la cuenta.",
        migas=(("Mi portal", "/portal/inicio"), ("Mi cuenta", None)),
        rol="empresa",
    ):
        api = auth.cliente_portal()
        mensajes = ui.element("div").classes("w-full")
        resultado = ui.element("div").classes("w-full")
        with resultado:
            esqueleto_dashboard(1)

        async def cargar() -> None:
            mensajes.clear()
            try:
                datos = await asyncio.to_thread(consultar, api)
            except ErrorApi as error:
                resultado.clear()
                mostrar_error(mensajes, error)
                return
            except Exception:
                resultado.clear()
                with mensajes:
                    ui.label("No pudimos cargar tu cuenta.").classes("orq-error")
                return
            empresa = datos.get("empresa") or {}
            resultado.clear()
            if not empresa:
                with resultado:
                    estado_vacio_dashboard(
                        "Tu cuenta no tiene una empresa asociada.",
                        "Si eres administrador, usa la interfaz de facturación.",
                        icono="business",
                    )
                return
            campos = [
                ("RUC", empresa.get("ruc")),
                ("Sucursal", empresa.get("sucursal") or "—"),
                ("Sector", SECTORES.get(str(empresa.get("sector") or ""), "—")),
                ("Cuenta", f"#{datos.get('cuenta_id') or ''}"),
            ]
            if datos.get("debe_cambiar_clave"):
                campos.append(("Aviso", "Debes actualizar tu contraseña."))
            with resultado:
                documento_cliente(
                    str(empresa.get("nombre") or "Datos de la empresa"), campos
                )
                with ui.row().classes("db-acciones w-full"):
                    boton_enlace(
                        "Cambiar contraseña", "/portal/cambiar-clave", variante="secundario"
                    ).classes("db-boton-suave")
                    boton_orquidea("Salir", salir, variante="texto").classes(
                        "db-boton-suave"
                    )

        asyncio.create_task(cargar())


__all__ = ["consultar", "pagina_mi_cuenta"]
