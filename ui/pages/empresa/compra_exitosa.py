"""Confirmación de la compra con su factura, con diseño db-*."""

from nicegui import ui

from components.cliente import documento_cliente
from components.dashboard import dashboard, estado_vacio_dashboard
from components.formato_fecha import fecha_hora
from components.forms import boton_enlace
from state import auth


@ui.page("/portal/compra-exitosa")
async def pagina_compra_exitosa(
    factura_id: int | None = None,
    pedido_id: int | None = None,
    numero_serie: str | None = None,
    total: str | None = None,
    creado_en: str | None = None,
    reutilizada: str | None = None,
) -> None:
    await auth.conectar()
    if not auth.exigir_sesion():
        return
    with dashboard(
        "Compra confirmada",
        ruta_activa="/portal/facturas",
        subtitulo="Tu pedido y tu factura ya quedaron registrados.",
        migas=(("Mi portal", "/portal/inicio"), ("Compra", None)),
        rol="empresa",
    ):
        mensajes = ui.element("div").classes("w-full")
        if factura_id is None:
            with mensajes:
                estado_vacio_dashboard(
                    "No hay una compra reciente para mostrar.",
                    "Vuelve al catálogo cuando quieras comprar.",
                    icono="shopping_cart",
                )
                with ui.row().classes("db-acciones w-full"):
                    boton_enlace("Ver catálogo", "/portal/catalogo").classes(
                        "db-boton-suave"
                    )
            return

        campos: list[tuple[str, str]] = [
            ("Factura", numero_serie or "—"),
            ("Pedido", f"#{pedido_id}" if pedido_id else "—"),
            ("Fecha y hora de la compra", fecha_hora(creado_en)),
        ]
        if str(reutilizada) in ("1", "true", "True"):
            campos.append(
                ("Aviso", "Esta compra ya se había confirmado; mostramos la misma factura.")
            )
        documento_cliente("Tu compra quedó registrada", campos, total=total)
        with ui.row().classes("db-acciones w-full"):
            boton_enlace(
                "Ver factura", f"/portal/factura-detalle?factura_id={factura_id}"
            ).classes("db-boton-suave")
            boton_enlace(
                "Ver mis facturas", "/portal/facturas", variante="secundario"
            ).classes("db-boton-suave")
            boton_enlace(
                "Seguir comprando", "/portal/catalogo", variante="secundario"
            ).classes("db-boton-suave")


__all__ = ["pagina_compra_exitosa"]
