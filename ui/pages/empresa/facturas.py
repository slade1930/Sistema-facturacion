"""Facturas propias de la empresa con filtros, exportación y detalle real."""

import asyncio
from typing import Any

from nicegui import ui

from components.dashboard import (
    botones_exportar,
    columna,
    dashboard,
    estado_vacio_dashboard,
    esqueleto_dashboard,
    tabla_dashboard,
)
from components.dashboard.formatos import fecha
from components.forms import (
    boton_orquidea,
    campo_orquidea,
    mostrar_error,
    selector_orquidea,
)
from state import auth
from state.cliente_api import ErrorApi

COLUMNAS = [
    columna("numero_serie", "Número"),
    columna("fecha", "Fecha"),
    columna("cliente_nombre", "Empresa"),
    columna("total", "Total", alineacion="right"),
    columna("estado", "Estado"),
    columna("accion", "Acción"),
]

ACCION_FILA = """
<div>
  <a class="orq-boton orq-boton--texto acetato-campos-accion"
     :href="'/portal/factura-detalle?factura_id=' + props.value">Ver</a>
</div>
"""


def consultar(
    api: Any,
    limite: int = 50,
    estado: str | None = None,
    cliente: str | None = None,
) -> dict[str, Any]:
    parametros: dict[str, Any] = {"limite": limite}
    if estado:
        parametros["estado"] = estado
    if cliente:
        parametros["cliente"] = cliente
    return api.get("/api/v1/historial", params=parametros)


def filas_tabla(facturas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    filas: list[dict[str, Any]] = []
    for factura in facturas:
        filas.append(
            {
                "id": factura.get("id"),
                "numero_serie": str(factura.get("numero_serie") or "—"),
                "fecha": fecha(factura.get("fecha")),
                "cliente_nombre": str(factura.get("cliente_nombre") or ""),
                "total": str(factura.get("total") or ""),
                "estado": str(factura.get("estado") or ""),
                "accion": factura.get("id"),
            }
        )
    return filas


@ui.page("/portal/facturas")
async def pagina_facturas_empresa() -> None:
    await auth.conectar()
    if not auth.exigir_sesion():
        return
    with dashboard(
        "Mis facturas",
        ruta_activa="/portal/facturas",
        subtitulo="Todas tus facturas con su estado y total real.",
        migas=(("Mi portal", "/portal/inicio"), ("Facturas", None)),
        rol="empresa",
    ):
        api = auth.cliente_portal()
        mensajes = ui.column().classes("w-full")
        with ui.element("div").classes("db-forma w-full"):
            with ui.element("div").classes("db-forma__filtros w-full"):
                numero = campo_orquidea(
                    "Número", placeholder="FAC-2026-0007"
                ).classes("db-campo")
                estado = selector_orquidea(
                    "Estado",
                    {
                        "": "Todos",
                        "emitida": "Emitida",
                        "pagada": "Pagada",
                        "anulada": "Anulada",
                        "en_revision": "En revisión",
                    },
                    value="",
                ).classes("db-campo")
            with ui.element("div").classes("db-forma__acciones w-full"):
                boton_orquidea("Buscar", lambda: asyncio.create_task(cargar()))
                boton_orquidea(
                    "Limpiar",
                    lambda: asyncio.create_task(limpiar()),
                    variante="secundario",
                )

        with ui.element("section").classes("db-card w-full"):
            ui.label("Historial de facturas").classes("db-card__titulo")
            tabla_contenedor = ui.element("div").classes("w-full")
            with tabla_contenedor:
                esqueleto_dashboard(1)

        cache: list[dict[str, Any]] = []

        def pintar(facturas: list[dict[str, Any]]) -> None:
            tabla_contenedor.clear()
            if not facturas:
                with tabla_contenedor:
                    estado_vacio_dashboard(
                        "Todavía no hay facturas.",
                        "Cuando compres, aparecerán acá.",
                        icono="receipt_long",
                    )
                return
            filas = filas_tabla(facturas)
            with tabla_contenedor:
                ui.label(f"{len(filas)} facturas disponibles").classes(
                    "db-card__subtitulo"
                )
                with ui.element("div").classes("db-lista-facturas w-full"):
                    for fila in filas:
                        with ui.element("article").classes("db-fila-factura w-full"):
                            with ui.row().classes("db-fila-factura__cabecera w-full"):
                                ui.label(fila["numero_serie"]).classes("db-card__titulo")
                                ui.link(
                                    "Ver",
                                    f"/portal/factura-detalle?factura_id={fila['id']}",
                                ).classes("db-boton-suave")
                            with ui.row().classes("db-fila-factura__datos w-full"):
                                ui.label(fila["fecha"]).classes("db-card__subtitulo")
                                ui.label(fila["cliente_nombre"]).classes(
                                    "db-card__subtitulo"
                                )
                                ui.label(fila["total"]).classes("db-precio")
                                ui.label(fila["estado"]).classes("db-card__subtitulo")
                with ui.expansion("Ver tabla completa", icon="table_rows").classes(
                    "w-full"
                ):
                    tablero = tabla_dashboard(
                        filas, COLUMNAS, row_key="id", pagination=10
                    )
                    if tablero is not None:
                        tablero.add_slot("body-cell-accion", ACCION_FILA)
                with ui.element("div").classes("db-acciones w-full"):
                    botones_exportar("mis_facturas", filas, COLUMNAS)

        async def cargar() -> None:
            mensajes.clear()
            try:
                datos = await asyncio.to_thread(
                    consultar,
                    api,
                    100,
                    (estado.value or None),
                    (numero.value or "").strip() or None,
                )
            except ErrorApi as error:
                tabla_contenedor.clear()
                mostrar_error(mensajes, error)
                return
            except Exception:
                tabla_contenedor.clear()
                with mensajes:
                    ui.label("No pudimos cargar tus facturas.").classes("orq-error")
                return
            cache.clear()
            cache.extend(list(datos.get("items") or []))
            pintar(cache)

        async def limpiar() -> None:
            numero.value = ""
            estado.value = ""
            numero.update()
            estado.update()
            await cargar()

        numero.on("keydown.enter", lambda *args: asyncio.create_task(cargar()))
        estado.on_value_change(lambda *args: asyncio.create_task(cargar()))

        asyncio.create_task(cargar())


__all__ = ["ACCION_FILA", "consultar", "filas_tabla", "pagina_facturas_empresa"]
