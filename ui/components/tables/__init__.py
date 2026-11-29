from typing import Any, Callable, Mapping

from nicegui import ui

ESTADOS = {
    "emitida": "Emitida",
    "anulada": "Anulada",
    "en_revision": "En revisión",
    "pendiente": "Pendiente",
}


def tabla_orquidea(
    columnas: list[dict[str, Any]],
    filas: list[dict[str, Any]],
    *,
    row_key: str = "id",
    titulo: str | None = None,
    celdas_movil: Mapping[str, Callable[[dict[str, Any]], str]] | None = None,
) -> Any:
    """Tabla plana en escritorio y lista apilada en móvil.

    `celdas_movil` permite conservar en la lista apilada los mismos sellos y
    acciones que la tabla dibuja con slots; la clave es el campo de la columna.
    """
    columnas_limp = [dict(columna) for columna in columnas]
    filas_limp = [dict(fila) for fila in filas]

    if titulo:
        ui.label(titulo).classes("orq-tabla-titulo")

    tabla = (
        ui.table(columns=columnas_limp, rows=filas_limp, row_key=row_key)
        .props("sticky-header")
        .classes("orq-tabla w-full")
    )

    personalizadas = celdas_movil or {}
    with ui.element("div").classes("orq-lista-movil acetato-lista-movil w-full") as lista:
        for fila in filas_limp:
            with ui.element("article").classes("orq-fila-movil acetato-fila-movil"):
                for columna in columnas_limp:
                    campo = str(columna.get("field", ""))
                    valor = fila.get(campo)
                    with ui.row().classes("orq-fila-dato acetato-fila-dato w-full"):
                        ui.label(str(columna.get("label", ""))).classes(
                            "orq-fila-etiqueta"
                        )
                        if campo in personalizadas:
                            ui.html(
                                personalizadas[campo](fila), sanitize=False
                            ).classes("acetato-celda-movil")
                            continue
                        if campo == "estado" and isinstance(valor, str):
                            texto = ESTADOS.get(valor, valor.capitalize())
                        else:
                            texto = "" if valor is None else str(valor)
                        clase_valor = "orq-fila-valor"
                        if columna.get("align") == "right":
                            clase_valor += " orq-fila-valor--derecha"
                        ui.label(texto).classes(clase_valor)
    return tabla


__all__ = ["tabla_orquidea"]
