"""Pronóstico del administrador, global o por categoría y producto."""

import asyncio
from typing import Any

from nicegui import ui

from components.acetato import estado_cargando, segmentado
from components.admin import cliente_admin, conectar_sesion, exigir_admin, montar_admin
from components.forms import boton_orquidea, mostrar_error
from components.ml import (
    ALIAS_PRONOSTICO,
    pintar_pronostico,
    rotulo_modelo,
    sin_evaluar,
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
    montar_admin("Pronóstico de ingresos", ruta_activa="/admin/ml/pronostico")
    api = cliente_admin()
    ui.label(
        "Proyección calculada sobre los datos de la operación. "
        "Puedes acotarla por categoría y producto."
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
        boton_orquidea("Consultar", lambda: asyncio.create_task(cargar()))

    rotulo_zone = ui.column().classes("w-full")
    resultado_zone = ui.column().classes("w-full")
    with resultado_zone:
        estado_cargando(4)

    async def cargar() -> None:
        _ = api.client
        _, producto_id = selector["seleccion"]()
        rotulo_zone.clear()
        resultado_zone.clear()
        with resultado_zone:
            estado_cargando(4)
        try:
            estado, pronostico = await asyncio.gather(
                asyncio.to_thread(consultar_estado, api),
                asyncio.to_thread(
                    consultar_pronostico,
                    api,
                    int(horizonte["valor"]),
                    producto_id,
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
            resultado = pronostico.get("resultado")
            if isinstance(resultado, dict):
                nivel = texto_seguro(resultado.get("nivel"), "")
                if nivel:
                    ui.label(f"Nivel: {nivel}").classes("acetato-ayuda")
                if resultado.get("producto_id") is not None:
                    ui.label(
                        f"Producto: {selector['etiqueta_producto']()}"
                    ).classes("acetato-ayuda")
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
    "id_producto",
    "pagina_pronostico_admin",
]
