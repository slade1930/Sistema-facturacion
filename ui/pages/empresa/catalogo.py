"""Catálogo filtrado por sector para la empresa, con el diseño del portal."""

import asyncio
from typing import Any

from nicegui import ui

from components.cliente import tarjeta_oferta, tarjeta_producto
from components.dashboard import (
    dashboard,
    estado_vacio_dashboard,
    esqueleto_dashboard,
    tarjeta,
)
from components.forms import (
    boton_enlace,
    boton_orquidea,
    campo_orquidea,
    mostrar_error,
    notificar,
    selector_orquidea,
)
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
    with dashboard(
        "Catálogo de mi sector",
        ruta_activa="/portal/catalogo",
        subtitulo="Productos reales disponibles para tu empresa.",
        migas=(("Mi portal", "/portal/inicio"), ("Catálogo", None)),
        rol="empresa",
    ):
        api = auth.cliente_portal()

        mensajes = ui.column().classes("w-full")
        with ui.element("div").classes("db-forma w-full"):
            with ui.element("div").classes("db-forma__filtros w-full"):
                busqueda = campo_orquidea(
                    "Buscar producto", placeholder="Nombre o SKU"
                ).classes("db-campo")
                categoria = selector_orquidea(
                    "Categoría", {"": "Todas"}, value=""
                ).classes("db-campo")
            with ui.element("div").classes("db-forma__acciones w-full"):
                boton_orquidea("Buscar", lambda: asyncio.create_task(filtrar()))
                boton_orquidea(
                    "Limpiar",
                    lambda: asyncio.create_task(limpiar()),
                    variante="secundario",
                )
                boton_enlace("Ver carrito", "/portal/carrito", variante="texto")

        ofertas = ui.column().classes("w-full")
        productos = ui.element("div").classes("db-grilla w-full")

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
            ofertas.clear()
            descuentos = [
                producto
                for producto in datos
                if float(producto.get("descuento_pct") or 0) > 0
            ]
            descuentos.sort(
                key=lambda producto: float(producto.get("descuento_pct") or 0),
                reverse=True,
            )
            sector = str(
                (auth.datos_usuario().get("empresa") or {}).get("sector") or ""
            )
            if descuentos:
                with ofertas:
                    with tarjeta(
                        "Ofertas del sector",
                        f"{len(descuentos)} productos con descuento"
                        + (f" · {sector}" if sector else ""),
                    ):
                        with ui.element("div").classes("db-ofertas grid gap-2 w-full"):
                            for producto in descuentos[:4]:
                                tarjeta_oferta(
                                    producto,
                                    envases=opciones_empaque(producto),
                                    al_elegir=lambda elegido, envase: agregar(
                                        elegido, 1.0, envase
                                    ),
                                )
            if not datos:
                with productos:
                    estado_vacio_dashboard(
                        "No hay productos con esos filtros.",
                        "Prueba con otro nombre o categoría.",
                        icono="inventory_2",
                    )
                return
            with productos:
                ui.label(f"{len(datos)} productos disponibles").classes(
                    "db-card__subtitulo w-full"
                )
                for producto in datos:
                    ficha = tarjeta_producto(
                        producto,
                        al_agregar=agregar,
                        envases=opciones_empaque(producto),
                        disponible=bool(producto.get("estado_activo", True)),
                    )
                    ficha.classes("db-col-3")

        async def cargar() -> None:
            mensajes.clear()
            productos.clear()
            with productos:
                esqueleto_dashboard(3)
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

        async def limpiar() -> None:
            busqueda.value = ""
            categoria.value = ""
            busqueda.update()
            categoria.update()
            await filtrar()

        busqueda.on("keydown.enter", lambda *args: asyncio.create_task(filtrar()))
        categoria.on_value_change(lambda *args: asyncio.create_task(filtrar()))

        asyncio.create_task(cargar())


__all__ = ["listar_categorias", "listar_productos", "pagina_catalogo_empresa"]
