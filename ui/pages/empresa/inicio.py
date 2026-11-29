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
from pages.catalogo.catalogo import agregar_al_carrito
from state import auth
from state.cliente_api import ErrorApi
from state.sesion import actualizar_contador, sesion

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


def id_empresa() -> int | None:
    """Id de la empresa en sesión; el backend valida que sea la misma."""
    empresa = (auth.datos_usuario() or {}).get("empresa") or {}
    valor = empresa.get("id") or empresa.get("cliente_id")
    try:
        return int(valor) if valor is not None else None
    except (TypeError, ValueError):
        return None


def ids_carrito() -> list[int]:
    """Los productos ya elegidos no se vuelven a recomendar."""
    try:
        carrito = list(sesion.carrito)
    except Exception:
        return []
    return [
        int(item["producto_id"])
        for item in carrito
        if str(item.get("producto_id") or "").isdigit()
    ]


def ruta_recomendaciones() -> tuple[str, dict[str, Any]]:
    empresa_id = id_empresa()
    if empresa_id is None:
        # Sesiones antiguas: se mantiene el contrato anterior del ML.
        return "/api/v1/ml/recomendaciones", {"n": 5}
    return (
        f"/api/v1/empresas/{empresa_id}/recomendaciones",
        {"n": 5, "producto_ids": ",".join(str(pid) for pid in ids_carrito())},
    )


def agregar_recomendado(
    producto: dict[str, Any], cantidad: float, envase: str
) -> None:
    agregar_al_carrito(sesion.carrito, producto, envase, float(cantidad))
    actualizar_contador(sesion.carrito)
    ui.notify("Añadido al pedido.")


@ui.page("/portal/inicio")
async def pagina_inicio() -> None:
    await auth.conectar()
    if not auth.exigir_sesion():
        return

    nombre = auth.nombre_empresa()
    montar_portal(f"Hola, {nombre}" if nombre else "Mi portal", ruta_activa="/portal/inicio")
    api = auth.cliente_portal()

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
        _ = api.client  # una sola conexión para las cuatro consultas
        ruta_sugerencias, parametros_sugerencias = ruta_recomendaciones()
        try:
            historial, pedidos, productos, sugerencias = await asyncio.gather(
                asyncio.to_thread(
                    api.get, "/api/v1/historial", params={"limite": 20}
                ),
                asyncio.to_thread(api.get, "/api/v1/pedidos", params={"limite": 20}),
                asyncio.to_thread(api.get, "/api/v1/productos", params={"limite": 100}),
                asyncio.to_thread(
                    api.get, ruta_sugerencias, params=parametros_sugerencias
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
        titulo = str(
            datos["sugerencias"].get("titulo") or "Recomendaciones para tu empresa"
        )
        with sugerencias_zone, panel_vidrio(titulo=titulo):
            recomendaciones(
                datos["sugerencias"], datos["nombres"], al_agregar=agregar_recomendado
            )

    asyncio.create_task(cargar())


__all__ = [
    "agregar_recomendado",
    "en_plazo",
    "id_empresa",
    "ids_carrito",
    "leer_items",
    "pagina_inicio",
    "ruta_recomendaciones",
]
