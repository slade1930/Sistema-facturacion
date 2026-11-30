"""Sistema de diseño de los dashboards.

Tokens únicos para portal de empresas, administración y pantallas de ML.
No agrega dependencias: usa Tailwind/Quasar, ECharts y AG Grid de NiceGUI.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from nicegui import ui

from state.cliente_api import ClienteApi

ARCHIVO_CSS = Path(__file__).parent / "static" / "dashboard" / "theme.css"

COLOR_PRINCIPAL_PREDETERMINADO = "#6D5EF8"

TOKENS: dict[str, Any] = {
    "primario": COLOR_PRINCIPAL_PREDETERMINADO,
    "neutros": {
        "50": "#F8FAFC",
        "100": "#F1F5F9",
        "200": "#E2E8F0",
        "300": "#CBD5E1",
        "400": "#94A3B8",
        "500": "#64748B",
        "600": "#475569",
        "700": "#334155",
        "800": "#1E293B",
        "900": "#0F172A",
        "950": "#020617",
    },
    "semanticos": {
        "exito": "#16A34A",
        "alerta": "#F59E0B",
        "error": "#DC2626",
        "info": "#2563EB",
    },
    "tipografia": {
        "familia": "Inter",
        "cuerpo": "14px",
        "titulo": "24px",
        "kpi": "32px",
        "pesos": (400, 500, 600, 700),
    },
    "espaciados": {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24, "2xl": 32},
    "radios": {"sm": 8, "md": 12, "lg": 16, "pill": 999},
    "sombras": {
        "tarjeta": "0 1px 2px rgba(15,23,42,.05), 0 8px 24px rgba(15,23,42,.06)",
        "elevada": "0 12px 32px rgba(15,23,42,.12)",
    },
}


def _mezclar(color: str, destino: str, proporcion: float) -> str:
    """Mezcla dos colores hex para derivar matices sin dependencias."""
    origen = [int(color[i : i + 2], 16) for i in (1, 3, 5)]
    final = [int(destino[i : i + 2], 16) for i in (1, 3, 5)]
    canales = [
        round(a + (b - a) * proporcion) for a, b in zip(origen, final)
    ]
    return "#" + "".join(f"{min(255, max(0, c)):02X}" for c in canales)


@lru_cache(maxsize=1)
def color_principal() -> str:
    """Respeta `color_principal` de configuracion_negocio cuando es válido."""
    try:
        datos = ClienteApi(timeout=2).get("/api/v1/configuracion")
        candidato = str((datos or {}).get("color_principal") or "").strip()
    except Exception:
        candidato = ""
    if re.fullmatch(r"#[0-9A-Fa-f]{6}", candidato):
        return candidato.upper()
    return COLOR_PRINCIPAL_PREDETERMINADO


def variables_css() -> str:
    """Variables CSS con el color principal ya derivado."""
    principal = color_principal()
    sem = TOKENS["semanticos"]
    neu = TOKENS["neutros"]
    lines = [
        "--db-surface: #FFFFFF;",
        f"--db-primary: {principal};",
        f"--db-primary-strong: {_mezclar(principal, '#000000', 0.18)};",
        f"--db-primary-soft: {_mezclar(principal, '#FFFFFF', 0.90)};",
        f"--db-primary-border: {_mezclar(principal, '#FFFFFF', 0.72)};",
        f"--db-success: {sem['exito']};",
        f"--db-warning: {sem['alerta']};",
        f"--db-error: {sem['error']};",
        f"--db-info: {sem['info']};",
    ]
    for clave, valor in neu.items():
        lines.append(f"--db-neutral-{clave}: {valor};")
    for clave, valor in TOKENS["espaciados"].items():
        lines.append(f"--db-space-{clave}: {valor}px;")
    for clave, valor in TOKENS["radios"].items():
        lines.append(f"--db-radius-{clave}: {valor}px;")
    lines.extend(
        [
            f"--db-shadow-card: {TOKENS['sombras']['tarjeta']};",
            f"--db-shadow-float: {TOKENS['sombras']['elevada']};",
        ]
    )
    return "\n".join(lines)


def inyectar_tema() -> None:
    """Inyecta fuentes y tokens. Llamar una sola vez al arrancar la UI."""
    css = ARCHIVO_CSS.read_text(encoding="utf-8")
    ui.add_head_html(
        f"<style>:root {{\n{variables_css()}\n}}\n{css}</style>", shared=True
    )


def tema_echarts(*, oscuro: bool = False) -> dict[str, Any]:
    """Tema ECharts compartido por todas las gráficas de la aplicación."""
    principal = color_principal()
    texto = "#E2E8F0" if oscuro else TOKENS["neutros"]["700"]
    texto_suave = "#94A3B8" if oscuro else TOKENS["neutros"]["500"]
    rejilla = "#334155" if oscuro else TOKENS["neutros"]["200"]
    fondo = "#0F172A" if oscuro else "#FFFFFF"
    return {
        "color": [
            principal,
            TOKENS["semanticos"]["info"],
            TOKENS["semanticos"]["exito"],
            TOKENS["semanticos"]["alerta"],
            TOKENS["semanticos"]["error"],
            "#8B5CF6",
        ],
        "backgroundColor": "transparent",
        "textStyle": {"fontFamily": "Inter", "color": texto, "fontSize": 12},
        "animationDuration": 650,
        "animationEasing": "cubicOut",
        "grid": {
            "left": 8,
            "right": 12,
            "top": 28,
            "bottom": 4,
            "containLabel": True,
        },
        "tooltip": {
            "trigger": "axis",
            "backgroundColor": fondo,
            "borderColor": rejilla,
            "borderWidth": 1,
            "textStyle": {"color": texto, "fontFamily": "Inter", "fontSize": 12},
            "axisPointer": {"type": "line", "lineStyle": {"color": rejilla}},
        },
        "legend": {
            "top": 0,
            "right": 0,
            "icon": "roundRect",
            "itemWidth": 10,
            "itemHeight": 10,
            "textStyle": {"color": texto_suave},
        },
        "categoryAxis": {
            "axisLine": {"lineStyle": {"color": rejilla}},
            "axisTick": {"show": False},
            "axisLabel": {"color": texto_suave, "hideOverlap": True},
            "splitLine": {"show": False},
        },
        "valueAxis": {
            "axisLine": {"show": False},
            "axisTick": {"show": False},
            "axisLabel": {"color": texto_suave, "formatter": "{value}"},
            "splitLine": {"lineStyle": {"color": rejilla, "type": "dashed"}},
        },
    }


__all__ = [
    "TOKENS",
    "color_principal",
    "inyectar_tema",
    "tema_echarts",
    "variables_css",
]
