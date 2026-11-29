from typing import Any

from nicegui import ui

from components.acetato import ticket_documento
from components.formato_fecha import fecha_hora
from components.forms import boton_enlace, mostrar_error
from components.admin.seguridad import conectar_sesion
from components.layout import montar_layout
from components.shared import estado_vacio
from pages.pedidos.convertir_a_factura import obtener_pedido
from state.cliente_api import ClienteApi, ErrorApi

cliente = ClienteApi()


def _valor(datos: dict[str, Any], clave: str) -> str:
    valor = datos.get(clave)
    if clave in ("fecha_creacion", "fecha_actualizacion"):
        return fecha_hora(valor)
    return "" if valor is None else str(valor)


@ui.page("/pedidos/exitoso")
async def pagina_pedido_exitoso(pedido_id: int | None = None) -> None:
    await conectar_sesion()
    titulo = (
        f"Pedido #{pedido_id} creado"
        if pedido_id is not None
        else "Pedido creado"
    )
    montar_layout(
        titulo,
        ruta_activa="/pedidos/exitoso",
        migas="Pedidos por facturar",
    )

    mensajes = ui.column()
    contenido = ui.column().classes("w-full")

    def volver() -> None:
        with contenido:
            boton_enlace(
                "Ver pedidos por facturar",
                "/pedidos/por-facturar",
                variante="secundario",
            )

    if pedido_id is None:
        with contenido:
            estado_vacio(
                "No pudimos encontrar el pedido creado.",
                "Vuelve a la lista para elegir uno.",
            )
            volver()
        return

    try:
        pedido = obtener_pedido(cliente, pedido_id)
    except ErrorApi as error:
        mostrar_error(mensajes, error)
        volver()
        return

    with contenido:
        campos = [
            (etiqueta, _valor(pedido, clave))
            for etiqueta, clave in (
                ("Cliente", "cliente_id"),
                ("Estado", "estado"),
                ("Creado", "fecha_creacion"),
                ("Notas", "notas"),
            )
        ]
        ticket_documento(
            folio=f"Pedido #{_valor(pedido, 'id')}",
            fecha="Creado",
            estado=_valor(pedido, "estado") or "pendiente",
            campos=tuple(campos),
            total=_valor(pedido, "total_estimado"),
            etiqueta_total="Total estimado",
        )

        with ui.row().classes("orq-barra-acciones w-full"):
            boton_enlace(
                "Ver pedidos por facturar",
                "/pedidos/por-facturar",
                variante="secundario",
            )
            boton_enlace(
                "Convertir a factura",
                (
                    "/pedidos/convertir-a-factura"
                    f"?pedido_id={_valor(pedido, 'id')}"
                ),
            )
