"""Resumen de los cuatro módulos de ML y reentrenamiento de modelos."""

import asyncio
from typing import Any
from urllib.parse import quote

from nicegui import ui

from components.acetato import (
    confirmacion,
    estado_cargando,
    estado_vacio,
    kpi,
    panel_vidrio,
    tabla_datos,
)
from components.admin import (
    cliente_admin,
    conectar_sesion,
    exigir_admin,
    montar_admin,
)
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
from state.cliente_api import ErrorApi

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
    return api.post("/api/v1/admin/ml/reentrenar", json={})


def estado_reentrenamiento(api: Any, job_id: str) -> Any:
    return api.get(f"/api/v1/admin/ml/reentrenar/{quote(job_id, safe='')}")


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
    with panel_vidrio(titulo=titulo):
        rotulo_modelo(estado, modelo_de(respuesta), alias, sugerencia=True)
        if not evaluado(respuesta):
            ui.label(
                motivo_no_disponible(
                    resultado_de(respuesta), estado, modelo_de(respuesta), alias
                )
            ).classes("acetato-ayuda")
        elif cifra is None:
            estado_vacio(mensaje_vacio, "Abre el módulo para revisar los detalles.")
        else:
            kpi(etiqueta_cifra, cifra, decimales=0)
        ui.link("Abrir módulo", ruta).classes("orq-boton orq-boton--texto")


async def _construir_resumen() -> None:
    await conectar_sesion()
    if not exigir_admin():
        return
    montar_admin("Aprendizaje automático", ruta_activa="/admin/ml")
    api = cliente_admin()
    ui.label(
        "Estado de los modelos, sugerencias y herramientas de reentrenamiento."
    ).classes("acetato-ayuda w-full")

    resumen_zone = ui.element("div").classes("acetato-paneles-grid w-full")
    progreso_zone = ui.column().classes("w-full")
    with resumen_zone:
        estado_cargando(4)
    with progreso_zone:
        estado_vacio(
            "No hay reentrenamientos en curso.",
            "Puedes iniciar uno cuando lo necesites.",
        )

    def pintar_progreso(trabajo: Any) -> None:
        if not isinstance(trabajo, dict):
            return
        progreso_zone.clear()
        with progreso_zone, panel_vidrio(
            titulo="Reentrenamiento de modelos",
            ayuda=f"Trabajo {texto_seguro(trabajo.get('job_id'))}",
        ):
            ui.label(
                f"Estado: {texto_seguro(trabajo.get('estado'))}"
            ).classes("acetato-ayuda")
            pasos = [
                {
                    "clave": texto_seguro(paso.get("clave")),
                    "estado": texto_seguro(paso.get("estado")),
                    "detalle": texto_seguro(paso.get("detalle")),
                }
                for paso in (trabajo.get("pasos") or [])
                if isinstance(paso, dict)
            ]
            if pasos:
                tabla_datos(
                    [
                        {"name": "clave", "label": "Modelo", "field": "clave"},
                        {"name": "estado", "label": "Estado", "field": "estado"},
                        {"name": "detalle", "label": "Detalle", "field": "detalle"},
                    ],
                    pasos,
                    row_key="clave",
                )

    async def reentrenar() -> None:
        progreso_zone.clear()
        with progreso_zone:
            estado_cargando(3)
        try:
            trabajo = await asyncio.to_thread(iniciar_reentrenamiento, api)
            if not isinstance(trabajo, dict):
                raise ValueError("respuesta inesperada")
            job_id = texto_seguro(trabajo.get("job_id"), "")
            if not job_id:
                raise ValueError("sin trabajo")
            pintar_progreso(trabajo)

            for _ in range(60):
                avance = await asyncio.to_thread(estado_reentrenamiento, api, job_id)
                pintar_progreso(avance)
                if not isinstance(avance, dict):
                    break
                estado_actual = str(avance.get("estado") or "").strip().lower()
                if estado_actual in {"completado", "error"}:
                    break
                await asyncio.sleep(2)
        except (ErrorApi, ValueError) as error:
            progreso_zone.clear()
            with progreso_zone:
                mostrar_error(progreso_zone, error)
        except Exception:
            progreso_zone.clear()
            with progreso_zone:
                ui.label(
                    "No se pudo iniciar el reentrenamiento. Inténtalo de nuevo."
                ).classes("orq-error")

    def confirmar_reentrenamiento() -> None:
        def al_confirmar() -> None:
            asyncio.create_task(reentrenar())

        confirmacion(
            "Reentrenar modelos",
            "Los modelos se volverán a entrenar con los datos disponibles. "
            "Las pantallas seguirán mostrando solo resultados calculados.",
            al_confirmar,
            etiqueta_confirmar="Reentrenar",
            peligro=False,
        )

    with ui.row().classes("w-full orq-admin-acciones"):
        boton_orquidea("Reentrenar modelos", confirmar_reentrenamiento)
        ui.link("Ver anomalías", "/admin/ml/anomalias").classes(
            "orq-boton orq-boton--texto"
        )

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

        resumen_zone.clear()
        with resumen_zone:
            series = series_de(resultado_de(pronostico))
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
            with panel_vidrio(titulo="Asistente"):
                rotulo_modelo(
                    estado,
                    modelo_para(estado, None, ALIAS_ASISTENTE),
                    ALIAS_ASISTENTE,
                    sugerencia=True,
                )
                estado_vacio(
                    "El asistente responde en su propia pantalla.",
                    "Abre Asistente para hacer una pregunta.",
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
