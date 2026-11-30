"""Consulta global de pedidos del administrador; etapa C2."""

import asyncio
from typing import Any

from nicegui import ui

from components.admin import (
    ESTADOS_PEDIDO_ADMIN,
    AccionesFila,
    cliente_admin,
    conectar_sesion,
    exigir_admin,
    tabla_admin,
    texto,
)
from components.dashboard import dashboard_admin
from components.forms import (
    boton_orquidea,
    campo_orquidea,
    mostrar_error,
    selector_orquidea,
)
from components.shared import estado_cargando
from state.cliente_api import ErrorApi

LIMITE = 20

COLUMNAS = (
    {"name": "id", "label": "Pedido", "field": "id", "align": "left"},
    {"name": "empresa", "label": "Empresa", "field": "nombre_empresa", "align": "left"},
    {"name": "estado", "label": "Estado", "field": "estado", "align": "left"},
    {
        "name": "total",
        "label": "Total estimado",
        "field": "total_estimado",
        "align": "right",
        "dinero": True,
    },
    {
        "name": "creacion",
        "label": "Creado",
        "field": "fecha_creacion",
        "align": "left",
        "hora": True,
    },
    {
        "name": "factura",
        "label": "Factura",
        "field": "factura_generada_id",
        "align": "left",
    },
)

ESTADOS_EDICION = {
    "pendiente": "Pendiente",
    "procesando": "En proceso",
    "cancelado": "Cancelado",
}

COLUMNAS_LINEAS = (
    {"name": "producto", "label": "Producto", "field": "producto_id", "align": "left"},
    {"name": "empaque", "label": "Empaque", "field": "tipo_empaque", "align": "left"},
    {"name": "cantidad", "label": "Cantidad", "field": "cantidad", "align": "right"},
    {"name": "subtotal", "label": "Subtotal", "field": "subtotal", "align": "right", "dinero": True},
)


def listar_pedidos(api: Any, filtros: dict[str, Any]) -> dict[str, Any]:
    return api.get("/api/v1/admin/pedidos", params=filtros)


def obtener_pedido(api: Any, pedido_id: int) -> dict[str, Any]:
    return api.get(f"/api/v1/admin/pedidos/{pedido_id}")


def actualizar_pedido(
    api: Any, pedido_id: int, datos: dict[str, Any]
) -> dict[str, Any]:
    """Cambia estado o notas; la factura se emite solo desde facturación."""
    return api.patch(f"/api/v1/admin/pedidos/{pedido_id}", json=datos)


def eliminar_pedido(api: Any, pedido_id: int) -> None:
    api.delete(f"/api/v1/admin/pedidos/{pedido_id}")


def _estado(valor: Any) -> str:
    clave = str(valor or "")
    return ESTADOS_PEDIDO_ADMIN.get(clave, ESTADOS_EDICION.get(clave, clave or "—"))


def _filas(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    filas = []
    for pedido in items:
        fila = dict(pedido)
        fila["estado"] = _estado(pedido.get("estado"))
        filas.append(fila)
    return filas


@ui.page("/admin/pedidos")
async def pagina_pedidos_admin() -> None:
    await conectar_sesion()
    if not exigir_admin():
        return
    dashboard_admin("Todos los pedidos", ruta_activa="/admin/pedidos")

    mensajes = ui.column().classes("w-full")
    desplazamiento = {"valor": 0}

    with ui.row().classes("db-forma__filtros w-full"):
        estado_filtro = selector_orquidea(
            "Estado",
            {"": "Todos", **ESTADOS_PEDIDO_ADMIN},
            value="",
            buscar=False,
            classes="db-campo",
        )
        empresa_filtro = campo_orquidea(
            "ID de empresa", placeholder="Solo números", classes="db-campo"
        )
        desde = campo_orquidea(
            "Desde", placeholder="AAAA-MM-DD", classes="db-campo"
        )
        hasta = campo_orquidea(
            "Hasta", placeholder="AAAA-MM-DD", classes="db-campo"
        )
        boton_orquidea("Buscar", lambda: _buscar())

    tabla_zone = ui.column().classes("w-full")
    paginacion = ui.row().classes("orq-paginacion w-full")
    with paginacion:
        resumen = ui.label().classes("orq-resumen")
        boton_anterior = boton_orquidea(
            "Anterior", lambda: _mover(-LIMITE), variante="texto"
        )
        boton_siguiente = boton_orquidea(
            "Siguiente", lambda: _mover(LIMITE), variante="texto"
        )

    pedido_editando: dict[str, Any] = {"id": None}
    with ui.dialog() as dialogo_edicion, ui.card().classes("db-card w-full max-w-md"):
        ui.label("Actualizar pedido").classes("db-card__titulo")
        ui.label(
            "El estado facturado se cambia solo desde la pantalla de facturación."
        ).classes("db-card__subtitulo")
        estado_edicion = selector_orquidea(
            "Estado", ESTADOS_EDICION, buscar=False, classes="w-full"
        )
        notas_edicion = campo_orquidea("Notas", classes="w-full")
        with ui.row().classes("w-full justify-end gap-2"):
            boton_orquidea("Cancelar", dialogo_edicion.close, variante="secundario")
            boton_orquidea(
                "Guardar cambios",
                lambda: asyncio.create_task(guardar_cambios()),
            )

    def abrir_edicion(pedido_id: Any, fila: dict[str, Any]) -> None:
        pedido_editando["id"] = int(pedido_id)
        etiqueta = str(fila.get("estado") or "")
        estado_edicion.value = next(
            (
                clave
                for clave, nombre in {**ESTADOS_PEDIDO_ADMIN, **ESTADOS_EDICION}.items()
                if nombre == etiqueta or clave == etiqueta
            ),
            "pendiente",
        )
        estado_edicion.update()
        notas_edicion.value = str(fila.get("notas") or "")
        notas_edicion.update()
        dialogo_edicion.open()

    def borrar_pedido(pedido_id: Any, _fila: dict[str, Any]) -> None:
        eliminar_pedido(cliente_admin(), int(pedido_id))
        detalle_zone.clear()
        cargar()

    acciones_pedidos = AccionesFila(
        nombre="pedido",
        ver=lambda pedido_id, _fila: ver_detalle(pedido_id),
        actualizar=abrir_edicion,
        eliminar=borrar_pedido,
        mensaje_confirmar=(
            "El pedido se elimina solo si todavía no tiene factura. ¿Confirmas?"
        ),
        mensaje_eliminado="Pedido eliminado.",
    )
    acciones_pedidos.crear_barra()
    detalle_zone = ui.column().classes("w-full")
    with tabla_zone:
        estado_cargando(3)

    def _filtros() -> dict[str, Any]:
        filtros: dict[str, Any] = {
            "desplazamiento": desplazamiento["valor"],
            "limite": LIMITE,
        }
        if estado_filtro.value:
            filtros["estado"] = estado_filtro.value
        if str(empresa_filtro.value or "").strip():
            filtros["empresa_id"] = int(empresa_filtro.value)
        if str(desde.value or "").strip():
            filtros["desde"] = str(desde.value).strip()
        if str(hasta.value or "").strip():
            filtros["hasta"] = str(hasta.value).strip()
        return filtros

    def cargar() -> None:
        mensajes.clear()
        try:
            respuesta = listar_pedidos(cliente_admin(), _filtros())
        except ErrorApi as error:
            mostrar_error(mensajes, error)
            return
        except Exception:
            ui.label("No pudimos cargar los pedidos. Inténtalo de nuevo.").classes(
                "orq-error"
            )
            return
        items = list(respuesta.get("items") or [])
        total = int(respuesta.get("total") or 0)
        inicio = int(respuesta.get("desplazamiento") or 0)
        fin = min(inicio + len(items), total)
        resumen.text = (
            f"Mostrando {inicio + 1}-{fin} de {total}" if items else "Sin resultados"
        )
        boton_anterior.set_visibility(inicio > 0)
        boton_siguiente.set_visibility(fin < total)
        tabla_zone.clear()
        with tabla_zone:
            tabla_admin(
                list(COLUMNAS),
                _filas(items),
                mensaje_vacio="No hay pedidos con estos filtros.",
                acciones=acciones_pedidos,
            )

    def _buscar() -> None:
        desplazamiento["valor"] = 0
        cargar()

    def _mover(delta: int) -> None:
        desplazamiento["valor"] = max(0, desplazamiento["valor"] + delta)
        cargar()

    async def guardar_cambios() -> None:
        if pedido_editando["id"] is None:
            return
        dialogo_edicion.close()
        datos: dict[str, Any] = {
            "estado": str(estado_edicion.value or "pendiente"),
            "notas": str(notas_edicion.value or "") or None,
        }
        try:
            await asyncio.to_thread(
                actualizar_pedido,
                cliente_admin(),
                int(pedido_editando["id"]),
                datos,
            )
        except ErrorApi as error:
            mostrar_error(mensajes, error)
            return
        except Exception:
            ui.notify("No se pudo actualizar el pedido.", type="negative")
            return
        ui.notify("Pedido actualizado.")
        pedido_editando["id"] = None
        cargar()

    def ver_detalle(pedido_id: Any) -> None:
        if pedido_id is None:
            ui.notify("Elige un pedido.", type="warning")
            return
        detalle_zone.clear()
        try:
            pedido = obtener_pedido(cliente_admin(), int(pedido_id))
        except ErrorApi as error:
            mostrar_error(mensajes, error)
            return
        except Exception:
            ui.label("No pudimos cargar el detalle. Inténtalo de nuevo.").classes(
                "orq-error"
            )
            return
        with detalle_zone:
            with ui.element("section").classes("db-forma__seccion w-full"):
                ui.label(f"Pedido #{texto(pedido.get('id'))}").classes("db-forma__titulo")
                ui.label(
                    f"Empresa: {texto(pedido.get('nombre_empresa'))} · "
                    f"Estado: {_estado(pedido.get('estado'))}"
                ).classes("orq-bloque-ayuda")
                ui.label(f"Notas: {texto(pedido.get('notas'))}").classes(
                    "orq-bloque-ayuda"
                )
                tabla_admin(
                    list(COLUMNAS_LINEAS),
                    list(pedido.get("lineas") or []),
                    mensaje_vacio="Este pedido no tiene líneas.",
                )

    cargar()


__all__ = [
    "actualizar_pedido",
    "eliminar_pedido",
    "listar_pedidos",
    "obtener_pedido",
    "pagina_pedidos_admin",
]
