"""Tablas elegantes y exportaciones reutilizables en los dashboards."""

from __future__ import annotations

from typing import Any, Callable, Iterable, Mapping, Sequence

from nicegui import ui

from components.dashboard.formatos import exportar_csv as _exportar_csv
from components.dashboard.formatos import exportar_pdf as _exportar_pdf
from components.dashboard.formatos import fecha as _fecha
from components.dashboard.formatos import moneda as _moneda
from components.dashboard.formatos import numero as _numero
from components.dashboard.formatos import texto as _texto


def columna(
    campo: str,
    etiqueta: str,
    *,
    tipo: str = "texto",
    alineacion: str = "left",
    ancho: int | None = None,
) -> dict[str, Any]:
    """Describe una columna de tabla con formato local ya aplicado."""
    dato: dict[str, Any] = {
        "name": campo,
        "label": etiqueta,
        "field": campo,
        "align": alineacion,
        "sortable": True,
    }
    if ancho:
        dato["width"] = ancho
    dato["tipo"] = tipo
    return dato


def _formatear(valor: Any, tipo: str) -> str:
    if tipo == "moneda":
        return _moneda(valor)
    if tipo == "numero":
        return _numero(valor, 0)
    if tipo == "decimal":
        return _numero(valor, 2)
    if tipo == "fecha":
        return _fecha(valor)
    return _texto(valor)


def preparar_filas(
    filas: Iterable[Mapping[str, Any]], columnas: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    salida: list[dict[str, Any]] = []
    for fila in filas:
        nueva = dict(fila)
        for col in columnas:
            campo = str(col.get("field") or col.get("name"))
            nueva[campo] = _formatear(fila.get(campo), str(col.get("tipo", "texto")))
        salida.append(nueva)
    return salida


def tabla_dashboard(
    filas: Iterable[Mapping[str, Any]],
    columnas: Sequence[Mapping[str, Any]],
    *,
    row_key: str = "id",
    pagination: int = 10,
    seleccion: Callable[[Any], None] | None = None,
    titulo: str | None = None,
) -> Any:
    """Tabla paginada, ordenable y con celdas en español."""
    datos = preparar_filas(filas, columnas)
    if not datos:
        from components.dashboard.estados import estado_vacio_dashboard

        estado_vacio_dashboard(
            "Todavía no hay registros.",
            "Cuando el backend entregue datos, aparecerán aquí.",
            icono="table_rows",
        )
        return None
    visibles = [{k: v for k, v in col.items() if k != "tipo"} for col in columnas]
    return ui.table(
        columns=visibles,
        rows=datos,
        row_key=row_key,
        title=titulo,
        pagination=pagination,
        on_select=seleccion,
    ).classes("w-full db-tabla")


def botones_exportar(
    nombre: str,
    filas: Iterable[Mapping[str, Any]],
    columnas: Sequence[Mapping[str, Any]],
    *,
    pdf: bool = True,
) -> None:
    """Dos botones reales: CSV para Excel y PDF para compartir."""

    def descargar_csv() -> None:
        _exportar_csv(nombre, filas, columnas)

    with ui.element("div").classes("db-acciones"):
        ui.button("Descargar CSV", icon="download", on_click=descargar_csv).props("flat dense")
        if pdf:
            ui.button(
                "Descargar PDF",
                icon="picture_as_pdf",
                on_click=lambda: _exportar_pdf(nombre, nombre.replace("_", " ").title(), filas, columnas),
            ).props("flat dense")


__all__ = ["botones_exportar", "columna", "preparar_filas", "tabla_dashboard"]
