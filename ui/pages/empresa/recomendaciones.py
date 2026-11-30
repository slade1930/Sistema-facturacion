"""Recomendaciones de la empresa, calculadas por el modelo de ML.

Solo cambia la presentación: se mantiene el endpoint del portal, el carrito y
el texto con razón y origen de cada sugerencia.
"""

import asyncio
from typing import Any

from nicegui import ui

from components.dashboard import (
    dashboard,
    esqueleto_dashboard,
    estado_vacio_dashboard,
    kpi,
    sello_evaluado,
    tarjeta,
)
from components.dashboard.recomendaciones import recomendaciones
from components.forms import mostrar_error
from components.ml import (
    ALIAS_RECOMENDACIONES,
    motivo_no_disponible,
    rotulo_modelo,
)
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

    api = auth.cliente_portal()
    with dashboard(
        "Recomendaciones para tu empresa",
        ruta_activa="/portal/recomendaciones",
        subtitulo="Productos que encajan con tus pedidos, sin incluir los que ya elegiste.",
        migas=(("Inicio", "/portal/inicio"), ("Recomendaciones", None)),
        rol="empresa",
    ):
        with ui.element("div").classes("db-ml w-full"):
            rotulo_zone = ui.element("div").classes("w-full")
            cifras_zone = ui.element("div").classes("db-grilla w-full")
            resultado_zone = ui.element("div").classes("w-full")
            with resultado_zone:
                esqueleto_dashboard(1)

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
                evaluado = isinstance(sugerencias, dict) and bool(
                    sugerencias.get("evaluado")
                )
                rotulo_zone.clear()
                with rotulo_zone, tarjeta("Fuente del modelo", columna=12):
                    rotulo_modelo(
                        estado, modelo, ALIAS_RECOMENDACIONES, sugerencia=True
                    )
                    sello_evaluado(evaluado, modelo)

                items = []
                if isinstance(sugerencias, dict):
                    resultado = sugerencias.get("resultado") or {}
                    if isinstance(resultado, dict):
                        items = [
                            item
                            for item in (resultado.get("recomendaciones") or [])
                            if isinstance(item, dict)
                        ]
                with cifras_zone:
                    kpi(
                        "Productos sugeridos",
                        len(items),
                        icono="recommend",
                        pie="Sugerencia automática",
                        mostrar_variacion=False,
                    )

                resultado_zone.clear()
                with resultado_zone, tarjeta(
                    "Para tu próximo pedido",
                    "Tomamos en cuenta tus compras y lo que ya está en tu carrito.",
                    columna=12,
                ):
                    if not evaluado:
                        estado_vacio_dashboard(
                            "Recomendaciones no disponibles",
                            motivo_no_disponible(
                                sugerencias.get("resultado")
                                if isinstance(sugerencias, dict)
                                else {},
                                estado,
                                modelo,
                                ALIAS_RECOMENDACIONES,
                            ),
                            icono="recommend",
                        )
                        return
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
