from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from html import escape
from typing import Any

from nicegui import ui

from components.forms import esqueleto, notificar
from components.tables import tabla_orquidea

SELLOS = {
    "emitida": ("Emitida", "orq-sello--emitida"),
    "anulada": ("Anulada", "orq-sello--anulada"),
    "en_revision": ("En revisión", "orq-sello--revision"),
    "pendiente": ("Pendiente", "orq-sello--neutro"),
}


def sello_estado(estado: str) -> Any:
    texto, clase = SELLOS.get(estado, (estado.capitalize(), "orq-sello--neutro"))
    return ui.html(
        f'<span class="orq-sello acetato-sello {clase}">{escape(texto)}</span>'
    )


def _decimal(valor: Any) -> Decimal:
    try:
        return Decimal(str(valor or 0))
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0")


def en_oferta(producto: dict[str, Any]) -> bool:
    """Un producto está en oferta cuando su descuento es mayor que cero."""
    return _decimal(producto.get("descuento_pct")) > 0


def precio_con_descuento(valor: Any, descuento_pct: Any = 0) -> str:
    """Precio ya descontado, con el mismo redondeo que usa el backend."""
    if valor is None or str(valor).strip() == "":
        return "—"
    try:
        precio = Decimal(str(valor))
    except (InvalidOperation, ValueError, TypeError):
        return str(valor)
    descuento = _decimal(descuento_pct)
    if descuento <= 0:
        return f"{precio.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}"
    neto = (precio * (Decimal("100") - descuento) / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return f"{neto:.2f}"


def total_animado(valor: str, etiqueta: str = "Total") -> Any:
    return ui.html(
        f'<div class="orq-dato"><span class="orq-dato-etiqueta">'
        f"{escape(etiqueta)}</span>"
        f'<span class="orq-total" data-valor="{escape(valor, quote=True)}">'
        f"{escape(valor)}</span></div>"
    )


def sello_emitir(numero_serie: str, titulo: str = "Emitida") -> Any:
    overlay = ui.element("div").classes("orq-sello-overlay")
    with overlay:
        ui.html(
            f'<div class="orq-sello orq-sello--gran orq-sello--emitida">'
            f"<span>{escape(titulo)}</span>"
            f"<small>{escape(numero_serie)}</small></div>"
        )
    ui.timer(1.6, overlay.delete, once=True)
    return overlay


def estado_vacio(mensaje: str, accion: str | None = None) -> Any:
    with ui.column().classes("orq-vacio w-full items-center gap-2") as contenedor:
        ui.label(mensaje).classes("orq-vacio-titulo")
        if accion:
            ui.label(accion).classes("orq-resumen")
    return contenedor


def estado_cargando(filas: int = 3) -> Any:
    with ui.column().classes("orq-cargando w-full gap-3") as contenedor:
        for _ in range(filas):
            esqueleto(20)
    return contenedor


def _valor(factura: dict[str, Any], clave: str) -> str:
    dato = factura.get(clave)
    return "" if dato is None else str(dato)


def ticket_documento(
    *,
    titulo: str = "",
    folio: str = "",
    fecha: str = "",
    estado: str = "",
    campos: tuple[tuple[str, Any], ...] = (),
    total: Any = None,
    etiqueta_total: str = "Total",
    lineas: list[dict[str, Any]] | None = None,
    columnas_lineas: list[dict[str, Any]] | None = None,
    filas_lineas: list[dict[str, Any]] | None = None,
    titulo_lineas: str | None = None,
    resumen_lineas: list[dict[str, Any]] | None = None,
    resumen_totales: dict[str, Any] | None = None,
    compacto: bool = False,
) -> Any:
    """Único documento visual: cabecera, datos, total y, si hay, líneas."""
    clases = "orq-ticket acetato-ticket w-full"
    if resumen_totales is not None:
        clases += " orq-ticket--resumen"
    with ui.element("section").classes(clases) as ticket:
        if titulo:
            ui.label(titulo).classes("orq-ticket-titulo")
        if folio or fecha or estado:
            with ui.row().classes("orq-ticket-cabecera w-full"):
                with ui.column().classes("gap-0"):
                    if folio:
                        ui.label(folio).classes("orq-ticket-folio")
                    if fecha:
                        ui.label(fecha).classes("orq-ticket-fecha")
                if estado:
                    sello_estado(estado)

        if campos:
            with ui.column().classes("orq-ticket-datos w-full"):
                for etiqueta, valor in campos:
                    texto = "" if valor is None else str(valor)
                    if not texto:
                        continue
                    with ui.element("div").classes("orq-dato"):
                        ui.label(etiqueta).classes("orq-dato-etiqueta")
                        ui.label(texto).classes("orq-dato-valor")

        if resumen_lineas:
            with ui.column().classes("orq-resumen-lineas w-full"):
                for linea in resumen_lineas:
                    with ui.row().classes("orq-resumen-linea w-full"):
                        ui.label(str(linea.get("descripcion") or "Línea")).classes(
                            "orq-resumen-descripcion"
                        )
                        ui.label(str(linea.get("importe") or "0.00")).classes(
                            "orq-resumen-importe"
                        )

        if lineas and columnas_lineas and not compacto:
            tabla_orquidea(
                list(columnas_lineas), lineas, row_key="id", titulo=titulo_lineas
            )
        if filas_lineas and columnas_lineas:
            tabla_orquidea(
                list(columnas_lineas), filas_lineas, row_key="orden", titulo=titulo_lineas
            )

        with ui.column().classes("orq-ticket-totales w-full"):
            if resumen_totales is not None:
                with ui.column().classes("orq-resumen-totales w-full"):
                    for etiqueta, clave in (
                        ("Subtotal", "subtotal"),
                        ("Descuento", "descuento_total"),
                        ("ITBMS", "itbms"),
                    ):
                        with ui.row().classes("orq-resumen-fila w-full"):
                            ui.label(etiqueta).classes("orq-dato-etiqueta")
                            ui.label(str(resumen_totales.get(clave) or "0.00")).classes(
                                "orq-resumen-cifra"
                            )
                    total_animado(str(resumen_totales.get("total") or "0.00"))
            elif total is not None:
                total_animado(str(total), etiqueta=etiqueta_total)
    return ticket


def ticket_factura(
    factura: dict[str, Any],
    columnas_lineas: list[dict[str, Any]],
    *,
    compacto: bool = False,
) -> Any:
    """Documento de la factura con los metadatos que añadió Moisés."""
    campos = (
        ("Cliente", "cliente_nombre"),
        ("RUC", "cliente_ruc"),
        ("Sucursal", "sucursal"),
        ("Vendedor", "vendedor"),
        ("Condición", "condicion_pago"),
        ("Subtotal", "subtotal"),
        ("Descuento", "descuento_total"),
        ("Base gravada", "base_gravada"),
        ("Base exenta", "base_exenta"),
        ("ITBMS", "itbms"),
        ("Portes", "portes"),
        ("Orden de compra", "orden_compra"),
        ("Código de verificación", "codigo_verificacion"),
        ("Notas", "notas"),
    )
    if compacto:
        permitidos = {
            "cliente_nombre",
            "cliente_ruc",
            "sucursal",
            "vendedor",
            "condicion_pago",
            "subtotal",
            "descuento_total",
            "itbms",
            "portes",
            "codigo_verificacion",
        }
        campos = tuple(campo for campo in campos if campo[1] in permitidos)
    return ticket_documento(
        folio=_valor(factura, "numero_serie"),
        fecha=f"Fecha {_valor(factura, 'fecha')}",
        estado=_valor(factura, "estado"),
        campos=tuple((etiqueta, _valor(factura, clave)) for etiqueta, clave in campos),
        total=_valor(factura, "total"),
        lineas=list(factura.get("lineas") or []),
        columnas_lineas=columnas_lineas,
        compacto=compacto,
    )



def ticket_resumen(
    totales: dict[str, Any],
    lineas: list[dict[str, Any]] | None = None,
    *,
    titulo: str = "Resumen de la factura",
) -> Any:
    """Ticket lateral que se actualiza mientras se llena el talonario."""
    return ticket_documento(
        titulo=titulo,
        resumen_lineas=lineas,
        resumen_totales=totales,
    )


__all__ = [
    "ticket_documento",
    "esqueleto",
    "estado_cargando",
    "estado_vacio",
    "notificar",
    "sello_emitir",
    "sello_estado",
    "tabla_orquidea",
    "ticket_factura",
    "ticket_resumen",
    "total_animado",
]
