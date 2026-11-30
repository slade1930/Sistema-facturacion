"""Gráficas ECharts del sistema de diseño, con tema unificado.

Se conserva `grafico()` (barras CSS del portal antiguo) para pantallas que aún
no se migraron; el resto usa `ui.echart` sin dependencias nuevas.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Mapping, Sequence

from nicegui import app, ui

from components.shared import estado_vacio
from theme import color_principal, tema_echarts

# Se serializa con clipboard dynamic properties de NiceGUI: la clave ":formatter"
# se convierte en función JavaScript antes de entregársela a ECharts.
FORMATEADOR_MONEDA = (
    "function(params){const p=Array.isArray(params)?params[0]:params;"
    "const v=Number(p.value&&p.value.value!==undefined?p.value.value:p.value||0);"
    "const n=new Intl.NumberFormat('es-ES',{minimumFractionDigits:2,"
    "maximumFractionDigits:2}).format(v);"
    "return (p.axisValue||p.name||'')+'<br/>'+p.seriesName+': $ '+n;}"
)
FORMATEADOR_NUMERO = (
    "function(params){const p=Array.isArray(params)?params[0]:params;"
    "const v=Number(p.value&&p.value.value!==undefined?p.value.value:p.value||0);"
    "const n=new Intl.NumberFormat('es-ES',{maximumFractionDigits:1}).format(v);"
    "return (p.axisValue||p.name||'')+'<br/>'+p.seriesName+': '+n;}"
)


def _oscuro() -> bool:
    try:
        return bool(app.storage.user.get("db_modo_oscuro", False))
    except Exception:
        return False


def _numero(valor: Any) -> float:
    try:
        return float(Decimal(str(valor or 0)))
    except (InvalidOperation, TypeError, ValueError):
        return 0.0


def _rgba(color: str, alfa: float) -> str:
    color = color.lstrip("#")
    if len(color) != 6:
        return color
    canales = [int(color[i : i + 2], 16) for i in (0, 2, 4)]
    return f"rgba({canales[0]}, {canales[1]}, {canales[2]}, {alfa})"


def _grafica(opciones: dict[str, Any], altura: int = 280) -> Any:
    tema = tema_echarts(oscuro=_oscuro())
    grafico = ui.echart(opciones, theme=tema)
    grafico.classes("w-full")
    grafico.style(f"height: {altura}px; min-height: {altura}px")
    return grafico


def _base(titulo: str = "", *, moneda: bool = True) -> dict[str, Any]:
    opciones: dict[str, Any] = {
        "animation": True,
        "tooltip": {
            "trigger": "axis",
            ":formatter": FORMATEADOR_MONEDA if moneda else FORMATEADOR_NUMERO,
        },
        "legend": {"show": True, "top": 0, "left": "center"},
    }
    if titulo:
        opciones["title"] = {
            "text": titulo,
            "left": 0,
            "top": 0,
            "textStyle": {"fontSize": 13, "fontWeight": 600},
        }
    return opciones


def area_pronostico(
    periodos: Sequence[Any],
    valores: Sequence[Any],
    pronostico: Mapping[str, Any] | None = None,
    *,
    titulo: str = "",
    altura: int = 300,
    etiqueta: str = "Real",
) -> Any | None:
    """Área real + línea de pronóstico con banda suave y transición animada."""
    if not periodos or not valores:
        estado_vacio("Todavía no hay datos para esta gráfica.")
        return None

    categorias = [str(p) for p in periodos]
    historicos = [_numero(v) for v in valores]
    datos_reales = list(historicos)
    datos_previstos: list[float | None] = []
    banda: list[list[str]] | None = None

    if pronostico and pronostico.get("evaluado") and (pronostico.get("resultado") or {}).get("valores"):
        resultado = pronostico["resultado"]
        futuros = [str(p) for p in (resultado.get("periodos") or [])]
        predicciones = [_numero(v) for v in (resultado.get("valores") or [])]
        categorias += futuros
        datos_reales += [None] * len(futuros)
        datos_previstos = [None] * len(historicos) + predicciones
        if futuros:
            banda = [[{"xAxis": futuros[0]}, {"xAxis": futuros[-1]}]]

    principal = color_principal()
    series: list[dict[str, Any]] = [
        {
            "name": etiqueta,
            "type": "line",
            "smooth": 0.35,
            "symbol": "circle",
            "symbolSize": 6,
            "data": datos_reales,
            "lineStyle": {"width": 3, "color": principal},
            "itemStyle": {"color": principal},
            "areaStyle": {
                "color": {
                    "type": "linear",
                    "x": 0,
                    "y": 0,
                    "x2": 0,
                    "y2": 1,
                    "colorStops": [
                        {"offset": 0, "color": _rgba(principal, 0.28)},
                        {"offset": 1, "color": _rgba(principal, 0.01)},
                    ],
                }
            },
        }
    ]
    if datos_previstos:
        serie: dict[str, Any] = {
            "name": "Pronóstico",
            "type": "line",
            "smooth": 0.3,
            "symbol": "emptyCircle",
            "symbolSize": 7,
            "data": datos_previstos,
            "lineStyle": {"width": 2, "type": "dashed", "color": "#2563EB"},
            "itemStyle": {"color": "#2563EB"},
        }
        if banda:
            serie["markArea"] = {
                "silent": True,
                "itemStyle": {"color": _rgba("#2563EB", 0.08)},
                "data": banda,
                "label": {"show": False},
            }
        series.append(serie)

    opciones = _base(titulo)
    opciones.update(
        {
            "grid": {"left": 8, "right": 18, "top": 34, "bottom": 6, "containLabel": True},
            "xAxis": {"type": "category", "boundaryGap": False, "data": categorias},
            "yAxis": {"type": "value", "min": 0, "axisLabel": {":formatter": FORMATEADOR_NUMERO}},
            "series": series,
        }
    )
    return _grafica(opciones, altura)


def barras(
    categorias: Sequence[Any],
    valores: Sequence[Any],
    *,
    titulo: str = "",
    altura: int = 280,
    etiqueta: str = "Total",
    horizontal: bool = False,
) -> Any | None:
    """Barras redondeadas, con ejes limpios y tooltips en local."""
    if not categorias or not valores:
        estado_vacio("Todavía no hay datos para esta gráfica.")
        return None
    principal = color_principal()
    datos = [_numero(v) for v in valores]
    eje_categoria = {
        "type": "category",
        "data": [str(c) for c in categorias],
        "axisLabel": {"hideOverlap": True},
    }
    eje_valor = {"type": "value", "min": 0}
    opciones = _base(titulo)
    opciones.update(
        {
            "grid": {"left": 8, "right": 22, "top": 34, "bottom": 6, "containLabel": True},
            "xAxis": eje_valor if horizontal else eje_categoria,
            "yAxis": eje_categoria if horizontal else eje_valor,
            "series": [
                {
                    "name": etiqueta,
                    "type": "bar",
                    "data": datos,
                    "barMaxWidth": 26,
                    "itemStyle": {
                        "borderRadius": [6, 6, 0, 0] if not horizontal else [0, 6, 6, 0],
                        "color": {
                            "type": "linear",
                            "x": 0,
                            "y": 0,
                            "x2": 1 if horizontal else 0,
                            "y2": 0 if horizontal else 1,
                            "colorStops": [
                                {"offset": 0, "color": principal},
                                {"offset": 1, "color": _rgba("#2563EB", 0.75)},
                            ],
                        },
                    },
                }
            ],
        }
    )
    return _grafica(opciones, altura)


def horizontales(items: Sequence[Mapping[str, Any]], **kwargs: Any) -> Any | None:
    """Ranking horizontal: nombre + valor, sin depender de AG Grid."""
    return barras(
        [str(item.get("nombre") or item.get("label") or "") for item in items],
        [item.get("valor", item.get("importe", item.get("unidades"))) for item in items],
        horizontal=True,
        **kwargs,
    )


def donas(items: Sequence[Mapping[str, Any]], *, titulo: str = "", altura: int = 280) -> Any | None:
    datos = [
        {"name": str(item.get("nombre") or item.get("label") or ""), "value": _numero(item.get("valor", item.get("importe", item.get("cantidad"))))}
        for item in items
        if _numero(item.get("valor", item.get("importe", item.get("cantidad")))) > 0
    ]
    if not datos:
        estado_vacio("Todavía no hay distribución para mostrar.")
        return None
    opciones = _base(titulo, moneda=False)
    opciones["tooltip"] = {
        "trigger": "item",
        ":formatter": "function(p){const n=new Intl.NumberFormat('es-ES').format(p.value);return p.name+': '+n+' ('+p.percent+'%)';}",
    }
    opciones.update(
        {
            "legend": {"bottom": 0, "left": "center", "icon": "circle", "itemWidth": 9, "itemHeight": 9},
            "series": [
                {
                    "name": "Distribución",
                    "type": "pie",
                    "radius": ["48%", "72%"],
                    "center": ["50%", "45%"],
                    "avoidLabelOverlap": True,
                    "itemStyle": {"borderColor": "transparent", "borderWidth": 2, "borderRadius": 6},
                    "label": {"show": False},
                    "emphasis": {"label": {"show": True, "fontSize": 13, "fontWeight": "bold"}},
                    "data": datos,
                }
            ],
        }
    )
    return _grafica(opciones, altura)


def gauge(valor: Any, total: Any, *, titulo: str = "", altura: int = 240, etiqueta: str = "") -> Any:
    """Medidor para estado de modelos y avance de reentrenamiento."""
    actual, maximo = _numero(valor), _numero(total)
    porcentaje = min(100.0, max(0.0, actual / maximo * 100)) if maximo else 0.0
    principal = color_principal()
    opciones = {
        "series": [
            {
                "type": "gauge",
                "startAngle": 210,
                "endAngle": -30,
                "min": 0,
                "max": 100,
                "progress": {"show": True, "width": 14, "roundCap": True, "itemStyle": {"color": principal}},
                "axisLine": {"lineStyle": {"width": 14, "color": [[1, "#E2E8F0"]]}},
                "pointer": {"show": False},
                "axisTick": {"show": False},
                "splitLine": {"show": False},
                "axisLabel": {"show": False},
                "anchor": {"show": False},
                "title": {"show": bool(etiqueta), "offsetCenter": [0, "32%"], "fontSize": 12},
                "detail": {
                    "valueAnimation": True,
                    "formatter": "{value}%",
                    "offsetCenter": [0, "0%"],
                    "fontSize": 28,
                    "fontWeight": 700,
                },
                "data": [{"value": round(porcentaje, 1), "name": etiqueta}],
            }
        ]
    }
    return _grafica(opciones, altura)


def heatmap(
    filas: Sequence[Any],
    columnas: Sequence[Any],
    valores: Sequence[Sequence[Any]],
    *,
    titulo: str = "",
    altura: int = 300,
) -> Any | None:
    if not valores:
        estado_vacio("Todavía no hay actividad para el mapa de calor.")
        return None
    datos = [
        [indice_col, indice_fila, _numero(valor)]
        for indice_fila, fila in enumerate(valores)
        for indice_col, valor in enumerate(fila)
    ]
    mayor = max((dato[2] for dato in datos), default=0.0) or 1.0
    principal = color_principal()
    opciones = {
        "tooltip": {"position": "top", ":formatter": FORMATEADOR_NUMERO},
        "grid": {"left": 8, "right": 12, "top": 34, "bottom": 24, "containLabel": True},
        "xAxis": {"type": "category", "data": [str(c) for c in columnas], "splitArea": {"show": True}},
        "yAxis": {"type": "category", "data": [str(f) for f in filas], "splitArea": {"show": True}},
        "visualMap": {
            "min": 0,
            "max": mayor,
            "calculable": True,
            "orient": "horizontal",
            "left": "center",
            "bottom": 0,
            "inRange": {"color": [_rgba(principal, 0.08), principal]},
        },
        "series": [
            {
                "name": "Actividad",
                "type": "heatmap",
                "data": datos,
                "itemStyle": {"borderColor": "#FFFFFF", "borderWidth": 2, "borderRadius": 4},
                "emphasis": {"itemStyle": {"shadowBlur": 8, "shadowColor": "rgba(0,0,0,.2)"}},
            }
        ],
    }
    if titulo:
        opciones["title"] = {"text": titulo, "left": 0, "top": 0, "textStyle": {"fontSize": 13}}
    return _grafica(opciones, altura)


def radar(
    indicadores: Sequence[str],
    valores: Sequence[Any],
    *,
    titulo: str = "",
    altura: int = 300,
    maximo: float = 100,
) -> Any | None:
    if not indicadores:
        estado_vacio("Todavía no hay indicadores para comparar.")
        return None
    opciones = {
        "tooltip": {},
        "legend": {"bottom": 0},
        "radar": {
            "center": ["50%", "48%"],
            "radius": "62%",
            "indicator": [{"name": str(i), "max": maximo} for i in indicadores],
            "axisName": {"color": "#64748B", "fontSize": 11},
            "splitLine": {"lineStyle": {"color": "#E2E8F0"}},
            "splitArea": {"areaStyle": {"color": ["rgba(109,94,248,.03)", "rgba(109,94,248,.07)"]}},
        },
        "series": [
            {
                "name": "Desempeño",
                "type": "radar",
                "data": [
                    {
                        "value": [_numero(v) for v in valores],
                        "name": "Este mes",
                        "areaStyle": {"color": _rgba(color_principal(), 0.25)},
                        "lineStyle": {"color": color_principal(), "width": 2},
                    }
                ],
            }
        ],
    }
    if titulo:
        opciones["title"] = {"text": titulo, "left": 0, "top": 0, "textStyle": {"fontSize": 13}}
    return _grafica(opciones, altura)


def sparkline(valores: Iterable[Any], *, color: str | None = None) -> Any | None:
    datos = [_numero(v) for v in valores]
    if not datos:
        return None
    tono = color or color_principal()
    opciones = {
        "grid": {"left": 0, "right": 0, "top": 2, "bottom": 2},
        "xAxis": {"type": "category", "show": False, "data": [str(i) for i in range(len(datos))]},
        "yAxis": {"type": "value", "show": False, "min": "dataMin"},
        "series": [
            {
                "type": "line",
                "data": datos,
                "smooth": 0.4,
                "symbol": "none",
                "lineStyle": {"width": 2, "color": tono},
                "areaStyle": {
                    "color": {
                        "type": "linear",
                        "x": 0,
                        "y": 0,
                        "x2": 0,
                        "y2": 1,
                        "colorStops": [
                            {"offset": 0, "color": _rgba(tono, 0.3)},
                            {"offset": 1, "color": _rgba(tono, 0)},
                        ],
                    }
                },
            }
        ],
    }
    return _grafica(opciones, 36)


# ---------- Compatibilidad con el portal anterior ----------

def _ancho(valor: float, mayor: float) -> int:
    if mayor <= 0:
        return 0
    return max(4, min(100, int(round(valor / mayor * 100))))


def grafico(facturas: list[dict[str, Any]]) -> None:
    """Barras por fecha, sin librerías nuevas y sin cálculos de facturación."""
    if not facturas:
        estado_vacio("Todavía no hay facturas para graficar.")
        return
    por_fecha: dict[str, float] = {}
    for factura in facturas:
        fecha = str(factura.get("fecha") or "Sin fecha")
        por_fecha[fecha] = por_fecha.get(fecha, 0.0) + _numero(factura.get("total"))
    mayor = max(por_fecha.values(), default=0.0)
    with ui.column().classes("w-full gap-2"):
        for fecha, importe in list(por_fecha.items())[:8]:
            ui.label(f"{fecha} · {importe:.2f}").classes("orq-bloque-ayuda")
            ui.html(
                '<div class="acetato-barra-fondo w-full">'
                '<div class="acetato-barra-relleno" '
                f'style="--acetato-barra-factor:{_ancho(importe, mayor) / 100:.2f}"></div>'
                "</div>",
                sanitize=False,
            )


__all__ = [
    "area_pronostico",
    "barras",
    "donas",
    "gauge",
    "grafico",
    "heatmap",
    "horizontales",
    "radar",
    "sparkline",
]
