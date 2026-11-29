"""Cifras del panel de la empresa, con la misma animación que ACETATO."""

from decimal import Decimal, InvalidOperation
from typing import Any

from nicegui import ui

from components.acetato import kpi


def _numero(valor: Any) -> Decimal:
    try:
        return Decimal(str(valor or 0))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal("0")


def tarjetas(facturas: list[dict[str, Any]], pedidos: list[dict[str, Any]]) -> None:
    """Cuatro cifras calculadas solo con lo que devolvió el backend."""
    total = sum(
        (_numero(factura.get("total")) for factura in facturas), Decimal("0")
    )
    pendientes = sum(
        1
        for pedido in pedidos
        if str(pedido.get("estado") or "") in {"pendiente", "en_proceso"}
    )
    with ui.row().classes("acetato-panel w-full gap-3 flex-wrap"):
        kpi("Facturas", len(facturas))
        kpi("Pedidos", len(pedidos))
        kpi("Por facturar", pendientes)
        kpi("Total facturado", total, dinero=True)


__all__ = ["tarjetas"]
