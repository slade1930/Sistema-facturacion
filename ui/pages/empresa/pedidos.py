"""Pedidos propios de la empresa con filtros, exportación y detalle real."""

import asyncio
from typing import Any

from nicegui import ui

from components.cliente import detalle_pedido
from components.dashboard import (
    botones_exportar,
    columna,
    dashboard,
    estado_vacio_dashboard,
    esqueleto_dashboard,
    tabla_dashboard,
    tarjeta,
)
from components.dashboard.formatos import moneda
from components.forms import (
    boton_enlace,
    boton_orquidea,
    campo_orquidea,
    mostrar_error,
    selector_orquidea,
)
from components.formato_fecha import fecha_hora
from state import auth
from state.cliente_api import ErrorApi


COLUMNAS = (
    columna("id", "Pedido"),
    columna("fecha_creacion", "Fecha y hora del pedido"),
    columna("estado", "Estado"),
    columna("total_estimado", "Total", tipo="moneda", alineacion="right"),
    columna("factura", "Factura"),
)


def consultar(api: Any, limite: int = 50, estado: str | None = None) -> dict[str, Any]:
    parametros: dict[str, Any] = {"limite": limite}
    if estado:
        parametros["estado"] = estado
    return api.get("/api/v1/pedidos", params=parametros)


def obtener_detalle(api: Any, pedido_id: int) -> dict[str, Any]:
    return api.get(f"/api/v1/pedidos/{pedido_id}")


@ui.page("/portal/pedidos")
async def pagina_pedidos_empresa() -> None:
    await auth.conectar()
    if not auth.exigir_sesion():
        return
    with dashboard(
        "Mis pedidos",
        ruta_activa="/portal/pedidos",
        subtitulo="Consulta cada pedido y su factura cuando ya esté emitida.",
        migas=(("Mi portal", "/portal/inicio"), ("Pedidos", None)),
        rol="empresa",
    ):
        api = auth.cliente_portal()
        mensajes = ui.column().classes("w-full")
        with ui.element("div").classes("db-forma w-full"):
            with ui.element("div").classes("db-forma__filtros w-full"):
                busqueda = campo_orquidea(
                    "Buscar pedido", placeholder="Número de pedido"
                ).classes("db-campo")
                estado = selector_orquidea(
                    "Estado",
                    {
                        "": "Todos",
                        "pendiente": "Pendiente",
                        "en_proceso": "En proceso",
                        "completado": "Completado",
                        "anulado": "Anulado",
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

        with tarjeta("Historial de pedidos", columna=12):
            tabla_contenedor = ui.element("div").classes("w-full")
            with tabla_contenedor:
                esqueleto_dashboard(1)
        with tarjeta("Detalle del pedido", columna=12):
            detalle = ui.element("div").classes("w-full")
            ui.label("Elige un pedido para ver sus líneas.").classes("db-card__subtitulo")

        cache: list[dict[str, Any]] = []

        def desde_tabla(evento: Any) -> None:
            seleccionados = getattr(evento, "selection", None) or []
            if not seleccionados:
                return
            identificador = seleccionados[0].get("pedido_id")
            if identificador is not None:
                asyncio.create_task(al_seleccionar(int(identificador)))

        def filas_visibles() -> list[dict[str, Any]]:
            consulta = (busqueda.value or "").strip().lstrip("#").lower()
            filas: list[dict[str, Any]] = []
            for pedido in cache:
                if consulta and consulta not in str(pedido.get("id") or "").lower():
                    continue
                filas.append(
                    {
                        "id": f"#{pedido.get('id')}",
                        "pedido_id": pedido.get("id"),
                        "fecha_creacion": fecha_hora(pedido.get("fecha_creacion")),
                        "estado": str(pedido.get("estado") or ""),
                        "total_estimado": pedido.get("total_estimado"),
                        "factura": (
                            f"#{pedido['factura_generada_id']}"
                            if pedido.get("factura_generada_id")
                            else "—"
                        ),
                        "factura_id": pedido.get("factura_generada_id"),
                    }
                )
            return filas

        def pintar(pedidos: list[dict[str, Any]]) -> None:
            tabla_contenedor.clear()
            if not pedidos:
                with tabla_contenedor:
                    estado_vacio_dashboard(
                        "Todavía no tienes pedidos.",
                        "Cuando compres, aparecerán acá.",
                        icono="local_shipping",
                    )
                return
            filas = filas_visibles()
            with tabla_contenedor:
                with ui.element("div").classes("db-lista-facturas w-full"):
                    for fila in filas:
                        with ui.element("article").classes("db-fila-factura w-full"):
                            with ui.row().classes("db-fila-factura__cabecera w-full"):
                                ui.label(fila["id"]).classes("db-card__titulo")
                                ui.button(
                                    "Ver detalle",
                                    icon="visibility",
                                    on_click=lambda pedido_id=fila[
                                        "pedido_id"
                                    ]: asyncio.create_task(al_seleccionar(pedido_id)),
                                ).classes("db-boton-suave")
                            with ui.row().classes("db-fila-factura__datos w-full"):
                                ui.label(fila["fecha_creacion"]).classes(
                                    "db-card__subtitulo"
                                )
                                ui.label(fila["estado"]).classes("db-card__subtitulo")
                                ui.label(moneda(fila["total_estimado"])).classes(
                                    "db-precio"
                                )
                                ui.label(f"Factura {fila['factura']}").classes(
                                    "db-card__subtitulo"
                                )
                with ui.expansion("Ver tabla completa", icon="table_rows").classes(
                    "w-full"
                ):
                    tabla_dashboard(
                        filas,
                        COLUMNAS,
                        row_key="id",
                        pagination=10,
                        seleccion=desde_tabla,
                    )
                botones_exportar("mis_pedidos", filas, COLUMNAS)

        async def al_seleccionar(pedido_id: int) -> None:
            detalle.clear()
            with detalle:
                esqueleto_dashboard(1)
            try:
                pedido = await asyncio.to_thread(obtener_detalle, api, int(pedido_id))
            except ErrorApi as error:
                detalle.clear()
                mostrar_error(detalle, error)
                return
            except Exception:
                detalle.clear()
                with detalle:
                    ui.label(
                        "No pudimos cargar el detalle del pedido."
                    ).classes("orq-error")
                return
            detalle.clear()
            with detalle:
                detalle_pedido(pedido)
                if pedido.get("factura_generada_id"):
                    boton_enlace(
                        "Ver factura",
                        f"/portal/factura-detalle?factura_id={pedido['factura_generada_id']}",
                    )

        async def cargar() -> None:
            mensajes.clear()
            try:
                datos = await asyncio.to_thread(
                    consultar, api, 100, (estado.value or None)
                )
            except ErrorApi as error:
                tabla_contenedor.clear()
                mostrar_error(mensajes, error)
                return
            except Exception:
                tabla_contenedor.clear()
                with mensajes:
                    ui.label("No pudimos cargar tus pedidos.").classes("orq-error")
                return
            cache.clear()
            cache.extend(list(datos.get("items") or []))
            pintar(cache)

        async def limpiar() -> None:
            busqueda.value = ""
            estado.value = ""
            busqueda.update()
            estado.update()
            await cargar()

        busqueda.on("keydown.enter", lambda *args: asyncio.create_task(cargar()))
        estado.on_value_change(lambda *args: asyncio.create_task(cargar()))

        asyncio.create_task(cargar())


__all__ = ["consultar", "obtener_detalle", "pagina_pedidos_empresa"]
