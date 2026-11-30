"""Revisión de anomalías del administrador, sin tocar el estado contable.

La revisión ya no recarga la bandeja: el botón muestra su propio indicador,
se confirma con una nota opcional y la fila se actualiza con la respuesta real
del backend (quién y cuándo). Cada fila abre un detalle con esos mismos datos y
deja un aviso permanente una vez corregida; el panel lee el contador compartido.
La capa visual usa el sistema de dashboards; las rutas, los filtros y las
exportaciones siguen siendo los mismos.
"""

import asyncio
from datetime import datetime, timezone
from typing import Any

from nicegui import app, ui

from components.admin import (
    cliente_admin,
    conectar_sesion,
    exigir_admin,
    fecha_hora,
)
from components.dashboard import (
    badge_estado,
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

# Mismas diez columnas, con el formato local del sistema de diseño.
COLUMNAS_VISUAL = (
    columna("numero_serie", "Número"),
    columna("fecha", "Fecha factura", tipo="fecha"),
    columna("cliente_nombre", "Cliente"),
    columna("total", "Total", tipo="moneda", alineacion="right"),
    columna("puntaje_anomalia", "Puntaje", tipo="decimal", alineacion="right"),
    columna("motivo_anomalia", "Motivo"),
    columna("estado_contable", "Estado contable"),
    columna("revision_estado", "Revisión"),
    columna("revisado_por", "Revisado por"),
    columna("revisado_en", "Revisado en"),
)

ETIQUETAS_ACCION = {
    "revisada_legitima": "revisada como legítima",
    "escalada": "escalada",
}

# Misma clave y mismo contrato que el panel: el total lo da el backend.
CLAVE_PENDIENTES = "db_anomalias_pendientes"
MENSAJE_CORREGIDO = "esta anomalia se ha corregido"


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


def esta_corregido(item: dict[str, Any]) -> bool:
    revision = item.get("revision")
    return (
        isinstance(revision, dict)
        and str(revision.get("estado") or "") in {"revisada_legitima", "escalada"}
    )


def _puntaje_legible(valor: Any) -> str:
    texto = texto_seguro(valor, "")
    if not texto:
        return "—"
    return texto[:-3] if texto.endswith(".00") else texto


def lineas_detalle(item: dict[str, Any]) -> list[str]:
    """Detalla solo lo que viene en el item; nada se calcula ni se inventa."""
    visible = fila_visible(item)
    revision = item.get("revision")
    revision = revision if isinstance(revision, dict) else {}
    lineas = [
        f"Número de factura: {visible['numero_serie']}",
        f"Fecha: {visible['fecha']}",
        f"Cliente: {visible['cliente_nombre']}",
        f"Total: {visible['total']}",
        f"Puntaje: {_puntaje_legible(visible['puntaje_anomalia'])} / 100",
        f"Motivo: {visible['motivo_anomalia']}",
        f"Estado contable: {visible['estado_contable']}",
        f"Revisión: {resumen_revision(item)}",
        f"Revisado por: {visible['revisado_por']}",
        f"Revisado en: {visible['revisado_en']}",
    ]
    nota = texto_seguro(revision.get("nota"), "")
    if nota:
        lineas.append(f"Nota: {nota}")
    mensaje = texto_seguro(item.get("mensaje"), "")
    if mensaje:
        lineas.append(f"Mensaje: {mensaje}")
    return lineas


def contar_pendientes(api: Any) -> int | None:
    """Cuenta pendientes con el endpoint existente; fallo silencioso."""
    try:
        respuesta = api.get(
            "/api/v1/admin/ml/anomalias",
            params={
                "limite": 1,
                "solo_sugerencias": "true",
                "estado_revision": "pendiente",
            },
        )
    except Exception:
        return None
    if not isinstance(respuesta, dict):
        return None
    try:
        return max(0, int(float(respuesta.get("total"))))
    except (TypeError, ValueError, OverflowError):
        return None


def leer_pendientes() -> int | None:
    try:
        valor = app.storage.user.get(CLAVE_PENDIENTES)
    except Exception:
        return None
    try:
        return max(0, int(float(valor)))
    except (TypeError, ValueError, OverflowError):
        return None


def guardar_pendientes(total: Any) -> None:
    try:
        app.storage.user[CLAVE_PENDIENTES] = max(0, int(float(total)))
    except Exception:
        pass


@ui.page("/admin/ml/anomalias")
async def pagina_anomalias() -> None:
    await conectar_sesion()
    if not exigir_admin():
        return
    api = cliente_admin()
    cliente_ui = ui.context.client

    with dashboard(
        "Anomalías sugeridas",
        ruta_activa="/admin/ml/anomalias",
        subtitulo="Facturas que el modelo sugiere revisar. La decisión contable sigue siendo tuya.",
        migas=(("Panel", "/admin/panel"), ("ML", "/admin/ml"), ("Anomalías", None)),
        rol="admin",
    ):
        with ui.element("div").classes("db-ml w-full"):
            mensajes = ui.element("div").classes("w-full")
            with tarjeta("Filtros", columna=12):
                with ui.row().classes("orq-filtros w-full items-end flex-wrap"):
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
                ).props("icon=download")
                boton_orquidea(
                    "Descargar PDF",
                    lambda: asyncio.create_task(descargar("pdf")),
                    variante="secundario",
                ).props("icon=picture_as_pdf")

            cifras_zone = ui.element("div").classes("db-grilla w-full")
            rotulo_zone = ui.element("div").classes("w-full")
            tabla_zone = ui.element("div").classes("w-full")
            panel_zone = ui.element("div").classes("w-full")
            pie = ui.row().classes("orq-paginacion w-full items-center")
            with tabla_zone:
                esqueleto_dashboard(1)

            desplazamiento = {"valor": 0}
            estado_ui: dict[str, Any] = {
                "items": [],
                "ocupados": set(),
                "etiquetas": {},
                "corregidos": {},
            }
            pendiente: dict[str, Any] = {"factura_id": None, "accion": "", "botones": []}
            detalle_actual: dict[str, Any] = {"item": None}

            with ui.dialog() as dialogo_detalle, ui.card().classes("db-card w-full max-w-lg"):
                ui.label("Detalle de la anomalía").classes("db-card__titulo")
                ui.label(
                    "Datos entregados por el backend; la decisión contable sigue siendo tuya."
                ).classes("db-card__subtitulo")
                detalle_zone = ui.element("div").classes("db-forma w-full")
                with ui.row().classes("w-full justify-end"):
                    boton_orquidea(
                        "Cerrar", dialogo_detalle.close, variante="secundario"
                    )

            with ui.dialog() as dialogo, ui.card().classes("db-card w-full max-w-md"):
                ui.label("Confirmar revisión").classes("db-card__titulo")
                ui.label(
                    "Solo se registra tu decisión; el estado contable de la factura no cambia."
                ).classes("db-card__subtitulo")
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

            def pintar_cifras() -> None:
                items = list(estado_ui["items"])
                revisadas = sum(
                    1
                    for item in items
                    if isinstance(item.get("revision"), dict)
                    and item["revision"].get("estado")
                )
                escaladas = sum(
                    1
                    for item in items
                    if isinstance(item.get("revision"), dict)
                    and item["revision"].get("estado") == "escalada"
                )
                cifras_zone.clear()
                with cifras_zone:
                    kpi(
                        "Facturas en la página",
                        len(items),
                        icono="receipt_long",
                        pie="Según los filtros",
                        mostrar_variacion=False,
                    )
                    kpi(
                        "Sin revisar",
                        len(items) - revisadas,
                        icono="fact_check",
                        pie="En la página actual",
                        mostrar_variacion=False,
                    )
                    kpi(
                        "Revisadas",
                        revisadas,
                        icono="verified",
                        pie="Registradas por el equipo",
                        mostrar_variacion=False,
                    )
                    kpi(
                        "Escaladas",
                        escaladas,
                        icono="priority_high",
                        pie="En la página actual",
                        mostrar_variacion=False,
                    )

            def pintar_tabla() -> None:
                tabla_zone.clear()
                with tabla_zone, tarjeta("Bandeja de anomalías", columna=12):
                    if not estado_ui["items"]:
                        estado_vacio_dashboard(
                            "No hay anomalías con estos filtros.",
                            "Prueba con otro estado de revisión o vuelve a mirar más tarde.",
                            icono="report_problem",
                        )
                        return
                    tabla = tabla_dashboard(
                        [fila_visible(item) for item in estado_ui["items"]],
                        COLUMNAS_VISUAL,
                        row_key="numero_serie",
                        pagination=int(por_pagina.value or 20),
                        seleccion=al_seleccionar,
                    )
                    if tabla is not None:
                        tabla.props("selection=single")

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

            def pintar_detalle(item: dict[str, Any] | None) -> None:
                detalle_zone.clear()
                with detalle_zone:
                    if item is None:
                        estado_vacio_dashboard(
                            "No hay datos de esta anomalía.",
                            "Abre una fila de la bandeja para ver el detalle.",
                            icono="report_problem",
                        )
                        return
                    for linea in lineas_detalle(item):
                        ui.label(linea).classes("db-forma__nota")
                    if esta_corregido(item):
                        ui.label(MENSAJE_CORREGIDO).classes("db-asistente-respuesta")

            def abrir_detalle(item: dict[str, Any]) -> None:
                detalle_actual["item"] = item
                pintar_detalle(item)
                dialogo_detalle.open()

            def al_seleccionar(evento: Any) -> None:
                seleccion = getattr(evento, "selection", None) or []
                if not seleccion or not isinstance(seleccion[0], dict):
                    return
                numero = texto_seguro(seleccion[0].get("numero_serie"))
                for item in estado_ui["items"]:
                    if texto_seguro(item.get("numero_serie")) == numero:
                        abrir_detalle(item)
                        return

            def era_pendiente(factura_id: int) -> bool:
                for item in estado_ui["items"]:
                    try:
                        if int(item.get("factura_id") or 0) == factura_id:
                            return not esta_corregido(item)
                    except (TypeError, ValueError):
                        continue
                return False

            async def sincronizar_pendientes(descontar: bool) -> None:
                total = await asyncio.to_thread(contar_pendientes, api)
                if total is None:
                    actual = leer_pendientes()
                    total = (
                        max(0, actual - 1)
                        if actual is not None and descontar
                        else actual
                    )
                if total is not None:
                    guardar_pendientes(total)

            async def aplicar_revision(
                factura_id: int, accion: str, texto_nota: str, botones: list[Any]
            ) -> None:
                if factura_id in estado_ui["ocupados"]:
                    return
                pendiente_antes = era_pendiente(factura_id)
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
                pintar_cifras()
                item_actual = next(
                    (
                        item
                        for item in items
                        if str(item.get("factura_id")) == str(factura_id)
                    ),
                    None,
                )
                if item_actual is None:
                    item_actual = {
                        "revision": {
                            "estado": accion,
                            "nombre_usuario": "tú",
                            "fecha": datetime.now(timezone.utc).isoformat(),
                        }
                    }
                etiqueta = estado_ui["etiquetas"].get(factura_id)
                if etiqueta is not None:
                    etiqueta.text = resumen_revision(item_actual)
                corregida = estado_ui["corregidos"].get(factura_id)
                if corregida is not None:
                    corregida.set_visibility(True)
                detalle_actual["item"] = item_actual
                if dialogo_detalle.value:
                    pintar_detalle(item_actual)
                await sincronizar_pendientes(pendiente_antes)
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
                    esqueleto_dashboard(1)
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
                with rotulo_zone, tarjeta("Modelo de anomalías", columna=12):
                    rotulo_modelo(estado, None, ALIAS_ANOMALIAS, sugerencia=True)
                    sello_evaluado(
                        bool(datos.get("evaluado")) if isinstance(datos, dict) else False
                    )
                    if not (isinstance(datos, dict) and datos.get("evaluado")):
                        ui.label(
                            motivo_no_disponible(
                                datos.get("resultado") if isinstance(datos, dict) else {},
                                estado,
                                None,
                                ALIAS_ANOMALIAS,
                            )
                        ).classes("db-card__subtitulo")

                estado_ui["items"] = [
                    item for item in (datos.get("items") or []) if isinstance(item, dict)
                ] if isinstance(datos, dict) else []
                estado_ui["etiquetas"] = {}
                estado_ui["corregidos"] = {}
                pintar_cifras()
                pintar_tabla()
                with panel_zone, tarjeta("Revisar sugerencias", columna=12):
                    if not estado_ui["items"]:
                        return
                    ui.label(
                        "Estas acciones no cambian el estado contable de la factura."
                    ).classes("db-card__subtitulo")
                    with ui.column().classes("w-full gap-2"):
                        for item in estado_ui["items"]:
                            try:
                                factura_id = int(item.get("factura_id"))
                            except (TypeError, ValueError):
                                continue
                            ui.label(
                                f"Factura {texto_seguro(item.get('numero_serie'))} · "
                                f"{texto_seguro(item.get('cliente_nombre'), 'Cliente')}"
                            ).classes("db-card__titulo")
                            etiqueta = ui.label(resumen_revision(item)).classes(
                                "db-card__subtitulo"
                            )
                            estado_ui["etiquetas"][factura_id] = etiqueta
                            corregida = ui.label(MENSAJE_CORREGIDO).classes(
                                "db-asistente-respuesta"
                            )
                            if not esta_corregido(item):
                                corregida.set_visibility(False)
                            estado_ui["corregidos"][factura_id] = corregida
                            with ui.row().classes("w-full flex-wrap gap-2"):
                                grupo: dict[str, Any] = {"botones": []}

                                boton_orquidea(
                                    "Ver anomalía",
                                    lambda fila=item: abrir_detalle(fila),
                                    variante="secundario",
                                )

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
                                badge_estado(
                                    "pendiente"
                                    if not (
                                        isinstance(item.get("revision"), dict)
                                        and item["revision"].get("estado")
                                    )
                                    else (
                                        "escalada"
                                        if item["revision"].get("estado") == "escalada"
                                        else "revisada_legitima"
                                    )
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
    "CLAVE_PENDIENTES",
    "COLUMNAS",
    "MENSAJE_CORREGIDO",
    "consultar_anomalias",
    "consultar_estado",
    "contar_pendientes",
    "esta_corregido",
    "exportar",
    "fila_visible",
    "guardar_pendientes",
    "leer_pendientes",
    "lineas_detalle",
    "pagina_anomalias",
    "resumen_revision",
    "revisar",
]
