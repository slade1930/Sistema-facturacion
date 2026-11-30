from typing import Any

from nicegui import ui

from components.acetato import ticket_documento
from components.admin.seguridad import conectar_sesion, exigir_admin
from components.forms import boton_enlace, boton_orquidea, mostrar_error
from components.dashboard import dashboard_admin
from components.shared import estado_vacio
from state.cliente_api import ClienteApi, ErrorApi

cliente = ClienteApi()

LIMITE_MAXIMO = 500
PEDIDOS_POR_PAGINA = 20


def listar_pendientes(
    cliente_api: ClienteApi, limite: int = LIMITE_MAXIMO
) -> list[dict[str, Any]]:
    return cliente_api.get(
        "/api/v1/pedidos/por-facturar",
        params={"limite": limite},
    )


def _valor(datos: dict[str, Any], clave: str) -> str:
    valor = datos.get(clave)
    return "" if valor is None else str(valor)


def calcular_paginacion(
    total_pedidos: int,
    pagina: int,
    por_pagina: int = PEDIDOS_POR_PAGINA,
) -> tuple[int, int, int]:
    total_paginas = max(
        1,
        (total_pedidos + por_pagina - 1) // por_pagina,
    )

    pagina = max(1, min(pagina, total_paginas))

    inicio = (pagina - 1) * por_pagina
    fin = min(inicio + por_pagina, total_pedidos)

    return pagina, inicio, fin


@ui.page("/pedidos/por-facturar")
async def pagina_pedidos_pendientes(limite: int = LIMITE_MAXIMO) -> None:
    await conectar_sesion()
    if not exigir_admin():
        return
    dashboard_admin("Pedidos por facturar", ruta_activa="/pedidos/por-facturar")

    limite = min(max(limite, 1), LIMITE_MAXIMO)

    mensajes = ui.column()
    contenedor = ui.column().classes("w-full")
    paginacion = ui.row().classes("orq-paginacion w-full")
    with paginacion:
        resumen = ui.label().classes("orq-resumen")
        botones_pagina = ui.row().classes("orq-paginacion-grupo")

    pedidos_cargados: list[dict[str, Any]] = []
    pagina_actual = 1

    def renderizar() -> None:
        nonlocal pagina_actual

        contenedor.clear()
        botones_pagina.clear()

        total_pedidos = len(pedidos_cargados)
        pagina_actual, inicio, fin = calcular_paginacion(
            total_pedidos,
            pagina_actual,
        )
        total_paginas = max(
            1,
            (total_pedidos + PEDIDOS_POR_PAGINA - 1) // PEDIDOS_POR_PAGINA,
        )

        resumen.text = (
            f"Mostrando {inicio + 1}-{fin} de {total_pedidos} pedidos"
        )

        if not pedidos_cargados:
            with contenedor:
                estado_vacio(
                    "No hay pedidos pendientes de facturar.",
                    "Cuando armes un pedido, aparecerá acá.",
                )
            return

        for pedido in pedidos_cargados[inicio:fin]:
            pedido_id = _valor(pedido, "id")
            with contenedor:
                campos = (
                    ("Cliente", _valor(pedido, "cliente_id")),
                    ("Líneas", str(len(pedido.get("lineas") or []))),
                    ("Notas", _valor(pedido, "notas")),
                )
                ticket_documento(
                    folio=f"Pedido #{pedido_id} · {_valor(pedido, 'estado')}",
                    fecha="Listo para revisar",
                    estado=_valor(pedido, "estado"),
                    campos=campos,
                    total=_valor(pedido, "total_estimado"),
                    etiqueta_total="Total estimado",
                )
                with ui.row().classes("w-full items-end justify-between"):
                    with ui.row().classes("orq-ticket-acciones"):
                        boton_enlace(
                            "Ver detalle",
                            f"/pedidos/detalle?pedido_id={pedido_id}",
                            variante="secundario",
                        )
                        boton_enlace(
                            "Facturar",
                            f"/pedidos/convertir-a-factura?pedido_id={pedido_id}",
                        )

        with botones_pagina:
            if pagina_actual > 1:
                boton_orquidea(
                    "Anterior",
                    lambda: cambiar_pagina(-1),
                    variante="secundario",
                )
            ui.label(f"Página {pagina_actual} de {total_paginas}").classes(
                "orq-resumen"
            )
            if pagina_actual < total_paginas:
                boton_orquidea(
                    "Siguiente",
                    lambda: cambiar_pagina(1),
                    variante="secundario",
                )

    def cambiar_pagina(cambio: int) -> None:
        nonlocal pagina_actual

        pagina_actual, _, _ = calcular_paginacion(
            len(pedidos_cargados),
            pagina_actual + cambio,
        )

        renderizar()

    def cargar() -> None:
        mensajes.clear()

        try:
            pedidos_cargados.extend(listar_pendientes(cliente, limite))
        except ErrorApi as error:
            mostrar_error(mensajes, error)
            return

        renderizar()

    cargar()
