from typing import Any

from nicegui import app, ui

from components.acetato import ticket_documento
from components.formato_fecha import fecha_hora
from components.forms import boton_enlace, mostrar_error
from components.layout import montar_layout
from components.shared import estado_vacio
from state.cliente_api import ClienteApi, ErrorApi
from state.sesion import conectar_storage

cliente = ClienteApi()

ENVASES = {
    "caja": "Caja",
    "media_caja": "Media caja",
    "unidad": "Unidad",
}

COLUMNAS_LINEAS = (
    {"name": "producto", "label": "Producto", "field": "producto", "align": "left"},
    {"name": "cantidad", "label": "Cantidad", "field": "cantidad", "align": "right"},
    {"name": "subtotal", "label": "Subtotal", "field": "subtotal", "align": "right"},
)


def obtener_pedido(cliente_api: ClienteApi, pedido_id: int) -> dict[str, Any]:
    return cliente_api.get(f"/api/v1/pedidos/{pedido_id}")


def resumen_lineas(pedido: dict[str, Any]) -> list[dict[str, str]]:
    lineas = []
    for linea in pedido.get("lineas", []):
        tipo = str(linea.get("tipo_empaque", ""))
        lineas.append(
            {
                "orden": str(linea.get("orden", "")),
                "producto_id": str(linea.get("producto_id", "")),
                "presentacion": ENVASES.get(tipo, tipo),
                "cantidad": str(linea.get("cantidad", "")),
                "subtotal": str(linea.get("subtotal", "")),
            }
        )
    return lineas


def _valor(datos: dict[str, Any], clave: str) -> str:
    valor = datos.get(clave)
    if clave in ("fecha_creacion", "fecha_actualizacion"):
        return fecha_hora(valor)
    return "" if valor is None else str(valor)


@ui.page("/pedidos/detalle")
async def pagina_detalle_pedido(pedido_id: int | None = None) -> None:
    await conectar_storage()
    titulo = (
        f"Pedido #{pedido_id}"
        if pedido_id is not None
        else "Detalle del pedido"
    )
    montar_layout(
        titulo,
        ruta_activa="/pedidos/detalle",
        migas="Pedidos por facturar",
    )

    mensajes = ui.column()
    contenido = ui.column().classes("w-full")

    def cargar() -> None:
        mensajes.clear()
        contenido.clear()

        if pedido_id is None:
            with contenido:
                estado_vacio(
                    "Elige un pedido desde la lista para ver el detalle.",
                    "Vuelve a pedidos por facturar para continuar.",
                )
                boton_enlace(
                    "Ver pedidos por facturar",
                    "/pedidos/por-facturar",
                    variante="secundario",
                )
            return

        try:
            pedido = obtener_pedido(cliente, pedido_id)
        except ErrorApi as error:
            mostrar_error(mensajes, error)
            with contenido:
                boton_enlace(
                    "Ver pedidos por facturar",
                    "/pedidos/por-facturar",
                    variante="secundario",
                )
            return

        lineas = resumen_lineas(pedido)
        filas = [
            {
                "orden": linea["orden"],
                "producto": (
                    f"Producto #{linea['producto_id']} · "
                    f"{linea['presentacion']}"
                ),
                "cantidad": linea["cantidad"],
                "subtotal": linea["subtotal"],
            }
            for linea in lineas
        ]

        with contenido:
            campos = [
                (etiqueta, _valor(pedido, clave))
                for etiqueta, clave in (
                    ("Cliente", "cliente_id"),
                    ("Estado", "estado"),
                    ("Creado", "fecha_creacion"),
                    ("Actualizado", "fecha_actualizacion"),
                    ("Notas", "notas"),
                )
            ]
            ticket_documento(
                folio=f"Pedido #{_valor(pedido, 'id')}",
                fecha="Detalle del pedido",
                estado=_valor(pedido, "estado"),
                campos=tuple(campos),
                total=_valor(pedido, "total_estimado"),
                etiqueta_total="Total estimado",
                filas_lineas=filas,
                columnas_lineas=list(COLUMNAS_LINEAS),
                titulo_lineas="Líneas del pedido",
            )
            if not filas:
                estado_vacio("Este pedido todavía no tiene líneas.")

            with ui.row().classes("orq-barra-acciones w-full"):
                boton_enlace(
                    "Convertir a factura",
                    (
                        "/pedidos/convertir-a-factura"
                        f"?pedido_id={_valor(pedido, 'id')}"
                    ),
                )
                boton_enlace(
                    "Ver pedidos por facturar",
                    "/pedidos/por-facturar",
                    variante="texto",
                )

    cargar()

    aviso = app.storage.tab.pop("aviso", None)
    if aviso:
        with mensajes:
            ui.label(str(aviso)).classes("text-positive")
