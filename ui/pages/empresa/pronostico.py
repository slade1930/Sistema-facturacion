"""Pronóstico de la empresa sobre sus propios datos."""

import asyncio
from typing import Any

from nicegui import ui

from components.acetato import estado_cargando, segmentado
from components.forms import mostrar_error
from components.ml import (
    ALIAS_PRONOSTICO,
    pintar_pronostico,
    rotulo_modelo,
    sin_evaluar,
)
from components.portal import montar_portal
from components.selectores_ml import (
    consultar_opciones,
    motivo_pronostico,
    preparar_opciones,
    selector_categoria_producto,
)
from state import auth

HORIZONTES = (("3", "3 meses"), ("6", "6 meses"), ("12", "12 meses"))


def consultar_estado(api: Any) -> Any:
    return api.get("/api/v1/ml/estado")


def consultar_pronostico(api: Any, meses: int) -> Any:
    return api.get(
        "/api/v1/portal/ml/pronostico", params={"meses": meses}
    )


@ui.page("/portal/pronostico")
async def pagina_pronostico() -> None:
    await auth.conectar()
    if not auth.exigir_sesion():
        return

    montar_portal("Pronóstico de tus ingresos", ruta_activa="/portal/pronostico")
    api = auth.cliente_portal()
    ui.label("Una proyección de tus compras, calculada solo con tus datos.").classes(
        "acetato-ayuda w-full"
    )
    ui.label(
        "ⓘ Solo aparecen las categorías y los productos que tu empresa ha pedido."
    ).classes("acetato-ayuda w-full")

    horizonte = {"valor": "6"}
    with ui.row().classes("orq-filtros w-full items-end flex-wrap"):
        selector = selector_categoria_producto()
        segmentado(
            list(HORIZONTES),
            horizonte["valor"],
            lambda clave: (
                horizonte.update(valor=clave),
                asyncio.create_task(cargar()),
            )[1],
            etiqueta="Horizonte",
        )

    rotulo_zone = ui.column().classes("w-full")
    resultado_zone = ui.column().classes("w-full")
    with resultado_zone:
        estado_cargando(4)

    async def cargar() -> None:
        _ = api.client
        rotulo_zone.clear()
        resultado_zone.clear()
        with resultado_zone:
            estado_cargando(4)

        try:
            estado, pronostico = await asyncio.gather(
                asyncio.to_thread(consultar_estado, api),
                asyncio.to_thread(
                    consultar_pronostico, api, int(horizonte["valor"])
                ),
            )
        except Exception as error:
            resultado_zone.clear()
            with resultado_zone:
                mostrar_error(resultado_zone, error)
            return

        modelo = pronostico.get("modelo") if isinstance(pronostico, dict) else None
        with rotulo_zone:
            rotulo_modelo(estado, modelo, ALIAS_PRONOSTICO, sugerencia=True)

        resultado_zone.clear()
        with resultado_zone:
            if not isinstance(pronostico, dict) or not pronostico.get("evaluado"):
                sin_evaluar(
                    motivo_pronostico(
                        pronostico.get("resultado")
                        if isinstance(pronostico, dict)
                        else {},
                        estado,
                        modelo,
                        ALIAS_PRONOSTICO,
                    ),
                    titulo="Pronóstico no disponible",
                )
                return
            pintar_pronostico(
                pronostico.get("resultado"), titulo="Ingresos proyectados"
            )

    async def inicializar() -> None:
        try:
            opciones = await asyncio.to_thread(consultar_opciones, api)
        except Exception:
            opciones = {}
        selector["aplicar"](preparar_opciones(opciones))
        await cargar()

    asyncio.create_task(inicializar())


__all__ = [
    "consultar_estado",
    "consultar_pronostico",
    "pagina_pronostico",
]
