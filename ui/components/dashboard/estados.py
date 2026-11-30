"""Encabezados, tarjetas, badges y estados vacíos del sistema de diseño."""

from __future__ import annotations

from contextlib import contextmanager
from html import escape
from typing import Any, Callable, Iterable, Iterator, Mapping

from nicegui import ui

from components.dashboard.formatos import numero

ESTADOS: dict[str, tuple[str, str, str]] = {
    "emitida": ("check_circle", "Emitida", "exito"),
    "pagada": ("check_circle", "Pagada", "exito"),
    "activo": ("check_circle", "Activo", "exito"),
    "activa": ("check_circle", "Activa", "exito"),
    "revisada_legitima": ("verified", "Revisada: legítima", "exito"),
    "pendiente": ("schedule", "Pendiente", "alerta"),
    "en_proceso": ("autorenew", "En proceso", "info"),
    "en_revision": ("fact_check", "En revisión", "alerta"),
    "anulada": ("cancel", "Anulada", "error"),
    "escalada": ("priority_high", "Escalada", "error"),
    "inactivo": ("pause_circle", "Inactivo", "neutro"),
    "inactiva": ("pause_circle", "Inactiva", "neutro"),
}


def badge_estado(estado: Any, *, texto: str | None = None) -> None:
    """Badge con icono y texto: el color nunca es el único indicador."""
    clave = str(estado or "").strip().lower()
    icono, etiqueta, tono = ESTADOS.get(clave, ("info", clave.replace("_", " ") or "—", "neutro"))
    with ui.element("span").classes(f"db-badge db-badge--{tono}"):
        ui.html(f'<span class="db-sidebar__icono" aria-hidden="true">{icono}</span>', sanitize=False)
        ui.label(texto or etiqueta)


def badge_texto(texto_: Any, *, tono: str = "primario", icono: str = "") -> None:
    with ui.element("span").classes(f"db-badge db-badge--{tono}"):
        if icono:
            ui.html(f'<span class="db-sidebar__icono" aria-hidden="true">{icono}</span>', sanitize=False)
        ui.label(str(texto_))


def encabezado(
    titulo: str,
    subtitulo: str = "",
    migas: Iterable[tuple[str, str | None]] | None = None,
    acciones: Callable[[], None] | None = None,
) -> None:
    """Título, breadcrumbs y zona de acciones de una pantalla de dashboard."""
    with ui.element("header").classes("db-encabezado w-full"):
        with ui.column().classes("gap-0"):
            if migas:
                with ui.element("nav").classes("db-migas").props('aria-label="Ruta de navegación"'):
                    for indice, (etiqueta, ruta) in enumerate(migas):
                        if indice:
                            ui.label("/").classes("opacity-60")
                        if ruta:
                            ui.link(etiqueta, ruta)
                        else:
                            ui.label(etiqueta)
            ui.label(titulo).classes("db-titulo")
            if subtitulo:
                ui.label(subtitulo).classes("db-subtitulo")
        if acciones is not None:
            with ui.element("div").classes("db-acciones"):
                acciones()


@contextmanager
def tarjeta(
    titulo: str | None = None,
    subtitulo: str | None = None,
    *,
    columna: int = 12,
    interactiva: bool = False,
    acciones: Callable[[], None] | None = None,
) -> Iterator[Any]:
    """Contenedor estándar: 12 columnas, radios y sombras suaves."""
    clases = f"db-card db-col-{columna if columna in (3, 4, 5, 6, 8, 12) else 12}"
    if interactiva:
        clases += " db-card--interactiva"
    with ui.element("section").classes(clases) as contenedor:
        if titulo or acciones:
            with ui.element("header").classes("db-card__cabecera"):
                with ui.column().classes("gap-0"):
                    if titulo:
                        ui.label(titulo).classes("db-card__titulo")
                    if subtitulo:
                        ui.label(subtitulo).classes("db-card__subtitulo")
                if acciones is not None:
                    with ui.element("div").classes("db-acciones"):
                        acciones()
        yield contenedor


def estado_vacio_dashboard(
    titulo: str, mensaje: str = "", icono: str = "inbox", *, accion: Callable[[], None] | None = None
) -> None:
    """Estado vacío con explicación y, si aplica, una acción concreta."""
    with ui.element("div").classes("db-estado-vacio w-full").props('role="status"'):
        ui.html(f'<span class="db-estado-vacio__icono" aria-hidden="true">{escape(icono)}</span>', sanitize=False)
        ui.label(titulo).classes("db-card__titulo")
        if mensaje:
            ui.label(mensaje)
        if accion is not None:
            accion()


def esqueleto_dashboard(cantidad: int = 4) -> None:
    """Carga diferida: bloques animados con la misma grilla que el contenido."""
    with ui.element("div").classes("db-grilla w-full").props('aria-busy="true"'):
        for _ in range(cantidad):
            with ui.element("div").classes("db-card db-col-3"):
                ui.element("div").classes("db-skeleton w-full").style("height: 12px; width: 45%")
                ui.element("div").classes("db-skeleton w-full").style("height: 32px; margin-top: 16px")
                ui.element("div").classes("db-skeleton w-full").style("height: 10px; margin-top: 12px; width: 70%")


def barra_progreso(valor: Any, total: Any) -> None:
    """Progreso accesible: número + barra, no solo color."""
    actual, maximo = float(valor or 0), float(total or 0)
    porcentaje = max(0.0, min(100.0, actual / maximo * 100)) if maximo else 0.0
    ui.label(f"{numero(actual, 0)} / {numero(maximo, 0)} · {numero(porcentaje, 0)} %").classes(
        "db-card__subtitulo"
    )
    with ui.element("div").classes("db-barra-progreso w-full").props(
        f'role="progressbar" aria-valuenow="{porcentaje:.0f}" aria-valuemin="0" aria-valuemax="100"'
    ):
        ui.element("div").style(f"width: {porcentaje:.1f}%")


def sello_evaluado(evaluado: bool, modelo: str | None = None) -> None:
    """Estado de los modelos de ML, con motivo legible cuando no hay evaluación."""
    if evaluado:
        badge_estado("activo", texto=f"Modelo activo{f': {modelo}' if modelo else ''}")
    else:
        badge_estado("pendiente", texto="Modelo sin evaluar")


def tabla_resumen(datos: Mapping[str, Any], claves: Iterable[str]) -> None:
    """Pares etiqueta/valor usados en los paneles ML."""
    nombres = {
        "mae": "Error absoluto medio",
        "rmse": "Raíz del error cuadrático",
        "smape": "Error porcentual simétrico",
        "meses": "Meses evaluados",
        "facturas": "Facturas evaluadas",
        "umbral": "Umbral de anomalía",
        "entrenado_en": "Entrenado el",
        "modelo": "Modelo",
    }
    with ui.element("div").classes("grid grid-cols-1 sm:grid-cols-2 gap-3 w-full"):
        for clave in claves:
            if clave not in datos:
                continue
            with ui.element("div").classes("db-card--interactiva db-card"):
                ui.label(nombres.get(clave, clave.replace("_", " ").capitalize())).classes("db-card__subtitulo")
                valor = datos[clave]
                ui.label(numero(valor, 2) if isinstance(valor, (int, float)) else str(valor)).classes("db-kpi__valor")


__all__ = [
    "badge_estado",
    "badge_texto",
    "barra_progreso",
    "encabezado",
    "esqueleto_dashboard",
    "estado_vacio_dashboard",
    "sello_evaluado",
    "tabla_resumen",
    "tarjeta",
]
