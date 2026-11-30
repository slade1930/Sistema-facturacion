"""Detalle y PDF de una factura propia; etapa B con diseño db-*."""

import asyncio
from typing import Any

from nicegui import ui

from components.cliente import documento_cliente
from components.dashboard import (
    dashboard,
    estado_vacio_dashboard,
    esqueleto_dashboard,
    tabla_dashboard,
)
from components.dashboard.formatos import fecha_hora, moneda
from components.forms import boton_enlace, boton_orquidea, mostrar_error
from pages.facturacion.detalle import COLUMNAS_LINEAS
from state import auth
from state.cliente_api import ErrorApi


def obtener(api: Any, factura_id: int) -> dict[str, Any]:
    return api.get(f"/api/v1/facturas/{factura_id}")


def descargar_pdf(api: Any, factura_id: int) -> bytes:
    return api.get(f"/api/v1/facturas/{factura_id}/pdf")


@ui.page("/portal/factura-detalle")
async def pagina_factura_detalle_empresa(
    factura_id: int | None = None, confirmada: str | None = None
) -> None:
    await auth.conectar()
    if not auth.exigir_sesion():
        return
    with dashboard(
        "Detalle de mi factura",
        ruta_activa="/portal/facturas",
        subtitulo="Consulta y descarga una factura de tu empresa.",
        migas=(("Mis facturas", "/portal/facturas"), ("Detalle", None)),
        rol="empresa",
    ):
        api = auth.cliente_portal()
        mensajes = ui.column().classes("w-full")
        aviso = ui.element("div").classes("w-full")
        resultado = ui.element("div").classes("w-full")
        if str(confirmada) in ("1", "true", "True"):
            with aviso:
                ui.label("Compra confirmada. Tu factura ya está lista.").classes(
                    "db-aviso"
                )
        if factura_id is None:
            with resultado:
                estado_vacio_dashboard(
                    "Elige una factura desde tu historial.",
                    "Solo puedes ver las facturas de tu empresa.",
                    icono="receipt_long",
                )
                boton_enlace("Ver mis facturas", "/portal/facturas")
            return

        with resultado:
            esqueleto_dashboard(1)

        async def descargar(factura: dict[str, Any]) -> None:
            mensajes.clear()
            try:
                contenido = await asyncio.to_thread(
                    descargar_pdf, api, int(factura["id"])
                )
            except ErrorApi as error:
                mostrar_error(mensajes, error)
                return
            with mensajes:
                ui.download(
                    contenido,
                    f"factura-{factura.get('numero_serie') or factura['id']}.pdf",
                    media_type="application/pdf",
                )

        async def cargar() -> None:
            mensajes.clear()
            try:
                factura = await asyncio.to_thread(obtener, api, factura_id)
            except ErrorApi as error:
                resultado.clear()
                mostrar_error(mensajes, error)
                with resultado:
                    boton_enlace("Volver a mis facturas", "/portal/facturas")
                return
            except Exception:
                resultado.clear()
                with mensajes:
                    ui.label("No pudimos cargar la factura.").classes("orq-error")
                return
            resultado.clear()
            with resultado:
                documento_cliente(
                    str(factura.get("numero_serie") or f"Factura #{factura['id']}"),
                    (
                        ("Fecha y hora", fecha_hora(factura.get("fecha"))),
                        ("Empresa", str(factura.get("cliente_nombre") or "")),
                        ("Estado", str(factura.get("estado") or "")),
                        ("ITBMS", moneda(factura.get("itbms"))),
                    ),
                    total=factura.get("total"),
                    estado=factura.get("estado"),
                )
                lineas = list(factura.get("lineas") or [])
                if lineas:
                    tabla_dashboard(lineas, COLUMNAS_LINEAS, row_key="id", pagination=10)
                with ui.row().classes("db-acciones w-full"):
                    boton_orquidea(
                        "Descargar PDF",
                        lambda: asyncio.create_task(descargar(factura)),
                        variante="secundario",
                    ).classes("db-boton-suave")
                    boton_enlace(
                        "Volver a mis facturas", "/portal/facturas", variante="texto"
                    )

        asyncio.create_task(cargar())


__all__ = ["descargar_pdf", "obtener", "pagina_factura_detalle_empresa"]
