"""Tarjetas de recomendación para la empresa; arranque en frío y ML."""

from typing import Any, Callable

from nicegui import ui

from components.acetato import ficha_producto
from components.shared import estado_vacio
from pages.catalogo.catalogo import opciones_empaque

AccionAgregar = Callable[[dict[str, Any], float, str], None]


def recomendaciones(
    datos: dict[str, Any],
    nombres: dict[int, str] | None = None,
    al_agregar: AccionAgregar | None = None,
) -> None:
    """Muestra solo lo que calculó el backend, con razón y origen legibles."""
    items = list(datos.get("recomendaciones") or [])
    if not items:
        # Contrato anterior de /ml/recomendaciones, por si queda en pantallas viejas.
        items = list((datos.get("resultado") or {}).get("recomendaciones") or [])
    if not items:
        estado_vacio(
            "Todavía no hay recomendaciones.",
            "Vuelve a mirar después de comprar.",
        )
        return

    with ui.column().classes("w-full acetato-recomendaciones gap-3"):
        for item in items[:10]:
            try:
                clave = int(item.get("producto_id") or item.get("id"))
            except (TypeError, ValueError):
                continue
            if al_agregar is not None:
                producto = dict(item)
                producto["id"] = clave
                producto.setdefault("nombre", (nombres or {}).get(clave, f"Producto #{clave}"))
                producto.setdefault("estado_activo", True)
                with ui.element("article").classes("acetato-recomendacion w-full"):
                    razon = str(item.get("razon") or "")
                    if razon:
                        ui.label(razon).classes("acetato-recomendacion-razon")
                    origen = str(item.get("origen") or "")
                    if origen:
                        ui.label(origen).classes("acetato-recomendacion-origen")
                    ficha_producto(
                        producto,
                        al_agregar=lambda dato, cantidad, envase: al_agregar(
                            dato, cantidad, envase
                        ),
                        envases=opciones_empaque(producto),
                        disponible=True,
                    )
                continue

            nombre = (nombres or {}).get(clave, f"Producto #{clave}")
            fuente = str(item.get("fuente") or item.get("origen") or "").replace("_", " ")
            texto = f"{nombre} · {fuente}" if fuente else nombre
            ui.link(texto, "/portal/catalogo").classes("orq-boton orq-boton--texto")
            razon = str(item.get("razon") or "")
            if razon:
                ui.label(razon).classes("orq-ayuda")


__all__ = ["recomendaciones"]
