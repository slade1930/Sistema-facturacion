"""Carrito y compra con factura automática de la empresa, con diseño db-*."""

import asyncio
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

from nicegui import ui

from components.cliente import resumen_compra
from components.dashboard import (
    dashboard,
    estado_vacio_dashboard,
    esqueleto_dashboard,
    tarjeta,
)
from components.forms import (
    boton_enlace,
    boton_orquidea,
    confirmar_accion,
    mensaje_error,
    mostrar_error,
    notificar,
    numero_orquidea,
    selector_orquidea,
)
from pages.catalogo.carrito import leer_carrito, lineas_para_calculo, opciones_empaque
from state import auth
from state.cliente_api import ErrorApi
from state.sesion import actualizar_contador, sesion


def calcular(api: Any, carrito: list[dict[str, Any]]) -> dict[str, Any]:
    return api.post(
        "/api/v1/carrito/calcular", json={"lineas": lineas_para_calculo(carrito)}
    )


def comprar(
    api: Any, lineas: list[dict[str, Any]], clave: str
) -> dict[str, Any]:
    return api.post(
        "/api/v1/compras",
        json={"lineas": lineas, "clave_idempotencia": clave},
    )


@ui.page("/portal/carrito")
async def pagina_carrito_empresa() -> None:
    await auth.conectar()
    if not auth.exigir_sesion():
        return
    with dashboard(
        "Mi carrito",
        ruta_activa="/portal/carrito",
        subtitulo="Revisa cantidades y totales antes de confirmar tu compra.",
        migas=(("Mi portal", "/portal/inicio"), ("Catálogo", "/portal/catalogo"), ("Carrito", None)),
        rol="empresa",
    ):
        api = auth.cliente_portal()
        carrito = sesion.carrito
        mensajes = ui.column().classes("w-full gap-1")
        with ui.element("div").classes("db-grilla w-full"):
            with tarjeta("Productos elegidos", columna=8):
                lista = ui.element("div").classes("w-full")
            with tarjeta("Resumen", columna=4):
                resultado = ui.element("div").classes("w-full")

        calculo: dict[str, Any] = {}
        controles: dict[int, dict[str, Any]] = {}
        clave_compra: dict[str, str | None] = {"valor": None}

        def clave_actual() -> str:
            if clave_compra["valor"] is None:
                clave_compra["valor"] = uuid4().hex
            return clave_compra["valor"]

        def pintar() -> None:
            lista.clear()
            controles.clear()
            if not carrito:
                estado_vacio_dashboard(
                    "Tu carrito está vacío.",
                    "Añade productos de tu sector para empezar.",
                    icono="shopping_cart",
                    accion=lambda: boton_enlace("Ver catálogo", "/portal/catalogo"),
                )
                return
            with ui.element("div").classes("db-carrito-lineas w-full"):
                for indice, item in enumerate(carrito):
                    with ui.element("div").classes("db-carrito-linea w-full"):
                        with ui.row().classes("db-carrito-linea__cabecera w-full"):
                            ui.label(str(item.get("nombre") or "Producto")).classes(
                                "db-card__titulo"
                            )
                            ui.button(
                                icon="delete_outline",
                                on_click=lambda indice=indice: pedir_quitar(indice),
                            ).props("flat dense round").props(
                                'aria-label="Quitar producto del carrito"'
                            )
                        with ui.element("div").classes("db-carrito-linea__controles w-full"):
                            envase = selector_orquidea(
                                "Presentación",
                                opciones_empaque(item),
                                value=item["tipo_empaque"],
                                buscar=False,
                            ).classes("db-campo")
                            cantidad = numero_orquidea(
                                "Cantidad",
                                value=float(item["cantidad"]),
                                min=0.01,
                                precision=2,
                            ).classes("db-campo")
                            controles[indice] = {"envase": envase, "cantidad": cantidad}

        async def calcular_totales() -> bool:
            mensajes.clear()
            resultado.clear()
            calculo.clear()
            if not carrito:
                return False
            leido = leer_carrito(carrito, controles)
            if any(float(linea["cantidad"]) <= 0 for linea in leido):
                with mensajes:
                    ui.label("Elige una cantidad mayor a cero.").classes("orq-error")
                return False
            for item, valores in zip(carrito, leido):
                item["tipo_empaque"] = valores["tipo_empaque"]
                item["cantidad"] = valores["cantidad"]
            with resultado:
                esqueleto_dashboard(1)
            try:
                datos = await asyncio.to_thread(calcular, api, carrito)
            except ErrorApi as error:
                resultado.clear()
                mostrar_error(mensajes, error)
                return False
            except Exception:
                resultado.clear()
                with mensajes:
                    mensaje_error("No pudimos calcular el carrito. Inténtalo de nuevo.")
                return False
            calculo.update(datos)
            lineas = [
                {
                    "descripcion": (
                        f"{linea.get('descripcion') or ''} · "
                        f"{linea.get('tipo_empaque') or ''} × {linea.get('cantidad') or ''}"
                    ),
                    "subtotal": str(linea.get("subtotal") or "0.00"),
                }
                for linea in datos.get("lineas") or []
            ]
            resultado.clear()
            with resultado:
                resumen_compra(datos, lineas)
            return True

        async def confirmar() -> None:
            if not carrito:
                with mensajes:
                    ui.label("El carrito está vacío.").classes("orq-error")
                return
            mensajes.clear()
            if not await calcular_totales():
                return
            leido = leer_carrito(carrito, controles)
            if any(float(linea["cantidad"]) <= 0 for linea in leido):
                with mensajes:
                    ui.label("Elige una cantidad mayor a cero.").classes("orq-error")
                return
            lineas = [
                {
                    "producto_id": item["producto_id"],
                    "tipo_empaque": item["tipo_empaque"],
                    "cantidad": str(item["cantidad"]),
                }
                for item in carrito
            ]
            clave = clave_actual()
            try:
                respuesta = await asyncio.to_thread(comprar, api, lineas, clave)
            except ErrorApi as error:
                mostrar_error(mensajes, error)
                return
            except Exception:
                with mensajes:
                    mensaje_error("No pudimos completar la compra. Inténtalo de nuevo.")
                return
            carrito.clear()
            sesion.carrito = carrito
            clave_compra["valor"] = None
            actualizar_contador(carrito)
            with mensajes:
                ui.label("Compra confirmada. Tu factura ya está lista.").classes(
                    "orq-aviso-pedidos"
                )
            consulta = urlencode(
                {
                    "factura_id": respuesta.get("factura_id") or "",
                    "pedido_id": respuesta.get("pedido_id") or "",
                    "numero_serie": respuesta.get("numero_serie") or "",
                    "total": respuesta.get("total") or "",
                    "creado_en": respuesta.get("creado_en") or "",
                    "reutilizada": "1" if respuesta.get("reutilizada") else "0",
                }
            )
            ui.navigate.to(f"/portal/compra-exitosa?{consulta}")

        def quitar(indice: int) -> None:
            if not (0 <= indice < len(carrito)):
                return
            carrito.pop(indice)
            sesion.carrito = carrito
            clave_compra["valor"] = None
            actualizar_contador(carrito)
            mensajes.clear()
            resultado.clear()
            calculo.clear()
            notificar("Producto quitado del carrito.")
            pintar()
            if carrito:
                asyncio.create_task(calcular_totales())

        def pedir_quitar(indice: int) -> None:
            confirmar_accion(
                "Quitar del carrito",
                "Se quitará este producto. ¿Continuar?",
                lambda: quitar(indice),
                etiqueta_confirmar="Quitar",
            )

        def vaciar() -> None:
            carrito.clear()
            sesion.carrito = carrito
            clave_compra["valor"] = None
            mensajes.clear()
            resultado.clear()
            calculo.clear()
            actualizar_contador(carrito)
            notificar("Carrito vacío.")
            pintar()

        def pedir_vaciado() -> None:
            if not carrito:
                return
            confirmar_accion(
                "Vaciar el carrito",
                "Se quitarán todos los productos. ¿Continuar?",
                vaciar,
                etiqueta_confirmar="Vaciar",
            )

        with ui.element("div").classes("db-forma__acciones w-full"):
            boton_orquidea("Confirmar compra", lambda: asyncio.create_task(confirmar()))
            boton_orquidea(
                "Actualizar totales",
                lambda: asyncio.create_task(calcular_totales()),
                variante="secundario",
            )
            boton_orquidea("Vaciar", pedir_vaciado, variante="peligro")
            boton_enlace("Seguir comprando", "/portal/catalogo", variante="texto")

        pintar()
        if carrito:
            asyncio.create_task(calcular_totales())


__all__ = ["calcular", "comprar", "pagina_carrito_empresa"]
