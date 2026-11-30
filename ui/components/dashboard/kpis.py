"""Tarjetas KPI con variación, icono y sparkline opcional."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Sequence

from nicegui import ui

from components.dashboard.estados import tarjeta
from components.dashboard.formatos import moneda, numero, variacion as calcular_variacion
from components.dashboard.graficos import sparkline


def texto_kpi(valor: Any, formato: str = "numero") -> str:
    """Mismo formato que usa `kpi` para el valor, sin repintar la tarjeta."""
    if isinstance(valor, (int, float, Decimal)):
        return (
            moneda(valor)
            if formato == "moneda"
            else numero(valor, 0 if float(valor).is_integer() else 2)
        )
    return str(valor)


def actualizar_valor_kpi(etiqueta: Any, valor: Any, *, formato: str = "numero") -> None:
    """Cambia solo la cifra de un KPI ya pintado (por ejemplo, 5 a 4)."""
    etiqueta.set_text(texto_kpi(valor, formato))


def kpi(
    etiqueta: str,
    valor: Any,
    *,
    anterior: Any = None,
    serie: Sequence[Any] | None = None,
    icono: str = "",
    columna: int = 3,
    pie: str = "",
    mostrar_variacion: bool = True,
    formato: str = "numero",
) -> Any:
    """KPI accesible: número, delta con flecha y texto, y minigráfica.

    `formato="moneda"` presenta el valor como `$ 1.234,50` sin perder el
    número original, que sigue usándose para la variación y la sparkline.
    Devuelve la etiqueta del valor para poder actualizar solo la cifra con
    `actualizar_valor_kpi`; quienes ignoran el retorno siguen funcionando igual.
    """
    with tarjeta(columna=columna, interactiva=True):
        with ui.element("div").classes("db-kpi__etiqueta"):
            if icono:
                ui.html(
                    f'<span class="db-sidebar__icono" aria-hidden="true">{icono}</span>',
                    sanitize=False,
                )
            ui.label(etiqueta)
        etiqueta_valor = ui.label(texto_kpi(valor, formato)).classes("db-kpi__valor")
        with ui.element("div").classes("db-kpi__pie"):
            if pie:
                ui.label(pie)
            if mostrar_variacion and anterior is not None:
                dato = calcular_variacion(valor, anterior)
                if dato:
                    texto_delta, tono = dato
                    with ui.element("span").classes(f"db-kpi__variacion db-kpi__variacion--{tono}"):
                        ui.label(texto_delta)
                else:
                    ui.label("Sin comparación").classes("db-card__subtitulo")
        if serie:
            with ui.element("div").classes("db-sparkline w-full"):
                sparkline(serie)
    return etiqueta_valor


__all__ = ["actualizar_valor_kpi", "kpi", "texto_kpi"]
