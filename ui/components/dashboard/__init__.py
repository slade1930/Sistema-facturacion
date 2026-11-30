"""Componentes reutilizables de los dashboards de empresa y administración.

Se conservan las funciones originales (`grafico`, `ranking`, `recomendaciones`,
`tarjetas`) y se suman las piezas del sistema de diseño.
"""

from components.dashboard import admin, estados, formatos, graficos, kpis, layout, tablas
from components.dashboard.estados import (
    badge_estado,
    badge_texto,
    encabezado,
    esqueleto_dashboard,
    estado_vacio_dashboard,
    sello_evaluado,
    tarjeta,
)
from components.dashboard.graficos import (
    area_pronostico,
    barras,
    donas,
    gauge,
    grafico,
    heatmap,
    horizontales,
    radar,
    sparkline,
)
from components.dashboard.admin import dashboard_admin
from components.dashboard.kpis import kpi
from components.dashboard.layout import construir_shell, dashboard
from components.dashboard.ranking import ranking
from components.dashboard.recomendaciones import recomendaciones
from components.dashboard.tablas import botones_exportar, columna, tabla_dashboard
from components.dashboard.tarjetas import tarjetas

__all__ = [
    "area_pronostico",
    "badge_estado",
    "badge_texto",
    "barras",
    "botones_exportar",
    "columna",
    "admin",
    "construir_shell",
    "dashboard",
    "dashboard_admin",
    "donas",
    "encabezado",
    "esqueleto_dashboard",
    "estado_vacio_dashboard",
    "estados",
    "formatos",
    "gauge",
    "grafico",
    "graficos",
    "heatmap",
    "horizontales",
    "kpi",
    "kpis",
    "layout",
    "radar",
    "ranking",
    "recomendaciones",
    "sello_evaluado",
    "sparkline",
    "tabla_dashboard",
    "tablas",
    "tarjeta",
    "tarjetas",
]
