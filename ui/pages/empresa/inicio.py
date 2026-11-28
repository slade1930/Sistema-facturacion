"""Panel de compras y recomendaciones de la empresa; etapa B."""

import asyncio
from datetime import date, timedelta
from typing import Any

from nicegui import ui

from components.acetato import (
    anillo,
    estado_cargando,
    grafico as grafico_acetato,
    panel_vidrio,
    segmentado,
)
from components.dashboard import ranking, recomendaciones, tarjetas
from components.forms import mostrar_error
from components.portal import montar_portal
from state import auth
from state.cliente_api import ErrorApi

PLAZOS = (("7", "7 días"), ("30", "30 días"), ("90", "90 días"))


def leer_items(respuesta: Any) -> list[dict[str, Any]]:
    if isinstance(respuesta, dict):
        return list(respuesta.get("items") or [])
    if isinstance(respuesta, list):
        return list(respuesta)
    return []


def en_plazo(factura: dict[str, Any], dias: int) -> bool:
    """Filtra por fecha sin pedir otro endpoint ni cambiar el formato."""
    texto = str(factura.get("fecha") or "")[:10]
    try:
        fecha = date.fromisoformat(texto)
    except (TypeError, ValueError):
        return True
    return fecha >= date.today() - timedelta(days=dias)


@ui.page("/portal/inicio")
async def pagina_inicio() -> None:
    await auth.conectar()
    if not auth.exigir_sesion():
        return

    nombre = auth.nombre_empresa()
    montar_portal(f"Hola, {nombre}" if nombre else "Mi portal", ruta_activa="/portal/inicio")

    mensajes = ui.column().classes("w-full")
    cifras_zone = ui.column().classes("w-full acetato-zona-cifras")
    paneles = ui.element("div").classes("acetato-paneles-grid w-full")
    with paneles:
        actividad_zone = ui.column().classes("w-full acetato-zona-actividad")
        distribucion_zone = ui.column().classes("w-full acetato-zona-distribucion")
        ranking_zone = ui.column().classes("w-full acetato-zona-ranking")
        sugerencias_zone = ui.column().classes("w-full acetato-zona-sugerencias")
    datos: dict[str, Any] = {"facturas": [], "pedidos": {}, "nombres": {}, "sugerencias": {}}
    plazo = {"valor": "30"}

    with cifras_zone:
        estado_cargando(3)

    segmentado(
        list(PLAZOS),
        plazo["valor"],
        lambda clave: (plazo.update(valor=clave), asyncio.create_task(pintar()))[1],
        etiqueta="Período",
    )

    async def cargar() -> None:
        api = auth.cliente_portal()
        _ = api.client  # una sola conexión para las cuatro consultas
        try:
            historial, pedidos, productos, sugerencias = await asyncio.gather(
                asyncio.to_thread(
                    api.get, "/api/v1/historial", params={"limite": 20}
                ),
                asyncio.to_thread(api.get, "/api/v1/pedidos", params={"limite": 20}),
                asyncio.to_thread(api.get, "/api/v1/productos", params={"limite": 100}),
                asyncio.to_thread(
                    api.get, "/api/v1/ml/recomendaciones", params={"n": 5}
                ),
            )
        except ErrorApi as error:
            cifras_zone.clear()
            mostrar_error(mensajes, error)
            return
        except Exception:
            cifras_zone.clear()
            with mensajes:
                ui.label("No pudimos cargar tu panel. Inténtalo de nuevo.").classes(
                    "orq-error"
                )
            return

        datos["facturas"] = leer_items(historial)
        datos["pedidos"] = leer_items(pedidos)
        datos["nombres"] = {
            int(producto["id"]): str(producto.get("nombre") or "")
            for producto in leer_items(productos)
            if str(producto.get("id") or "").isdigit()
        }
        datos["sugerencias"] = sugerencias if isinstance(sugerencias, dict) else {}
        await pintar()

    async def pintar() -> None:
        dias = int(plazo["valor"])
        facturas = [
            factura for factura in datos["facturas"] if en_plazo(factura, dias)
        ]
        pedidos = datos["pedidos"]

        cifras_zone.clear()
        with cifras_zone:
            tarjetas(facturas, pedidos)
            if facturas:
                ultima = facturas[0]
                ui.link(
                    f"Última factura: {ultima.get('numero_serie') or ''}",
                    f"/portal/factura-detalle?factura_id={ultima.get('id') or ''}",
                ).classes("orq-boton orq-boton--texto acetato-enlace-detalle")

        actividad_zone.clear()
        with actividad_zone, panel_vidrio(titulo="Actividad por fecha"):
            grafico_acetato(facturas)

        distribucion_zone.clear()
        estados: dict[str, int] = {}
        for pedido in pedidos:
            estado = str(pedido.get("estado") or "sin estado")
            estados[estado] = estados.get(estado, 0) + 1
        with distribucion_zone, panel_vidrio(titulo="Tus pedidos por estado"):
            anillo(
                sorted(estados.items(), key=lambda item: -item[1]),
                titulo="Cantidad de pedidos",
            )

        ranking_zone.clear()
        with ranking_zone, panel_vidrio(titulo="Lo que más pides"):
            ranking(pedidos)

        sugerencias_zone.clear()
        with sugerencias_zone, panel_vidrio(titulo="Recomendaciones para tu empresa"):
            recomendaciones(datos["sugerencias"], datos["nombres"])

    asyncio.create_task(cargar())


__all__ = ["en_plazo", "leer_items", "pagina_inicio"]
