"""Revisión de anomalías del administrador, sin tocar el estado contable.

La revisión ya no recarga la bandeja: el botón muestra su propio indicador,
se confirma con una nota opcional y la fila se actualiza con la respuesta real
del backend (quién y cuándo).
"""

import asyncio
from datetime import datetime, timezone
from typing import Any

from nicegui import ui

from components.acetato import estado_cargando, estado_vacio, panel_vidrio
from components.admin import (
    cliente_admin,
    conectar_sesion,
    exigir_admin,
    fecha_hora,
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
from state.cliente_api import ErrorApi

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
    {"name": "fecha", "label": "Fecha factura", "field": "fecha", "align": "left"},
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
    {"name": "revisado_por", "label": "Revisado por", "field": "revisado_por", "align": "left"},
    {"name": "revisado_en", "label": "Revisado en", "field": "revisado_en", "align": "left"},
)

ETIQUETAS_ACCION = {
    "revisada_legitima": "revisada como legítima",
    "escalada": "escalada",
}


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


def revisar(api: Any, factura_id: int, accion: str, nota: str | None = None) -> Any:
    """Solo guarda la revisión: la conta no se modifica desde esta pantalla."""
    cuerpo: dict[str, Any] = {"accion": accion}
    if nota:
        cuerpo["nota"] = nota
    return api.post(
        f"/api/v1/admin/ml/anomalias/{factura_id}/revision", json=cuerpo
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
        "revisado_por": texto_seguro(revision.get("nombre_usuario"), "—"),
        "revisado_en": fecha_hora(revision.get("fecha")),
    }


def resumen_revision(item: dict[str, Any]) -> str:
    revision = item.get("revision") or {}
    if not isinstance(revision, dict) or not revision.get("estado"):
        return "Sin revisión todavía"
    estado = ETIQUETAS_ACCION.get(
        str(revision.get("estado")), str(revision.get("estado"))
    )
    quien = texto_seguro(revision.get("nombre_usuario"), "equipo")
    cuando = fecha_hora(revision.get("fecha"))
    return f"Revisada: {estado} · {quien} · {cuando}"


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
    tabla_zone = ui.column().classes("w-full")
    panel_zone = ui.column().classes("w-full")
    pie = ui.row().classes("orq-paginacion w-full items-center")
    with tabla_zone:
        estado_cargando(5)

    desplazamiento = {"valor": 0}
    estado_ui: dict[str, Any] = {"items": [], "ocupados": set(), "etiquetas": {}}
    pendiente: dict[str, Any] = {"factura_id": None, "accion": "", "botones": []}

    with ui.dialog() as dialogo, ui.card():
        ui.label("Confirmar revisión").classes("orq-titulo")
        ui.label(
            "Solo se registra tu decisión; el estado contable de la factura no cambia."
        ).classes("acetato-ayuda")
        nota = ui.input("Nota (opcional)").props("stack-label").classes("orq-campo")
        with ui.row().classes("w-full justify-end gap-2"):
            boton_orquidea("Cancelar", dialogo.close, variante="secundario")
            boton_orquidea(
                "Confirmar revisión",
                lambda: asyncio.create_task(confirmar_revision()),
            )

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

    def pintar_tabla() -> None:
        tabla_zone.clear()
        with tabla_zone:
            if not estado_ui["items"]:
                estado_vacio(
                    "No hay anomalías con estos filtros.",
                    "Prueba con otro estado de revisión o vuelve a mirar más tarde.",
                )
                return
            tabla_admin(
                list(COLUMNAS),
                [fila_visible(item) for item in estado_ui["items"]],
                row_key="numero_serie",
            )

    def abrir_dialogo(
        factura_id: int, accion: str, botones: list[Any]
    ) -> None:
        if factura_id in estado_ui["ocupados"]:
            return  # doble clic: una sola revisión por factura
        pendiente.update(
            factura_id=factura_id, accion=accion, botones=botones
        )
        nota.value = ""
        dialogo.open()

    async def confirmar_revision() -> None:
        dialogo.close()
        await aplicar_revision(
            pendiente["factura_id"],
            pendiente["accion"],
            str(nota.value or ""),
            pendiente["botones"],
        )

    async def aplicar_revision(
        factura_id: int, accion: str, texto_nota: str, botones: list[Any]
    ) -> None:
        if factura_id in estado_ui["ocupados"]:
            return
        estado_ui["ocupados"].add(factura_id)
        for boton in botones:
            boton.disable()
            boton.props("loading")
        try:
            actualizado = await asyncio.to_thread(
                revisar, api, factura_id, accion, texto_nota or None
            )
        except ErrorApi as error:
            with cliente_ui:
                if error.status_code == 404:
                    ui.notify(
                        "Esa factura ya no existe. Actualiza la bandeja.",
                        type="negative",
                    )
                elif error.status_code == 403:
                    ui.notify(
                        "No tienes permiso para revisar esta factura.",
                        type="negative",
                    )
                else:
                    ui.notify(
                        "No se pudo guardar la revisión. Intenta de nuevo.",
                        type="warning",
                    )
            return
        except Exception:
            with cliente_ui:
                ui.notify(
                    "No se pudo guardar la revisión. Intenta de nuevo.",
                    type="warning",
                )
            return
        finally:
            estado_ui["ocupados"].discard(factura_id)
            for boton in botones:
                boton.enable()
                boton.props("loading: false")

        items = list(estado_ui["items"])
        for indice, item in enumerate(items):
            try:
                if int(item.get("factura_id") or 0) == factura_id:
                    if isinstance(actualizado, dict):
                        items[indice] = actualizado
                    break
            except (TypeError, ValueError):
                continue
        if str(estado_revision.value or "") == "pendiente":
            items = [
                item
                for item in items
                if not (
                    isinstance(item.get("revision"), dict)
                    and item["revision"].get("estado")
                )
            ]
        estado_ui["items"] = items
        pintar_tabla()
        etiqueta = estado_ui["etiquetas"].get(factura_id)
        if etiqueta is not None:
            etiqueta.text = resumen_revision(
                next(
                    (
                        item
                        for item in items
                        if int(item.get("factura_id") or 0) == factura_id
                    ),
                    {
                        "revision": {
                            "estado": accion,
                            "nombre_usuario": "tú",
                            "fecha": datetime.now(timezone.utc).isoformat(),
                        }
                    },
                )
            )
        with cliente_ui:
            ui.notify(
                f"Revisión guardada: {ETIQUETAS_ACCION.get(accion, accion)}."
            )

    async def cargar() -> None:
        _ = api.client
        tabla_zone.clear()
        panel_zone.clear()
        pie.clear()
        with tabla_zone:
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
            tabla_zone.clear()
            with tabla_zone:
                mostrar_error(tabla_zone, error)
            return

        rotulo_zone.clear()
        with rotulo_zone:
            rotulo_modelo(estado, None, ALIAS_ANOMALIAS, sugerencia=True)

        estado_ui["items"] = [
            item for item in (datos.get("items") or []) if isinstance(item, dict)
        ] if isinstance(datos, dict) else []
        estado_ui["etiquetas"] = {}
        pintar_tabla()
        with panel_zone:
            if not estado_ui["items"]:
                return
            with panel_vidrio(titulo="Revisar sugerencias"):
                ui.label(
                    "Estas acciones no cambian el estado contable de la factura."
                ).classes("acetato-ayuda")
                with ui.column().classes("w-full gap-2"):
                    for item in estado_ui["items"]:
                        try:
                            factura_id = int(item.get("factura_id"))
                        except (TypeError, ValueError):
                            continue
                        etiqueta = ui.label(resumen_revision(item)).classes(
                            "acetato-ayuda"
                        )
                        estado_ui["etiquetas"][factura_id] = etiqueta
                        with ui.row().classes("w-full flex-wrap gap-2"):
                            grupo: dict[str, Any] = {"botones": []}

                            def abrir(
                                fid: int = factura_id,
                                accion: str = "revisada_legitima",
                                grupo: dict[str, Any] = grupo,
                            ) -> None:
                                # Los dos botones de la fila se bloquean juntos.
                                abrir_dialogo(fid, accion, grupo["botones"])

                            primero = boton_orquidea(
                                "Marcar como revisada/legítima",
                                lambda fid=factura_id: abrir(
                                    fid, "revisada_legitima"
                                ),
                                variante="primario",
                            )
                            segundo = boton_orquidea(
                                "Escalar",
                                lambda fid=factura_id: abrir(fid, "escalada"),
                                variante="secundario",
                            )
                            grupo["botones"] = [primero, segundo]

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
    "resumen_revision",
    "revisar",
]
