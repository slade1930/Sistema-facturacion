"""Administración de empresas: filtros, detalle y cambio de estado; etapa C2."""

import asyncio
from typing import Any

from nicegui import ui

from components.admin import (
    SECTORES_ADMIN,
    AccionesFila,
    cliente_admin,
    conectar_sesion,
    exigir_admin,
    fecha,
    tabla_admin,
    texto,
)
from components.admin.constantes import OPCIONES_ESTADO
from components.dashboard import dashboard_admin
from components.admin.formato import dinero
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
    {"name": "nombre", "label": "Empresa", "field": "nombre_empresa", "align": "left"},
    {"name": "ruc", "label": "RUC", "field": "ruc", "align": "left"},
    {"name": "sector", "label": "Sector", "field": "sector", "align": "left"},
    {"name": "activo", "label": "Estado", "field": "estado", "align": "left"},
    {
        "name": "comprado",
        "label": "Total comprado",
        "field": "total_comprado",
        "align": "right",
        "dinero": True,
    },
    {
        "name": "ultima",
        "label": "Última compra",
        "field": "fecha_ultima_compra",
        "align": "left",
        "fecha": True,
    },
)

COLUMNAS_PRODUCTOS = (
    {"name": "nombre", "label": "Producto", "field": "nombre", "align": "left"},
    {"name": "sku", "label": "SKU", "field": "sku", "align": "left"},
    {"name": "unidades", "label": "Unidades", "field": "unidades", "align": "right"},
    {
        "name": "monto",
        "label": "Monto",
        "field": "monto",
        "align": "right",
        "dinero": True,
    },
)

COLUMNAS_FACTURAS = (
    {"name": "serie", "label": "Número", "field": "numero_serie", "align": "left"},
    {"name": "fecha", "label": "Fecha", "field": "fecha", "align": "left", "fecha": True},
    {"name": "total", "label": "Total", "field": "total", "align": "right", "dinero": True},
    {"name": "estado", "label": "Estado", "field": "estado", "align": "left"},
)

COLUMNAS_PEDIDOS = (
    {"name": "id", "label": "Pedido", "field": "id", "align": "left"},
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
        "fecha": True,
    },
)


def listar_empresas(api: Any, filtros: dict[str, Any]) -> dict[str, Any]:
    return api.get("/api/v1/admin/empresas", params=filtros)


def obtener_empresa(api: Any, empresa_id: int) -> dict[str, Any]:
    return api.get(f"/api/v1/admin/empresas/{empresa_id}")


def cambiar_estado(
    api: Any, empresa_id: int, activo: bool, motivo: str
) -> dict[str, Any]:
    return api.put(
        f"/api/v1/admin/empresas/{empresa_id}/estado",
        json={"activo": activo, "motivo": motivo or None},
    )


def cambiar_sector(api: Any, empresa_id: int, sector: str) -> dict[str, Any]:
    return api.put(
        f"/api/v1/admin/empresas/{empresa_id}/sector", json={"sector": sector}
    )


def eliminar_empresa(api: Any, empresa_id: int) -> None:
    """Borra solo empresas sin pedidos ni facturas; las demás se suspenden."""
    api.delete(f"/api/v1/admin/empresas/{empresa_id}")


def _sector(valor: Any) -> str:
    clave = str(valor or "")
    return SECTORES_ADMIN.get(clave, clave or "—")


def _filas(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    filas = []
    for empresa in items:
        fila = dict(empresa)
        fila["sector"] = _sector(empresa.get("sector"))
        fila["estado"] = "Activa" if empresa.get("activo") else "Suspendida"
        filas.append(fila)
    return filas


@ui.page("/admin/empresas")
async def pagina_empresas_admin() -> None:
    await conectar_sesion()
    if not exigir_admin():
        return
    dashboard_admin("Empresas", ruta_activa="/admin/empresas")

    mensajes = ui.column().classes("w-full")
    desplazamiento = {"valor": 0}

    with ui.row().classes("db-forma__filtros w-full"):
        busqueda = campo_orquidea("Buscar empresa", classes="db-campo")
        sector = selector_orquidea(
            "Sector",
            {"": "Todos", **SECTORES_ADMIN},
            value="",
            buscar=False,
            classes="db-campo",
        )
        activo = selector_orquidea(
            "Estado", OPCIONES_ESTADO, value="", buscar=False, classes="db-campo"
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

    empresa_editando: dict[str, Any] = {"id": None, "sector": None, "activo": None}
    with ui.dialog() as dialogo_edicion, ui.card().classes("db-card w-full max-w-md"):
        ui.label("Actualizar empresa").classes("db-card__titulo")
        ui.label("Corrige el sector o cambia el acceso de la empresa.").classes(
            "db-card__subtitulo"
        )
        sector_edicion = selector_orquidea(
            "Sector de la empresa", SECTORES_ADMIN, buscar=False, classes="w-full"
        )
        estado_edicion = selector_orquidea(
            "Estado", {"true": "Activa", "false": "Suspendida"}, buscar=False, classes="w-full"
        )
        motivo = campo_orquidea("Motivo del cambio", placeholder="Opcional", classes="w-full")
        with ui.row().classes("w-full justify-end gap-2"):
            boton_orquidea("Cancelar", dialogo_edicion.close, variante="secundario")
            boton_orquidea(
                "Guardar cambios", lambda: asyncio.create_task(guardar_cambios())
            )

    def abrir_edicion(empresa_id: Any, fila: dict[str, Any]) -> None:
        empresa_editando["id"] = int(empresa_id)
        etiqueta = str(fila.get("sector") or "")
        empresa_editando["sector"] = next(
            (clave for clave, nombre in SECTORES_ADMIN.items() if nombre == etiqueta),
            None,
        )
        empresa_editando["activo"] = str(fila.get("estado") or "") != "Suspendida"
        sector_edicion.value = empresa_editando["sector"]
        sector_edicion.update()
        estado_edicion.value = "true" if empresa_editando["activo"] else "false"
        estado_edicion.update()
        motivo.value = ""
        dialogo_edicion.open()

    def borrar_empresa(empresa_id: Any, _fila: dict[str, Any]) -> None:
        eliminar_empresa(cliente_admin(), int(empresa_id))
        detalle_zone.clear()
        cargar()

    acciones_empresas = AccionesFila(
        nombre="empresa",
        genero="femenino",
        ver=lambda empresa_id, _fila: ver_detalle(empresa_id),
        actualizar=abrir_edicion,
        eliminar=borrar_empresa,
        mensaje_confirmar=(
            "Solo se elimina si no tiene pedidos ni facturas. ¿Confirmas?"
        ),
        mensaje_eliminado="Empresa eliminada.",
    )
    acciones_empresas.crear_barra()
    detalle_zone = ui.column().classes("w-full")
    with tabla_zone:
        estado_cargando(3)

    def _filtros() -> dict[str, Any]:
        filtros: dict[str, Any] = {"desplazamiento": desplazamiento["valor"], "limite": LIMITE}
        if str(busqueda.value or "").strip():
            filtros["busqueda"] = str(busqueda.value).strip()
        if sector.value:
            filtros["sector"] = sector.value
        if activo.value:
            filtros["activo"] = activo.value == "true"
        return filtros

    def cargar() -> None:
        mensajes.clear()
        tabla_zone.clear()
        try:
            respuesta = listar_empresas(cliente_admin(), _filtros())
        except ErrorApi as error:
            mostrar_error(mensajes, error)
            return
        except Exception:
            ui.label("No pudimos cargar las empresas. Inténtalo de nuevo.").classes(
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
        with tabla_zone:
            tabla_admin(
                list(COLUMNAS),
                _filas(items),
                mensaje_vacio="No hay empresas con estos filtros.",
                acciones=acciones_empresas,
            )

    def _buscar() -> None:
        desplazamiento["valor"] = 0
        cargar()

    def _mover(delta: int) -> None:
        desplazamiento["valor"] = max(0, desplazamiento["valor"] + delta)
        cargar()

    async def guardar_cambios() -> None:
        if empresa_editando["id"] is None:
            return
        dialogo_edicion.close()
        empresa_id = int(empresa_editando["id"])
        sector_nuevo = str(sector_edicion.value or "") or None
        activo_nuevo = estado_edicion.value == "true"
        mensajes.clear()
        try:
            if sector_nuevo and sector_nuevo != empresa_editando["sector"]:
                await asyncio.to_thread(
                    cambiar_sector, cliente_admin(), empresa_id, sector_nuevo
                )
            if activo_nuevo != empresa_editando["activo"]:
                await asyncio.to_thread(
                    cambiar_estado,
                    cliente_admin(),
                    empresa_id,
                    activo_nuevo,
                    str(motivo.value or ""),
                )
        except ErrorApi as error:
            mostrar_error(mensajes, error)
            return
        except Exception:
            ui.notify("No se pudo actualizar la empresa.", type="negative")
            return
        ui.notify("Empresa actualizada.")
        empresa_editando["id"] = None
        cargar()

    def ver_detalle(empresa_id: Any) -> None:
        if empresa_id is None:
            ui.notify("Elige una empresa.", type="warning")
            return
        detalle_zone.clear()
        try:
            detalle = obtener_empresa(cliente_admin(), int(empresa_id))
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
                ui.label(
                    f"{texto(detalle.get('nombre_empresa'))} · {texto(detalle.get('ruc'))}"
                ).classes("db-forma__titulo")
                ui.label(
                    f"Sector: {_sector(detalle.get('sector'))} · "
                    f"Registro: {fecha(detalle.get('fecha_registro'))}"
                ).classes("db-forma__ayuda")
                ui.label(
                    f"Correo: {texto(detalle.get('email_contacto'))} · "
                    f"Teléfono: {texto(detalle.get('telefono'))} · "
                    f"Sucursal: {texto(detalle.get('sucursal'))}"
                ).classes("db-forma__ayuda")
                ui.label(
                    f"Ingresos: {dinero(detalle.get('ingresos'))} · "
                    f"Pedidos: {texto(detalle.get('pedidos_totales'))} · "
                    f"Facturas: {texto(detalle.get('facturas_totales'))}"
                ).classes("db-forma__ayuda")
                tabla_admin(
                    list(COLUMNAS_PRODUCTOS),
                    list(detalle.get("productos_mas_comprados") or []),
                    row_key="producto_id",
                    titulo="Productos más comprados",
                )
                tabla_admin(
                    list(COLUMNAS_FACTURAS),
                    list(detalle.get("ultimas_facturas") or []),
                    titulo="Últimas facturas",
                )
                tabla_admin(
                    list(COLUMNAS_PEDIDOS),
                    list(detalle.get("ultimos_pedidos") or []),
                    titulo="Últimos pedidos",
                )

    cargar()


__all__ = [
    "cambiar_estado",
    "cambiar_sector",
    "eliminar_empresa",
    "listar_empresas",
    "obtener_empresa",
    "pagina_empresas_admin",
]
