"""Pronóstico de la empresa sobre sus propios datos.

Misma consulta y mismos selectores que antes; la presentación pasa al sistema
de dashboards con KPIs, tarjetas y estados vacíos accesibles.
"""

import asyncio
from typing import Any

from nicegui import ui

from components.acetato import segmentado
from components.dashboard import (
    dashboard,
    esqueleto_dashboard,
    estado_vacio_dashboard,
    sello_evaluado,
    tarjeta,
)
from components.forms import mostrar_error
from components.ml import (
    ALIAS_PRONOSTICO,
    pintar_pronostico,
    rotulo_modelo,
    series_de,
)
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

    api = auth.cliente_portal()
    with dashboard(
        "Pronóstico de tus ingresos",
        ruta_activa="/portal/pronostico",
        subtitulo="Una proyección de tus compras, calculada solo con tus datos.",
        migas=(("Inicio", "/portal/inicio"), ("Pronóstico", None)),
        rol="empresa",
    ):
        with ui.element("div").classes("db-ml w-full"):
            ui.label(
                "ⓘ Solo aparecen las categorías y los productos que tu empresa ha pedido."
            ).classes("db-card__subtitulo w-full")

            with tarjeta("Filtros", columna=12):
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

            rotulo_zone = ui.element("div").classes("w-full")
            resultado_zone = ui.element("div").classes("w-full")
            with resultado_zone:
                esqueleto_dashboard(1)

            async def cargar() -> None:
                _ = api.client
                rotulo_zone.clear()
                resultado_zone.clear()
                with resultado_zone:
                    esqueleto_dashboard(1)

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
                evaluado = isinstance(pronostico, dict) and bool(
                    pronostico.get("evaluado")
                )
                resultado = (
                    pronostico.get("resultado") if isinstance(pronostico, dict) else {}
                )
                with rotulo_zone, tarjeta("Fuente del modelo", columna=12):
                    rotulo_modelo(estado, modelo, ALIAS_PRONOSTICO, sugerencia=True)
                    sello_evaluado(evaluado, modelo)

                with resultado_zone, tarjeta(
                    "Ingresos proyectados",
                    "Curva calculada únicamente con los datos de tu empresa.",
                    columna=12,
                ):
                    if not evaluado:
                        estado_vacio_dashboard(
                            "Pronóstico no disponible",
                            motivo_pronostico(
                                resultado,
                                estado,
                                modelo,
                                ALIAS_PRONOSTICO,
                            ),
                            icono="trending_up",
                        )
                        return

                    series = series_de(resultado)
                    if not series:
                        estado_vacio_dashboard(
                            "Todavía no hay periodos proyectados.",
                            "Prueba con otro horizonte o vuelve a mirar más tarde.",
                            icono="show_chart",
                        )
                        return

                    pintar_pronostico(resultado, titulo="Ingresos proyectados")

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
