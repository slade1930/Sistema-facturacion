"""Revisión de anomalías del administrador, sin tocar el estado contable."""

import asyncio
from typing import Any

from nicegui import ui

from components.acetato import estado_cargando, estado_vacio, panel_vidrio
from components.admin import (
    cliente_admin,
    conectar_sesion,
    exigir_admin,
    montar_admin,
    tabla_admin,
)
from components.forms import boton_orquidea, mostrar_error, selector_orquidea
from components.ml import (
    ALIAS_ANOMALIAS,
    es_numero,
    motivo_no_disponible,
    numero_seguro,
    rotulo_modelo,
    sin_evaluar,
    texto_seguro,
)

ESTADOS_REVISION = {
    "": "Todas las revisiones",
    "pendiente": "Pendientes",
    "revisada_legitima": "Revisadas legítimas",
    "escalada": "Escaladas",
}
SOLO_SUGERENCIAS = {
    "true": "Solo sugerencias",
    "false": "Todas las facturas",
}
LIMITES = (("10", "10 por página"), ("20", "20 por página"), ("50", "50 por página"))

COLUMNAS = (
    {"name": "numero_serie", "label": "Número", "field": "numero_serie", "align": "left"},
    {"name": "fecha", "label": "Fecha", "field": "fecha", "align": "left"},
    {"name": "cliente_nombre", "label": "Cliente", "field": "cliente_nombre", "align": "left"},
    {"name": "total", "label": "Total", "field": "total", "align": "right", "dinero": True},
    {
        "name": "puntaje_anomalia",
        "label": "Puntaje",
        "field": "puntaje_anomalia",
        "align": "right",
    },
    {"name": "motivo_anomalia", "label": "Motivo", "field": "motivo_anomalia", "align": "left"},
    {"name": "estado_contable", "label": "Estado contable", "field": "estado_contable", "align": "left"},
    {"name": "revision_estado", "label": "Revisión", "field": "revision_estado", "align": "left"},
)


def consultar_estado(api: Any) -> Any:
    return api.get("/api/v1/ml/estado")


def consultar_anomalias(
    api: Any,
    *,
    limite: int,
    desplazamiento: int,
    estado_revision: str,
    solo_sugerencias: str,
) -> Any:
    parametros: dict[str, Any] = {
        "limite": limite,
        "desplazamiento": desplazamiento,
        "solo_sugerencias": solo_sugerencias,
    }
    if estado_revision:
        parametros["estado_revision"] = estado_revision
    return api.get("/api/v1/admin/ml/anomalias", params=parametros)


def revisar(api: Any, factura_id: int, accion: str) -> Any:
    """Solo guarda la revisión: la conta no se modifica desde esta pantalla."""
    return api.post(
        f"/api/v1/admin/ml/anomalias/{factura_id}/revision", json={"accion": accion}
    )


def exportar(api: Any, formato: str) -> Any:
    return api.get(
        "/api/v1/admin/ml/anomalias/exportar", params={"formato": formato}
    )


def fila_visible(item: dict[str, Any]) -> dict[str, Any]:
    revision = item.get("revision") or {}
    if not isinstance(revision, dict):
        revision = {}
    return {
        "numero_serie": texto_seguro(item.get("numero_serie")),
        "fecha": texto_seguro(item.get("fecha")),
        "cliente_nombre": texto_seguro(item.get("cliente_nombre")),
        "total": numero_seguro(item.get("total")),
        "puntaje_anomalia": numero_seguro(item.get("puntaje_anomalia")),
        "motivo_anomalia": texto_seguro(item.get("motivo_anomalia"), "sin motivo"),
        "estado_contable": texto_seguro(item.get("estado_contable")),
        "revision_estado": texto_seguro(revision.get("estado"), "sin revisión"),
    }


@ui.page("/admin/ml/anomalias")
async def pagina_anomalias() -> None:
    await conectar_sesion()
    if not exigir_admin():
        return
    montar_admin("Anomalías sugeridas", ruta_activa="/admin/ml/anomalias")
    api = cliente_admin()
    cliente_ui = ui.context.client
    ui.label(
        "Facturas que el modelo sugiere revisar. La decisión contable sigue siendo tuya."
    ).classes("acetato-ayuda w-full")

    filtros = ui.row().classes("orq-filtros w-full items-end flex-wrap")
    with filtros:
        estado_revision = selector_orquidea(
            "Revisión", ESTADOS_REVISION, value="", buscar=False
        )
        solo_sugerencias = selector_orquidea(
            "Alcance", SOLO_SUGERENCIAS, value="true", buscar=False
        )
        por_pagina = selector_orquidea(
            "Por página", dict(LIMITES), value="20", buscar=False
        )

    with ui.row().classes("w-full orq-admin-acciones flex-wrap"):
        boton_orquidea("Buscar", lambda: asyncio.create_task(cargar()))
        boton_orquidea(
            "Descargar CSV",
            lambda: asyncio.create_task(descargar("csv")),
            variante="secundario",
        )
        boton_orquidea(
            "Descargar PDF",
            lambda: asyncio.create_task(descargar("pdf")),
            variante="secundario",
        )

    rotulo_zone = ui.column().classes("w-full")
    zona = ui.column().classes("w-full")
    pie = ui.row().classes("orq-paginacion w-full items-center")
    with zona:
        estado_cargando(5)

    desplazamiento = {"valor": 0}

    async def descargar(formato: str) -> None:
        try:
            contenido = await asyncio.to_thread(exportar, api, formato)
        except Exception:
            with cliente_ui:
                ui.notify("No se pudo preparar la descarga.", type="warning")
            return
        with cliente_ui:
            if isinstance(contenido, (bytes, bytearray)):
                ui.download(bytes(contenido), f"anomalias.{formato}")
            else:
                ui.notify("No se pudo preparar la descarga.", type="warning")

    async def aplicar_revision(factura_id: int, accion: str) -> None:
        try:
            await asyncio.to_thread(revisar, api, factura_id, accion)
        except Exception as error:
            zona.clear()
            with zona:
                mostrar_error(zona, error)
            return
        with cliente_ui:
            ui.notify("Revisión guardada.")
        await cargar()

    async def cargar() -> None:
        _ = api.client
        zona.clear()
        with zona:
            estado_cargando(5)
        try:
            estado, datos = await asyncio.gather(
                asyncio.to_thread(consultar_estado, api),
                asyncio.to_thread(
                    consultar_anomalias,
                    api,
                    limite=int(por_pagina.value or 20),
                    desplazamiento=desplazamiento["valor"],
                    estado_revision=str(estado_revision.value or ""),
                    solo_sugerencias=str(solo_sugerencias.value or "true"),
                ),
            )
        except Exception as error:
            rotulo_zone.clear()
            zona.clear()
            with zona:
                mostrar_error(zona, error)
            return

        rotulo_zone.clear()
        with rotulo_zone:
            rotulo_modelo(estado, None, ALIAS_ANOMALIAS, sugerencia=True)

        zona.clear()
        pie.clear()
        with zona:
            if not isinstance(datos, dict) or not datos.get("evaluado"):
                sin_evaluar(
                    motivo_no_disponible({}, estado, None, ALIAS_ANOMALIAS),
                    titulo="Anomalías no disponibles",
                )
                return
            items = [
                item for item in (datos.get("items") or []) if isinstance(item, dict)
            ]
            if not items:
                estado_vacio(
                    "No hay anomalías con estos filtros.",
                    "Prueba con otro estado de revisión o vuelve a mirar más tarde.",
                )
                return

            tabla_admin(
                list(COLUMNAS),
                [fila_visible(item) for item in items],
                row_key="numero_serie",
            )
            with panel_vidrio(titulo="Revisar sugerencias"):
                ui.label(
                    "Estas acciones no cambian el estado contable de la factura."
                ).classes("acetato-ayuda")
                with ui.column().classes("w-full gap-2"):
                    for item in items:
                        try:
                            factura_id = int(item.get("factura_id"))
                        except (TypeError, ValueError):
                            continue
                        revision = item.get("revision") or {}
                        nota = (
                            texto_seguro(revision.get("nota"), "")
                            if isinstance(revision, dict)
                            else ""
                        )
                        etiqueta = (
                            f"{texto_seguro(item.get('numero_serie'))}"
                            f" · {texto_seguro(item.get('cliente_nombre'))}"
                        )
                        if nota:
                            etiqueta += f" · {nota}"
                        ui.label(etiqueta).classes("acetato-ayuda")
                        with ui.row().classes("w-full flex-wrap gap-2"):
                            boton_orquidea(
                                "Marcar como revisada/legítima",
                                lambda fid=factura_id: asyncio.create_task(
                                    aplicar_revision(fid, "revisada_legitima")
                                ),
                                variante="primario",
                            )
                            boton_orquidea(
                                "Escalar",
                                lambda fid=factura_id: asyncio.create_task(
                                    aplicar_revision(fid, "escalada")
                                ),
                                variante="secundario",
                            )

        total = datos.get("total") if isinstance(datos, dict) else 0
        limite = datos.get("limite") if isinstance(datos, dict) else 20
        inicio = datos.get("desplazamiento") if isinstance(datos, dict) else 0
        total_num = float(total) if es_numero(total) else 0
        limite_num = int(float(limite)) if es_numero(limite) else 20
        inicio_num = int(float(inicio)) if es_numero(inicio) else 0
        hasta = min(inicio_num + limite_num, int(total_num))
        with pie:
            ui.label(
                f"Mostrando {inicio_num + 1 if hasta > inicio_num else 0}-{hasta} "
                f"de {int(total_num)}"
            ).classes("orq-resumen")
            anterior = boton_orquidea(
                "Anterior",
                lambda: (
                    desplazamiento.update(
                        valor=max(0, desplazamiento["valor"] - limite_num)
                    ),
                    asyncio.create_task(cargar()),
                )[1],
                variante="secundario",
            )
            if desplazamiento["valor"] == 0:
                anterior.disable()
            siguiente = boton_orquidea(
                "Siguiente",
                lambda: (
                    desplazamiento.update(valor=desplazamiento["valor"] + limite_num),
                    asyncio.create_task(cargar()),
                )[1],
                variante="secundario",
            )
            if hasta >= total_num:
                siguiente.disable()

    estado_revision.on_value_change(lambda evento: asyncio.create_task(cargar()))
    solo_sugerencias.on_value_change(lambda evento: asyncio.create_task(cargar()))
    por_pagina.on_value_change(lambda evento: asyncio.create_task(cargar()))
    asyncio.create_task(cargar())


__all__ = [
    "COLUMNAS",
    "consultar_anomalias",
    "consultar_estado",
    "exportar",
    "fila_visible",
    "pagina_anomalias",
    "revisar",
]
