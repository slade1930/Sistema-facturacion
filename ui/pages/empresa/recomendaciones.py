"""Recomendaciones de la empresa, calculadas por el modelo de ML."""

import asyncio
from typing import Any

from nicegui import ui

from components.acetato import estado_cargando, panel_vidrio
from components.dashboard.recomendaciones import recomendaciones
from components.forms import mostrar_error
from components.ml import (
    ALIAS_RECOMENDACIONES,
    motivo_no_disponible,
    rotulo_modelo,
    sin_evaluar,
)
from components.portal import montar_portal
from pages.empresa.inicio import agregar_recomendado, ids_carrito, leer_items
from state import auth


def consultar_estado(api: Any) -> Any:
    return api.get("/api/v1/ml/estado")


def consultar_recomendaciones(api: Any, producto_ids: list[int]) -> Any:
    """Endpoint del portal: nunca trae recomendaciones de otras empresas."""
    return api.get(
        "/api/v1/portal/ml/recomendaciones",
        params={
            "producto_ids": ",".join(str(pid) for pid in producto_ids),
            "n": 5,
        },
    )


def consultar_productos(api: Any) -> Any:
    return api.get("/api/v1/productos", params={"limite": 100})


@ui.page("/portal/recomendaciones")
async def pagina_recomendaciones() -> None:
    await auth.conectar()
    if not auth.exigir_sesion():
        return

    montar_portal(
        "Recomendaciones para tu empresa", ruta_activa="/portal/recomendaciones"
    )
    api = auth.cliente_portal()
    ui.label(
        "Productos que encajan con tus pedidos, sin incluir los que ya elegiste."
    ).classes("acetato-ayuda w-full")

    rotulo_zone = ui.column().classes("w-full")
    resultado_zone = ui.column().classes("w-full")
    with resultado_zone:
        estado_cargando(4)

    async def cargar() -> None:
        _ = api.client  # una sola conexión para las tres consultas
        try:
            estado, sugerencias, productos = await asyncio.gather(
                asyncio.to_thread(consultar_estado, api),
                asyncio.to_thread(consultar_recomendaciones, api, ids_carrito()),
                asyncio.to_thread(consultar_productos, api),
            )
        except Exception as error:
            rotulo_zone.clear()
            resultado_zone.clear()
            with resultado_zone:
                mostrar_error(resultado_zone, error)
            return

        modelo = sugerencias.get("modelo") if isinstance(sugerencias, dict) else None
        rotulo_zone.clear()
        with rotulo_zone:
            rotulo_modelo(estado, modelo, ALIAS_RECOMENDACIONES, sugerencia=True)

        resultado_zone.clear()
        with resultado_zone:
            if not isinstance(sugerencias, dict) or not sugerencias.get("evaluado"):
                sin_evaluar(
                    motivo_no_disponible(
                        sugerencias.get("resultado") if isinstance(sugerencias, dict) else {},
                        estado,
                        modelo,
                        ALIAS_RECOMENDACIONES,
                    ),
                    titulo="Recomendaciones no disponibles",
                )
                return
            with panel_vidrio(
                titulo="Para tu próximo pedido",
                ayuda="Tomamos en cuenta tus compras y lo que ya está en tu carrito.",
            ):
                recomendaciones(
                    sugerencias,
                    {
                        int(producto["id"]): str(producto.get("nombre") or "")
                        for producto in leer_items(productos)
                        if str(producto.get("id") or "").isdigit()
                    },
                    al_agregar=agregar_recomendado,
                )

    asyncio.create_task(cargar())


__all__ = [
    "consultar_estado",
    "consultar_productos",
    "consultar_recomendaciones",
    "pagina_recomendaciones",
]
