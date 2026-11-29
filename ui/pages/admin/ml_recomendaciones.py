"""Recomendaciones globales del administrador, filtradas por backend.

Solo cambia la capa visual: se mantienen los filtros (incluido ``use-chips``),
los parámetros enviados al backend y las tarjetas con razón y origen legibles.
"""

import asyncio
from typing import Any

from nicegui import ui

from components.admin import cliente_admin, conectar_sesion, exigir_admin
from components.dashboard import (
    badge_texto,
    dashboard,
    esqueleto_dashboard,
    estado_vacio_dashboard,
    kpi,
    sello_evaluado,
    tarjeta,
)
from components.forms import boton_orquidea, mostrar_error, selector_orquidea
from components.ml import (
    ALIAS_RECOMENDACIONES,
    motivo_no_disponible,
    rotulo_modelo,
    texto_seguro,
)
from components.selectores_ml import (
    consultar_opciones,
    indice_productos,
    opciones_empresas,
    opciones_excluir,
    parametros_empresa,
    preparar_opciones,
    recomendaciones_admin,
)
from state import auth

CANTIDADES = (("5", "5 sugerencias"), ("10", "10 sugerencias"))


def consultar_estado(api: Any) -> Any:
    return api.get("/api/v1/ml/estado")


def consultar_productos(api: Any) -> Any:
    return api.get("/api/v1/productos", params={"limite": 100})


def consultar_recomendaciones(
    api: Any,
    *,
    empresa_id: int | None,
    sector: str,
    producto_ids: list[int],
    n: int,
) -> Any:
    parametros: dict[str, Any] = {"n": n}
    if empresa_id is not None:
        parametros["empresa_id"] = empresa_id
    if sector:
        parametros["sector"] = sector
    if producto_ids:
        parametros["producto_ids"] = ",".join(str(pid) for pid in producto_ids)
    return api.get("/api/v1/admin/ml/recomendaciones", params=parametros)


def ids_de(valor: Any) -> list[int]:
    texto = texto_seguro(valor, "")
    return [
        int(parte)
        for parte in texto.replace(" ", "").split(",")
        if parte.isdigit()
    ]


def empresa_de(valor: Any) -> int | None:
    """Solo las empresas del catálogo; ``nueva:`` nunca tiene ID."""
    return parametros_empresa(valor)["empresa_id"]


@ui.page("/admin/ml/recomendaciones")
async def pagina_recomendaciones_admin() -> None:
    await conectar_sesion()
    if not exigir_admin():
        return
    api = cliente_admin()

    with dashboard(
        "Recomendaciones",
        ruta_activa="/admin/ml/recomendaciones",
        subtitulo="Sugerencias automáticas para la operación; el backend filtra stock y estado.",
        migas=(("Panel", "/admin/panel"), ("ML", "/admin/ml"), ("Recomendaciones", None)),
        rol="admin",
    ):
        with ui.element("div").classes("db-ml w-full"):
            mensajes = ui.element("div").classes("w-full")
            ui.label(
                "ⓘ Elige una empresa o una empresa nueva de sector; excluye lo que ya cubriste."
            ).classes("db-card__subtitulo w-full")

            with tarjeta("Filtros", columna=12):
                with ui.row().classes("orq-filtros w-full items-end flex-wrap"):
                    empresa = selector_orquidea(
                        "Empresa", {"": "Todas las empresas"}, value="", buscar=True
                    )
                    excluidos = selector_orquidea(
                        "Productos a excluir",
                        {},
                        value=[],
                        multiple=True,
                        buscar=True,
                        classes="w-full",
                    )
                    excluidos.props("use-chips")
                    cantidad = selector_orquidea(
                        "Cantidad", dict(CANTIDADES), value="5", buscar=False
                    )
                    boton_orquidea(
                        "Ver recomendaciones", lambda: asyncio.create_task(cargar())
                    )

            rotulo_zone = ui.element("div").classes("w-full")
            cifras_zone = ui.element("div").classes("db-grilla w-full")
            resultado_zone = ui.element("div").classes("w-full")
            with resultado_zone:
                esqueleto_dashboard(1)

            async def cargar() -> None:
                _ = api.client
                seleccion_empresa = parametros_empresa(empresa.value)
                producto_ids = ids_de(",".join(str(valor) for valor in excluidos.value or []))
                rotulo_zone.clear()
                resultado_zone.clear()
                cifras_zone.clear()
                with resultado_zone:
                    esqueleto_dashboard(1)
                try:
                    estado, sugerencias, opciones, catalogo = await asyncio.gather(
                        asyncio.to_thread(consultar_estado, api),
                        asyncio.to_thread(
                            consultar_recomendaciones,
                            api,
                            empresa_id=seleccion_empresa["empresa_id"],
                            sector=str(seleccion_empresa["sector"] or ""),
                            producto_ids=producto_ids,
                            n=int(cantidad.value or 5),
                        ),
                        asyncio.to_thread(consultar_opciones, api),
                        asyncio.to_thread(consultar_productos, api),
                    )
                except Exception as error:
                    resultado_zone.clear()
                    with resultado_zone:
                        mostrar_error(resultado_zone, error)
                    return

                preparadas = preparar_opciones(opciones)
                empresa_actual = str(empresa.value or "")
                opciones_empresa = opciones_empresas(preparadas, auth.SECTORES)
                empresa.set_options(
                    opciones_empresa,
                    value=empresa_actual if empresa_actual in opciones_empresa else "",
                )
                excluidos_actuales = [str(valor) for valor in excluidos.value or []]
                opciones_producto = opciones_excluir(preparadas)
                excluidos.set_options(
                    opciones_producto,
                    value=[
                        valor for valor in excluidos_actuales if valor in opciones_producto
                    ],
                )
                indice = indice_productos(preparadas, catalogo)

                modelo = sugerencias.get("modelo") if isinstance(sugerencias, dict) else None
                evaluado = (
                    isinstance(sugerencias, dict) and bool(sugerencias.get("evaluado"))
                )
                with rotulo_zone, tarjeta("Fuente del modelo", columna=12):
                    rotulo_modelo(
                        estado, modelo, ALIAS_RECOMENDACIONES, sugerencia=True
                    )
                    sello_evaluado(evaluado, modelo)

                items = []
                if isinstance(sugerencias, dict):
                    resultado = sugerencias.get("resultado") or {}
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
                    kpi(
                        "Excluidos",
                        len(producto_ids),
                        icono="filter_alt_off",
                        pie="Según los filtros",
                        mostrar_variacion=False,
                    )

                with resultado_zone, tarjeta(
                    "Productos sugeridos",
                    "Cada tarjeta muestra la razón y el origen en texto legible.",
                    columna=12,
                    acciones=lambda: badge_texto(
                        f"{len(items)} sugerencias", tono="primario", icono="recommend"
                    ),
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
                    recomendaciones_admin(sugerencias, indice)

            asyncio.create_task(cargar())


__all__ = [
    "consultar_recomendaciones",
    "consultar_estado",
    "consultar_productos",
    "empresa_de",
    "ids_de",
    "pagina_recomendaciones_admin",
]
