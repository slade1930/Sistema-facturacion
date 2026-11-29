"""Asistente de la empresa: solo consulta el endpoint del portal."""

import asyncio
from typing import Any

from nicegui import ui

from components.acetato import campo, estado_cargando, estado_vacio, panel_vidrio
from components.forms import boton_orquidea, mostrar_error
from components.ml import (
    ALIAS_ASISTENTE,
    motivo_no_disponible,
    pintar_respuesta_asistente,
    rotulo_modelo,
    sin_evaluar,
)
from components.portal import montar_portal
from state import auth


def consultar_estado(api: Any) -> Any:
    return api.get("/api/v1/ml/estado")


def consultar_asistente(api: Any, pregunta: str) -> Any:
    """El portal nunca llama al asistente del administrador."""
    return api.post(
        "/api/v1/portal/ml/asistente/consultar", json={"pregunta": pregunta}
    )


@ui.page("/portal/asistente")
async def pagina_asistente() -> None:
    await auth.conectar()
    if not auth.exigir_sesion():
        return

    montar_portal("Asistente de tu empresa", ruta_activa="/portal/asistente")
    api = auth.cliente_portal()
    ui.label(
        "Pregunta por tus pedidos, facturas o productos en lenguaje natural."
    ).classes("acetato-ayuda w-full")

    with panel_vidrio(
        titulo="Haz una pregunta", ayuda="La respuesta usa solo tus datos."
    ):
        pregunta = campo(
            "Tu pregunta", placeholder="Por ejemplo: ¿qué productos debo reponer?"
        ).classes("w-full")
        boton_orquidea("Consultar", lambda: asyncio.create_task(consultar()))

    rotulo_zone = ui.column().classes("w-full")
    with rotulo_zone:
        rotulo_modelo({}, {}, ALIAS_ASISTENTE, sugerencia=True)
    respuesta_zone = ui.column().classes("w-full")
    with respuesta_zone:
        estado_vacio(
            "Escribe una pregunta para ver una sugerencia.",
            "Por ejemplo: ¿cuáles fueron mis compras del último mes?",
        )

    estado_ui: dict[str, Any] = {"estado": {}}

    async def cargar_estado() -> None:
        try:
            estado_ui["estado"] = await asyncio.to_thread(consultar_estado, api)
        except Exception:
            return
        rotulo_zone.clear()
        with rotulo_zone:
            rotulo_modelo(estado_ui["estado"], None, ALIAS_ASISTENTE, sugerencia=True)

    async def consultar() -> None:
        texto = str(pregunta.value or "").strip()
        if not texto:
            ui.notify(
                "Escribe una pregunta antes de consultar.", type="warning"
            )
            return

        respuesta_zone.clear()
        with respuesta_zone:
            estado_cargando(3)
        try:
            respuesta = await asyncio.to_thread(consultar_asistente, api, texto)
        except Exception as error:
            respuesta_zone.clear()
            with respuesta_zone:
                mostrar_error(respuesta_zone, error)
            return

        modelo = respuesta.get("modelo") if isinstance(respuesta, dict) else None
        rotulo_zone.clear()
        with rotulo_zone:
            rotulo_modelo(
                estado_ui["estado"], modelo, ALIAS_ASISTENTE, sugerencia=True
            )

        respuesta_zone.clear()
        with respuesta_zone:
            if not isinstance(respuesta, dict) or not respuesta.get("evaluado"):
                sin_evaluar(
                    motivo_no_disponible(
                        respuesta.get("resultado")
                        if isinstance(respuesta, dict)
                        else {},
                        estado_ui["estado"],
                        modelo,
                        ALIAS_ASISTENTE,
                    ),
                    titulo="Asistente no disponible",
                )
                return
            pintar_respuesta_asistente(respuesta.get("resultado"))

    asyncio.create_task(cargar_estado())


__all__ = [
    "consultar_asistente",
    "consultar_estado",
    "pagina_asistente",
]
