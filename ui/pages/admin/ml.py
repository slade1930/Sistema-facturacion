"""Resumen de los cuatro módulos de ML y reentrenamiento de modelos.

Rediseñado con el sistema de diseño de dashboards: KPIs, medidor de avance y
tarjetas por modelo. Las consultas siguen siendo las mismas y la pantalla nunca
recalcula ML: solo muestra lo que entrega el backend.
"""

import asyncio
import logging
from typing import Any
from urllib.parse import quote

from nicegui import app, ui

from components.acetato import confirmacion
from components.admin import (
    cliente_admin,
    conectar_sesion,
    exigir_admin,
)
from components.dashboard import (
    badge_estado,
    badge_texto,
    dashboard,
    esqueleto_dashboard,
    estado_vacio_dashboard,
    gauge,
    kpi,
    sello_evaluado,
    tarjeta,
)
from components.dashboard.estados import barra_progreso
from components.forms import boton_orquidea, mostrar_error
from components.ml import (
    ALIAS_ANOMALIAS,
    ALIAS_ASISTENTE,
    ALIAS_PRONOSTICO,
    ALIAS_RECOMENDACIONES,
    es_numero,
    modelo_para,
    motivo_no_disponible,
    numero_seguro,
    rotulo_modelo,
    series_de,
    texto_seguro,
)
from state.cliente_api import ClienteApi, ErrorApi

logger = logging.getLogger(__name__)

MODULOS = (
    ("Anomalías", "/admin/ml/anomalias", ALIAS_ANOMALIAS),
    ("Pronóstico", "/admin/ml/pronostico", ALIAS_PRONOSTICO),
    ("Recomendaciones", "/admin/ml/recomendaciones", ALIAS_RECOMENDACIONES),
    ("Asistente", "/admin/ml/asistente", ALIAS_ASISTENTE),
)


def consultar_estado(api: Any) -> Any:
    return api.get("/api/v1/ml/estado")


def consultar_anomalias(api: Any) -> Any:
    return api.get(
        "/api/v1/admin/ml/anomalias",
        params={"limite": 5, "desplazamiento": 0, "solo_sugerencias": "true"},
    )


def consultar_pronostico(api: Any) -> Any:
    return api.get("/api/v1/admin/ml/pronostico", params={"meses": 6})


def consultar_recomendaciones(api: Any) -> Any:
    return api.get("/api/v1/admin/ml/recomendaciones", params={"n": 5})


def iniciar_reentrenamiento(api: Any) -> Any:
    """Este POST puede tardar más que una consulta: usa su propio timeout."""
    if isinstance(api, ClienteApi):
        with ClienteApi(
            base_url=api.base_url,
            api_key=api.api_key,
            timeout=30.0,
            token=api.token,
        ) as cliente:
            return cliente.post("/api/v1/admin/ml/reentrenar", json={})
    return api.post("/api/v1/admin/ml/reentrenar", json={})


def estado_reentrenamiento(api: Any, job_id: str) -> Any:
    """Progreso consultable anche tras recargar la página."""
    return api.get(f"/api/v1/ml/entrenamiento/{quote(job_id, safe='')}")


def cancelar_reentrenamiento(api: Any, job_id: str) -> Any:
    return api.post(f"/api/v1/ml/entrenamiento/{quote(job_id, safe='')}/cancelar")


ESTADOS_TERMINALES = {
    "completado",
    "completado con respaldo",
    "completado con avisos",
    "omitido",
    "error",
}


def _tiempo(segundos: Any) -> str:
    try:
        valor = max(0, int(float(segundos)))
    except (TypeError, ValueError):
        return "—"
    return f"{valor // 60}m {valor % 60:02d}s"


def _job_guardado() -> str | None:
    try:
        return app.storage.user.get("ml_job_activo")
    except Exception:
        return None


def _guardar_job(job_id: str | None) -> None:
    try:
        if job_id:
            app.storage.user["ml_job_activo"] = job_id
        else:
            app.storage.user.pop("ml_job_activo", None)
    except Exception:
        pass


def evaluado(respuesta: Any) -> bool:
    return isinstance(respuesta, dict) and bool(respuesta.get("evaluado"))


def modelo_de(respuesta: Any) -> Any:
    return respuesta.get("modelo") if isinstance(respuesta, dict) else None


def resultado_de(respuesta: Any) -> Any:
    return respuesta.get("resultado") if isinstance(respuesta, dict) else {}


def total_de(respuesta: Any) -> Any:
    datos = respuesta if isinstance(respuesta, dict) else {}
    if es_numero(datos.get("total")):
        return datos.get("total")
    return None


def cantidad_recomendaciones(respuesta: Any) -> Any:
    resultado = resultado_de(respuesta)
    if not isinstance(resultado, dict):
        return None
    items = resultado.get("recomendaciones") or []
    return len(items) if isinstance(items, list) else None


def pintar_modulo(
    titulo: str,
    ruta: str,
    alias: Any,
    respuesta: Any,
    estado: Any,
    cifra: Any,
    etiqueta_cifra: str,
    mensaje_vacio: str,
) -> None:
    with tarjeta(titulo, columna=3, interactiva=True):
        rotulo_modelo(estado, modelo_de(respuesta), alias, sugerencia=True)
        with ui.element("div").classes("w-full"):
            sello_evaluado(evaluado(respuesta), modelo_de(respuesta))
        if not evaluado(respuesta):
            ui.label(
                motivo_no_disponible(
                    resultado_de(respuesta), estado, modelo_de(respuesta), alias
                )
            ).classes("db-card__subtitulo")
        elif cifra is None:
            estado_vacio_dashboard(
                mensaje_vacio,
                "Abre el módulo para revisar los detalles.",
                icono="inbox",
            )
        else:
            kpi(
                etiqueta_cifra,
                cifra,
                columna=12,
                pie="Sugerencia automática",
                mostrar_variacion=False,
            )
        ui.link("Abrir módulo", ruta).classes("orq-boton orq-boton--texto")


async def _construir_resumen() -> None:
    await conectar_sesion()
    if not exigir_admin():
        return
    api = cliente_admin()
    cliente_ui = ui.context.client

    with dashboard(
        "Aprendizaje automático",
        ruta_activa="/admin/ml",
        subtitulo="Estado de los modelos, sugerencias y herramientas de reentrenamiento.",
        migas=(("Panel", "/admin/panel"), ("ML", None)),
        rol="admin",
    ):
        with ui.element("div").classes("db-ml w-full"):
            mensajes = ui.element("div").classes("w-full")
            with ui.row().classes("w-full orq-admin-acciones"):
                boton_reentrenar = boton_orquidea(
                    "Reentrenar modelos", lambda: confirmar_reentrenamiento()
                )
                ui.link("Ver anomalías", "/admin/ml/anomalias").classes(
                    "orq-boton orq-boton--texto"
                )

            cifras_zone = ui.element("div").classes("db-grilla w-full")
            resumen_zone = ui.element("div").classes("db-grilla w-full")
            progreso_zone = ui.element("div").classes("w-full")
            with resumen_zone:
                esqueleto_dashboard(4)
            with progreso_zone:
                estado_vacio_dashboard(
                    "No hay reentrenamientos en curso.",
                    "Puedes iniciar uno cuando lo necesites.",
                    icono="model_training",
                )

            vista: dict[str, Any] = {}
            sondeo: dict[str, Any] = {"timer": None, "job_id": None}

            def construir_vista(job_id: str) -> None:
                progreso_zone.clear()
                vista.clear()
                with progreso_zone, tarjeta(
                    "Reentrenamiento de modelos",
                    f"Trabajo {job_id}",
                    columna=12,
                    acciones=lambda: badge_texto(job_id, tono="info", icono="psychology"),
                ):
                    with ui.element("div").classes("db-grilla w-full"):
                        with tarjeta("Avance", columna=4):
                            vista["medidor"] = gauge(0, 100, etiqueta="Avance", altura=220)
                        with ui.column().classes("db-col-8 gap-2"):
                            vista["estado"] = ui.element("div").classes("w-full")
                            vista["porcentaje"] = ui.label("0 %").classes("db-kpi__valor")
                            vista["barra"] = ui.element("div").classes("w-full")
                            vista["etapa"] = ui.label("En cola").classes("db-card__subtitulo")
                            vista["detalle"] = ui.label("").classes("db-card__subtitulo")
                            vista["tiempos"] = ui.label("").classes("db-card__subtitulo")
                            vista["aviso"] = ui.label(
                                "Lleva más de 5 minutos. Puede estar bloqueado; "
                                "revisa el detalle o cancela el trabajo."
                            ).classes("orq-error")
                            vista["aviso"].set_visibility(False)
                            vista["pasos"] = ui.column().classes("w-full gap-1")
                            with ui.row().classes("w-full justify-end"):
                                vista["cancelar"] = boton_orquidea(
                                    "Cancelar reentrenamiento",
                                    lambda: asyncio.create_task(cancelar()),
                                    variante="secundario",
                                )

            def pintar_progreso(trabajo: Any) -> None:
                if not isinstance(trabajo, dict) or not vista:
                    return
                porcentaje = int(trabajo.get("progreso") or 0)
                porcentaje = min(100, max(0, porcentaje))
                state = texto_seguro(trabajo.get("estado"))
                vista["porcentaje"].text = f"{porcentaje} %"
                vista["medidor"].run_chart_method(
                    "setOption",
                    {"series": [{"data": [{"value": porcentaje, "name": "Avance"}]}]},
                )
                vista["barra"].clear()
                with vista["barra"]:
                    barra_progreso(porcentaje, 100)
                vista["estado"].clear()
                with vista["estado"]:
                    badge_estado(
                        "en_proceso" if state.lower() not in ESTADOS_TERMINALES else "activo",
                        texto=f"Estado: {state}",
                    )
                vista["etapa"].text = f"Etapa: {texto_seguro(trabajo.get('etapa'), '—')}"
                vista["detalle"].text = texto_seguro(trabajo.get("detalle"), "")
                transcurrido = _tiempo(trabajo.get("transcurrido_segundos"))
                eta = (
                    _tiempo(trabajo.get("eta_segundos"))
                    if trabajo.get("eta_segundos") is not None
                    else "—"
                )
                vista["tiempos"].text = f"Transcurrido: {transcurrido} · Estimado: {eta}"
                vista["aviso"].set_visibility(bool(trabajo.get("aviso_bloqueo")))
                vista["pasos"].clear()
                with vista["pasos"]:
                    for paso in trabajo.get("pasos") or []:
                        if not isinstance(paso, dict):
                            continue
                        detalle = texto_seguro(paso.get("detalle"), "")
                        if paso.get("total_epocas"):
                            detalle += (
                                f" · época {paso.get('epoca') or 0} "
                                f"de {paso['total_epocas']}"
                            )
                        ui.label(
                            f"{texto_seguro(paso.get('clave'))}: "
                            f"{texto_seguro(paso.get('estado'))} · {detalle}"
                        ).classes("db-card__subtitulo")

            def detener(estado_final: str | None = None) -> None:
                if sondeo["timer"] is not None:
                    sondeo["timer"].cancel()
                    sondeo["timer"] = None
                _guardar_job(None)
                sondeo["job_id"] = None
                if "cancelar" in vista:
                    vista["cancelar"].enable()
                boton_reentrenar.enable()
                if estado_final:
                    with cliente_ui:
                        ui.notify(f"Reentrenamiento {estado_final}.")

            async def sondear() -> None:
                job_id = sondeo["job_id"]
                if not job_id:
                    return
                try:
                    avance = await asyncio.to_thread(estado_reentrenamiento, api, job_id)
                except Exception:
                    return
                with cliente_ui:
                    pintar_progreso(avance)
                estado_actual = str(avance.get("estado") or "").strip().lower()
                if estado_actual in ESTADOS_TERMINALES:
                    detener(estado_actual)

            def observar(job_id: str) -> None:
                sondeo["job_id"] = job_id
                if sondeo["timer"] is not None:
                    sondeo["timer"].cancel()
                sondeo["timer"] = ui.timer(1.5, sondear)

            async def cancelar() -> None:
                job_id = sondeo["job_id"]
                if not job_id:
                    return
                vista["cancelar"].disable()
                try:
                    await asyncio.to_thread(cancelar_reentrenamiento, api, job_id)
                except ErrorApi as error:
                    with cliente_ui:
                        ui.notify(
                            "No se pudo cancelar. Inténtalo de nuevo."
                            if error.status_code != 404
                            else "El trabajo ya terminó.",
                            type="warning",
                        )
                    vista["cancelar"].enable()
                    return
                with cliente_ui:
                    ui.notify("Cancelación solicitada; se conserva el modelo anterior.")

            async def reentrenar() -> None:
                boton_reentrenar.disable()
                progreso_zone.clear()
                with progreso_zone:
                    esqueleto_dashboard(3)
                try:
                    trabajo = await asyncio.to_thread(iniciar_reentrenamiento, api)
                    if not isinstance(trabajo, dict):
                        raise ValueError("respuesta inesperada")
                    job_id = texto_seguro(trabajo.get("job_id"), "")
                    if not job_id:
                        raise ValueError("sin trabajo")
                    with cliente_ui:
                        _guardar_job(job_id)
                        construir_vista(job_id)
                        pintar_progreso(trabajo)
                        observar(job_id)
                except (ErrorApi, ValueError) as error:
                    with cliente_ui:
                        boton_reentrenar.enable()
                        progreso_zone.clear()
                        with progreso_zone:
                            mostrar_error(progreso_zone, error)
                except Exception:
                    logger.exception("No se pudo iniciar el reentrenamiento")
                    with cliente_ui:
                        boton_reentrenar.enable()
                        progreso_zone.clear()
                        with progreso_zone:
                            ui.label(
                                "El servicio tardó en responder. No se pudo iniciar el "
                                "reentrenamiento; inténtalo de nuevo."
                            ).classes("orq-error")

            def confirmar_reentrenamiento() -> None:
                if sondeo["job_id"]:
                    with cliente_ui:
                        ui.notify("Ya hay un reentrenamiento en curso.", type="warning")
                    return

                def al_confirmar() -> None:
                    asyncio.create_task(reentrenar())

                confirmacion(
                    "Reentrenar modelos",
                    "Los modelos se volverán a entrenar con los datos disponibles. "
                    "Si falla, se conserva el modelo anterior.",
                    al_confirmar,
                    etiqueta_confirmar="Reentrenar",
                    peligro=False,
                )

            async def reanudar() -> None:
                job_id = _job_guardado()
                if not job_id:
                    return
                try:
                    trabajo = await asyncio.to_thread(estado_reentrenamiento, api, job_id)
                except Exception:
                    _guardar_job(None)
                    return
                with cliente_ui:
                    construir_vista(job_id)
                    pintar_progreso(trabajo)
                    if str(trabajo.get("estado") or "") in ESTADOS_TERMINALES:
                        detener(str(trabajo.get("estado")))
                    else:
                        boton_reentrenar.disable()
                        observar(job_id)

            asyncio.create_task(reanudar())

            async def cargar() -> None:
                _ = api.client
                try:
                    estado, anomalias, pronostico, recomendaciones = await asyncio.gather(
                        asyncio.to_thread(consultar_estado, api),
                        asyncio.to_thread(consultar_anomalias, api),
                        asyncio.to_thread(consultar_pronostico, api),
                        asyncio.to_thread(consultar_recomendaciones, api),
                    )
                except Exception as error:
                    resumen_zone.clear()
                    with resumen_zone:
                        mostrar_error(resumen_zone, error)
                    return

                series = series_de(resultado_de(pronostico))
                cifras_zone.clear()
                with cifras_zone:
                    kpi(
                        "Modelos activos",
                        sum(
                            1
                            for respuesta in (anomalias, pronostico, recomendaciones)
                            if evaluado(respuesta)
                        ),
                        icono="psychology",
                        pie="Módulos con evaluación",
                        mostrar_variacion=False,
                    )
                    kpi(
                        "Facturas revisables",
                        total_de(anomalias) or 0,
                        icono="report_problem",
                        pie="Sugerencias del modelo",
                        mostrar_variacion=False,
                    )
                    kpi(
                        "Periodos proyectados",
                        len(series),
                        icono="trending_up",
                        pie="Horizonte disponible",
                        mostrar_variacion=False,
                    )
                    kpi(
                        "Productos sugeridos",
                        cantidad_recomendaciones(recomendaciones) or 0,
                        icono="recommend",
                        pie="Sugerencia automática",
                        mostrar_variacion=False,
                    )

                resumen_zone.clear()
                with resumen_zone:
                    pintar_modulo(
                        "Anomalías",
                        "/admin/ml/anomalias",
                        ALIAS_ANOMALIAS,
                        anomalias,
                        estado,
                        total_de(anomalias),
                        "Facturas revisables",
                        "No hay anomalías para revisar.",
                    )
                    pintar_modulo(
                        "Pronóstico",
                        "/admin/ml/pronostico",
                        ALIAS_PRONOSTICO,
                        pronostico,
                        estado,
                        len(series) if series else None,
                        "Periodos proyectados",
                        "Todavía no hay periodos proyectados.",
                    )
                    pintar_modulo(
                        "Recomendaciones",
                        "/admin/ml/recomendaciones",
                        ALIAS_RECOMENDACIONES,
                        recomendaciones,
                        estado,
                        cantidad_recomendaciones(recomendaciones),
                        "Productos sugeridos",
                        "Todavía no hay productos sugeridos.",
                    )
                    with tarjeta("Asistente", columna=3, interactiva=True):
                        rotulo_modelo(
                            estado,
                            modelo_para(estado, None, ALIAS_ASISTENTE),
                            ALIAS_ASISTENTE,
                            sugerencia=True,
                        )
                        sello_evaluado(
                            evaluado(estado),
                            modelo_para(estado, None, ALIAS_ASISTENTE),
                        )
                        estado_vacio_dashboard(
                            "El asistente responde en su propia pantalla.",
                            "Abre Asistente para hacer una pregunta.",
                            icono="chat",
                        )
                        ui.link("Abrir módulo", "/admin/ml/asistente").classes(
                            "orq-boton orq-boton--texto"
                        )

            asyncio.create_task(cargar())


@ui.page("/admin/ml")
async def pagina_ml() -> None:
    await _construir_resumen()


__all__ = [
    "cantidad_recomendaciones",
    "consultar_anomalias",
    "consultar_estado",
    "consultar_pronostico",
    "consultar_recomendaciones",
    "estado_reentrenamiento",
    "iniciar_reentrenamiento",
    "pagina_ml",
    "pintar_modulo",
    "total_de",
]
