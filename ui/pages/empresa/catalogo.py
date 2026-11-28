"""Catálogo filtrado por sector para la empresa; etapa B."""

import asyncio
from typing import Any

from nicegui import ui

from components.acetato import (
    carpeta_ofertas,
    estado_cargando,
    estado_vacio,
    ficha_producto,
)
from components.forms import (
    boton_enlace,
    boton_orquidea,
    campo_orquidea,
    mostrar_error,
    notificar,
    selector_orquidea,
)
from components.portal import montar_portal
from pages.catalogo.catalogo import agregar_al_carrito, opciones_empaque
from state import auth
from state.cliente_api import ErrorApi
from state.sesion import actualizar_contador, sesion


def listar_categorias(api: Any) -> list[dict[str, Any]]:
    return api.get("/api/v1/categorias")


def listar_productos(
    api: Any, busqueda: str | None = None, categoria_id: int | None = None
) -> list[dict[str, Any]]:
    parametros: dict[str, Any] = {}
    if busqueda:
        parametros["busqueda"] = busqueda
    if categoria_id is not None:
        parametros["categoria_id"] = categoria_id
    return api.get("/api/v1/productos", params=parametros)


@ui.page("/portal/catalogo")
async def pagina_catalogo_empresa() -> None:
    await auth.conectar()
    if not auth.exigir_sesion():
        return
    montar_portal("Catálogo de mi sector", ruta_activa="/portal/catalogo")

    mensajes = ui.column().classes("w-full")
    carpeta_zone = ui.column().classes("w-full acetato-zona-ofertas")
    productos = ui.column().classes("w-full acetato-rejilla-productos")
    with ui.element("div").classes("orq-filtros w-full acetato-filtros"):
        busqueda = campo_orquidea("Buscar producto", placeholder="Nombre o SKU")
        categoria = selector_orquidea("Categoría", {"": "Todas"}, value="")

    def agregar(producto: dict[str, Any], cantidad: float, envase: str) -> None:
        if not producto.get("estado_activo", True):
            notificar("Este producto no está disponible.", tipo="warning")
            return
        if float(cantidad or 0) <= 0:
            notificar("Elige una cantidad mayor a cero.", tipo="warning")
            return
        if envase not in opciones_empaque(producto):
            notificar("Presentación no disponible para este producto.", tipo="warning")
            return
        agregar_al_carrito(sesion.carrito, producto, envase, float(cantidad))
        actualizar_contador(sesion.carrito)
        notificar("Producto añadido al carrito.")

    def pintar(datos: list[dict[str, Any]]) -> None:
        productos.clear()
        carpeta_zone.clear()
        sector = str((auth.datos_usuario().get("empresa") or {}).get("sector") or "")
        with carpeta_zone:
            carpeta_ofertas(datos, sector=sector)
        if not datos:
            with productos:
                estado_vacio(
                    "No hay productos con esos filtros.",
                    "Prueba con otro nombre o categoría.",
                )
            return
        for producto in datos:
            with productos:
                ficha_producto(
                    producto,
                    al_agregar=agregar,
                    envases=opciones_empaque(producto),
                    disponible=bool(producto.get("estado_activo", True)),
                )

    async def cargar() -> None:
        api = auth.cliente_portal()
        mensajes.clear()
        productos.clear()
        with productos:
            estado_cargando(3)
        try:
            categorias, datos = await asyncio.gather(
                asyncio.to_thread(listar_categorias, api),
                asyncio.to_thread(listar_productos, api),
            )
        except ErrorApi as error:
            productos.clear()
            mostrar_error(mensajes, error)
            return
        except Exception:
            productos.clear()
            with mensajes:
                ui.label("No pudimos cargar el catálogo. Inténtalo de nuevo.").classes(
                    "orq-error"
                )
            return
        opciones: dict[Any, str] = {"": "Todas"}
        for item in categorias:
            opciones[item["id"]] = str(item.get("nombre") or "")
        categoria.options = opciones
        categoria.update()
        pintar(datos)

    async def filtrar() -> None:
        seleccion = categoria.value
        id_categoria = int(seleccion) if seleccion not in (None, "") else None
        api = auth.cliente_portal()
        mensajes.clear()
        try:
            datos = await asyncio.to_thread(
                listar_productos,
                api,
                (busqueda.value or "").strip() or None,
                id_categoria,
            )
        except ErrorApi as error:
            mostrar_error(mensajes, error)
            return
        pintar(datos)

    busqueda.on("keydown.enter", lambda *args: asyncio.create_task(filtrar()))
    categoria.on_value_change(lambda *args: asyncio.create_task(filtrar()))
    with ui.row().classes("orq-barra-acciones w-full acetato-filtros-acciones"):
        boton_orquidea("Buscar", lambda: asyncio.create_task(filtrar()))
        boton_enlace("Ver carrito", "/portal/carrito", variante="secundario")

    asyncio.create_task(cargar())


__all__ = ["listar_categorias", "listar_productos", "pagina_catalogo_empresa"]
