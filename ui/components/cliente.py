"""Piezas del portal de empresa construidas con el sistema de diseño ``db-*``.

Los datos siguen viniendo del backend: aquí solo se presentan con tarjetas,
tablas y formularios del dashboard. No se calculan cifras ni se inventan estados.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterable, Mapping, Sequence
from urllib.parse import quote

from nicegui import ui

from components.dashboard.estados import badge_estado, badge_texto
from components.dashboard.formatos import fecha_hora, moneda, numero, texto
from components.dashboard.tablas import columna, tabla_dashboard


def _url_imagen(valor: Any) -> str | None:
    """Convierte la ruta guardada en una URL segura para la tarjeta."""
    dato = str(valor or "").strip()
    if not dato or ".." in dato or "\\" in dato:
        return None
    if dato.startswith(("http://", "https://")):
        return dato
    if dato.startswith("media/"):
        nombre = dato.rsplit("/", 1)[-1]
        return f"/media/{quote(nombre)}" if nombre else None
    return None


def _decimal(valor: Any) -> Decimal:
    try:
        return Decimal(str(valor or 0))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal("0")


def tarjeta_producto(
    producto: Mapping[str, Any],
    *,
    al_agregar: Callable[[dict[str, Any], float, str], None] | None = None,
    envases: Mapping[Any, str] | None = None,
    disponible: bool = True,
) -> Any:
    """Ficha de catálogo con imagen, precios reales y control de compra."""
    with ui.element("article").classes("db-card db-producto") as ficha:
        url = _url_imagen(producto.get("imagen"))
        if url:
            imagen = ui.image(url).classes("db-producto__imagen")
            imagen.props["alt"] = str(producto.get("nombre") or "Producto")
        if not disponible:
            badge_texto("No disponible", tono="neutro")
        marca = str(producto.get("marca") or "").strip()
        if marca:
            ui.label(marca.upper()).classes("db-card__subtitulo")
        ui.label(str(producto.get("nombre") or "Producto")).classes(
            "db-producto__nombre"
        )
        detalles = [str(producto.get("presentacion") or "").strip()]
        sku = str(producto.get("sku") or "").strip()
        detalles.append(f"SKU {sku}" if sku else "")
        detalles_filtrados = [dato for dato in detalles if dato]
        if detalles_filtrados:
            ui.label(" · ".join(detalles_filtrados)).classes("db-producto__razon")
        descuento = _decimal(producto.get("descuento_pct"))
        if descuento > 0:
            badge_texto(f"−{numero(descuento, 0)} %", tono="exito")

        with ui.element("div").classes("db-producto__precios w-full"):
            for etiqueta, clave in (
                ("Unidad", "precio_unidad"),
                ("Caja", "precio_caja"),
                ("Media caja", "precio_media_caja"),
            ):
                if producto.get(clave) is not None:
                    with ui.row().classes("db-producto__pie w-full"):
                        ui.label(etiqueta).classes("db-card__subtitulo")
                        ui.label(moneda(producto.get(clave))).classes("db-precio")

        if envases and al_agregar:
            with ui.element("div").classes("db-producto__acciones w-full"):
                opciones = dict(envases)
                presentacion = ui.select(
                    opciones, label="Presentación", value=next(iter(opciones)), with_input=False
                ).props("stack-label").classes("db-campo orq-campo w-full")
                cantidad = ui.number(
                    label="Cantidad", value=1.0, min=0.01, precision=2
                ).props("stack-label").classes("db-campo orq-campo w-full")
                with ui.row().classes("db-acciones items-center"):
                    ui.button(icon="remove", on_click=lambda: _adjust(cantidad, -1)).props(
                        "flat dense round"
                    ).props('aria-label="Quitar una unidad"')
                    ui.button(icon="add", on_click=lambda: _adjust(cantidad, 1)).props(
                        "flat dense round"
                    ).props('aria-label="Agregar una unidad"')
                    boton = ui.button(
                        "Añadir al carrito",
                        icon="shopping_cart",
                        on_click=lambda: al_agregar(
                            dict(producto),
                            float(cantidad.value or 0),
                            str(presentacion.value),
                        ),
                    ).classes("db-boton-suave")
                    if not disponible:
                        boton.disable()
    return ficha


def _adjust(control: Any, diferencia: float) -> None:
    """Mantiene la cantidad dentro del mínimo permitido por el backend."""
    try:
        actual = float(control.value or 0)
    except (TypeError, ValueError):
        actual = 1.0
    control.value = max(0.01, round(actual + diferencia, 2))
    control.update()


def resumen_compra(
    totales: Mapping[str, Any],
    lineas: Iterable[Mapping[str, Any]] = (),
    *,
    titulo: str = "Totales de tu compra",
) -> Any:
    """Resumen de la compra con las cifras que devuelve ``/carrito/calcular``."""
    with ui.element("section").classes("db-card db-resumen w-full") as resumen:
        ui.label(titulo).classes("db-card__titulo")
        filas = list(lineas)
        if filas:
            with ui.element("div").classes("db-resumen__lineas w-full"):
                for linea in filas:
                    with ui.row().classes("db-resumen__fila w-full"):
                        ui.label(str(linea.get("descripcion") or "Línea")).classes(
                            "db-card__subtitulo"
                        )
                        ui.label(moneda(linea.get("subtotal"))).classes("tabular-nums")
        with ui.element("div").classes("db-resumen__totales w-full"):
            for etiqueta, clave in (
                ("Subtotal", "subtotal"),
                ("Descuento", "descuento_total"),
                ("ITBMS", "itbms"),
            ):
                with ui.row().classes("db-resumen__fila w-full"):
                    ui.label(etiqueta).classes("db-card__subtitulo")
                    ui.label(moneda(totales.get(clave))).classes("tabular-nums")
            with ui.row().classes("db-resumen__fila db-resumen__fila--total w-full"):
                ui.label("Total").classes("db-card__titulo")
                ui.label(moneda(totales.get("total"))).classes("db-precio")
    return resumen


def documento_cliente(
    titulo: str,
    campos: Sequence[tuple[str, Any]],
    *,
    total: Any = None,
    estado: Any = None,
) -> Any:
    """Documento de cuenta, compra o factura con etiquetas legibles."""
    with ui.element("section").classes("db-card db-documento w-full") as documento:
        with ui.element("header").classes("db-card__cabecera"):
            ui.label(titulo).classes("db-card__titulo")
            if estado is not None:
                badge_estado(estado)
        with ui.element("dl").classes("db-documento__campos w-full"):
            for etiqueta, valor in campos:
                if valor is None or str(valor).strip() == "":
                    continue
                with ui.element("div").classes("db-documento__campo"):
                    ui.label(etiqueta).classes("db-documento__etiqueta")
                    ui.label(str(valor)).classes("db-documento__valor")
        if total is not None:
            with ui.row().classes("db-documento__total w-full"):
                ui.label("Total").classes("db-card__subtitulo")
                ui.label(moneda(total)).classes("db-precio")
    return documento


def detalle_pedido(pedido: Mapping[str, Any]) -> Any:
    """Detalle real de un pedido; cada línea viene del endpoint del pedido."""
    with ui.element("section").classes("db-card w-full") as detalle:
        with ui.element("header").classes("db-card__cabecera"):
            ui.label(f"Pedido #{pedido.get('id') or ''}").classes("db-card__titulo")
            badge_estado(pedido.get("estado"))
        campos = [
            ("Fecha y hora", fecha_hora(pedido.get("fecha_creacion"))),
            ("Total estimado", moneda(pedido.get("total_estimado"))),
            (
                "Factura",
                f"#{pedido.get('factura_generada_id')}"
                if pedido.get("factura_generada_id")
                else "Sin factura",
            ),
            ("Notas", texto(pedido.get("notas"))),
        ]
        documento_cliente("Datos del pedido", campos)
        lineas = list(pedido.get("lineas") or [])
        if lineas:
            columnas = [
                columna("producto", "Producto"),
                columna("tipo_empaque", "Presentación"),
                columna("cantidad", "Cantidad", tipo="decimal", alineacion="right"),
                columna("subtotal", "Subtotal", tipo="moneda", alineacion="right"),
            ]
            filas = [
                {
                    "id": linea.get("id") or indice,
                    "producto": f"Producto #{linea.get('producto_id') or ''}",
                    "tipo_empaque": str(linea.get("tipo_empaque") or ""),
                    "cantidad": linea.get("cantidad"),
                    "subtotal": linea.get("subtotal"),
                }
                for indice, linea in enumerate(lineas)
            ]
            tabla_dashboard(filas, columnas, row_key="id", pagination=5, titulo="Líneas")
        else:
            ui.label("Este pedido no tiene líneas registradas.").classes(
                "db-card__subtitulo"
            )
    return detalle


__all__ = [
    "documento_cliente",
    "detalle_pedido",
    "resumen_compra",
    "tarjeta_producto",
]
