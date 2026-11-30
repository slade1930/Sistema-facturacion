"""Pronóstico del administrador, global o por categoría y producto.

La vista usa gráfica de área y tabla local del sistema de diseño; los filtros,
el centinela ``TODOS_PRODUCTOS`` y el endpoint no cambian.
"""

import asyncio
from typing import Any

from nicegui import ui

from components.admin import cliente_admin, conectar_sesion, exigir_admin
from components.dashboard import (
    area_pronostico,
    columna,
    dashboard,
    esqueleto_dashboard,
    estado_vacio_dashboard,
    kpi,
    sello_evaluado,
    tabla_dashboard,
    tarjeta,
)
from components.forms import boton_orquidea, mostrar_error, selector_orquidea
from components.ml import (
    ALIAS_PRONOSTICO,
    numero_seguro,
    rotulo_modelo,
    series_de,
    texto_seguro,
)
from components.selectores_ml import (
    consultar_opciones,
    motivo_pronostico,
    preparar_opciones,
    producto_id_de,
    selector_categoria_producto,
)

HORIZONTES = (("3", "3 meses"), ("6", "6 meses"), ("12", "12 meses"))
COLUMNAS_PRONOSTICO = (
    columna("periodo", "Período"),
    columna("valor", "Valor estimado", alineacion="right"),
)


def consultar_estado(api: Any) -> Any:
    return api.get("/api/v1/ml/estado")


def consultar_pronostico(api: Any, meses: int, producto_id: int | None) -> Any:
    parametros: dict[str, Any] = {"meses": meses}
    if producto_id is not None:
        parametros["producto_id"] = producto_id
    return api.get("/api/v1/admin/ml/pronostico", params=parametros)


def id_producto(valor: Any) -> int | None:
    """Compatibilidad con el selector anterior; ``Todos`` no envía ID."""
    return producto_id_de(valor)


@ui.page("/admin/ml/pronostico")
async def pagina_pronostico_admin() -> None:
    await conectar_sesion()
    if not exigir_admin():
        return
    api = cliente_admin()

    with dashboard(
        "Pronóstico de ingresos",
        ruta_activa="/admin/ml/pronostico",
        subtitulo="Proyección calculada sobre los datos de la operación.",
        migas=(("Panel", "/admin/panel"), ("ML", "/admin/ml"), ("Pronóstico", None)),
        rol="admin",
    ):
        with ui.element("div").classes("db-ml w-full"):
            mensajes = ui.element("div").classes("w-full")
            with tarjeta("Filtros", columna=12):
                with ui.row().classes("orq-filtros w-full items-end flex-wrap"):
                    selector = selector_categoria_producto()
                    periodo = selector_orquidea(
                        "Período",
                        dict(HORIZONTES),
                        value="6",
                        buscar=False,
                        on_change=lambda _: asyncio.create_task(cargar()),
                    )
                    boton_orquidea(
                        "Consultar", lambda: asyncio.create_task(cargar())
                    )

            rotulo_zone = ui.element("div").classes("w-full")
            cifras_zone = ui.element("div").classes("db-grilla w-full")
            resultado_zone = ui.element("div").classes("w-full")
            with resultado_zone:
                esqueleto_dashboard(1)

            async def cargar() -> None:
                _ = api.client
                _, producto_id = selector["seleccion"]()
                rotulo_zone.clear()
                resultado_zone.clear()
                cifras_zone.clear()
                with resultado_zone:
                    esqueleto_dashboard(1)
                try:
                    estado, pronostico = await asyncio.gather(
                        asyncio.to_thread(consultar_estado, api),
                        asyncio.to_thread(
                            consultar_pronostico,
                            api,
                            int(periodo.value or 6),
                            producto_id,
                        ),
                    )
                except Exception as error:
                    resultado_zone.clear()
                    with resultado_zone:
                        mostrar_error(resultado_zone, error)
                    return

                modelo = pronostico.get("modelo") if isinstance(pronostico, dict) else None
                evaluado = isinstance(pronostico, dict) and bool(pronostico.get("evaluado"))
                with rotulo_zone, tarjeta("Fuente del modelo", columna=12):
                    rotulo_modelo(estado, modelo, ALIAS_PRONOSTICO, sugerencia=True)
                    sello_evaluado(evaluado, modelo)

                with resultado_zone, tarjeta(
                    "Ingresos proyectados",
                    "Curva y detalle de los periodos estimados por el modelo.",
                    columna=12,
                ):
                    if not evaluado:
                        estado_vacio_dashboard(
                            "Pronóstico no disponible",
                            motivo_pronostico(
                                pronostico.get("resultado")
                                if isinstance(pronostico, dict)
                                else {},
                                estado,
                                modelo,
                                ALIAS_PRONOSTICO,
                            ),
                            icono="trending_up",
                        )
                        return
                    resultado = pronostico.get("resultado")
                    series = series_de(resultado)
                    if not series:
                        estado_vacio_dashboard(
                            "Todavía no hay periodos proyectados.",
                            "Prueba con otro horizonte o vuelve a mirar más tarde.",
                            icono="show_chart",
                        )
                        return

                    periodo_actual = texto_seguro(
                        (resultado or {}).get("nivel"), ""
                    ) if isinstance(resultado, dict) else ""
                    with cifras_zone:
                        kpi(
                            "Periodos proyectados",
                            len(series),
                            icono="calendar_month",
                            pie="Según el horizonte elegido",
                            mostrar_variacion=False,
                        )
                        kpi(
                            "Último valor estimado",
                            series[-1]["valor"],
                            icono="trending_up",
                            pie="Sugerencia automática",
                            mostrar_variacion=False,
                        )

                    if periodo_actual:
                        ui.label(f"Nivel: {periodo_actual}").classes(
                            "db-card__subtitulo"
                        )
                    if isinstance(resultado, dict) and resultado.get("producto_id") is not None:
                        ui.label(
                            f"Producto: {selector['etiqueta_producto']()}"
                        ).classes("db-card__subtitulo")

                    area_pronostico(
                        [punto["periodo"] for punto in series],
                        [punto["valor"] for punto in series],
                        titulo="Ingresos proyectados",
                        etiqueta="Pronóstico",
                    )
                    tabla_dashboard(
                        [
                            {
                                "periodo": punto["periodo"],
                                "valor": numero_seguro(punto["valor"]),
                            }
                            for punto in series
                        ],
                        COLUMNAS_PRONOSTICO,
                        row_key="periodo",
                        pagination=12,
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
    "id_producto",
    "pagina_pronostico_admin",
]
