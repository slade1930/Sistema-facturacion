"""Estructura responsive de los dashboards: barra lateral, topbar y contenido.

Se usa solo en las pantallas rediseñadas, por lo que el encabezado compartido
del resto de la aplicación queda intacto.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Callable, Iterable, Iterator, Mapping, Sequence

from nicegui import app, ui

from components.dashboard.estados import encabezado
from components.sesion import (
    ACCION_EMITIR,
    ACCION_PEDIDO,
    ACCION_SALIR,
    RUTAS_ADMIN,
    SECCIONES_ADMIN,
    SECCIONES_NEGOCIO,
    SECCIONES_PORTAL,
    nombre_negocio,
    rol_actual,
)

ICONOS: dict[str, str] = {
    "Panel": "dashboard",
    "Inicio": "home",
    "Facturación": "receipt_long",
    "Emitir factura": "add_circle",
    "Historial": "history",
    "Talonario": "receipt_long",
    "Emitidas": "history",
    "Por facturar": "pending_actions",
    "Nuevo pedido": "add_shopping_cart",
    "Catálogo": "inventory_2",
    "Productos": "shopping_bag",
    "Categorías": "category",
    "Carrito": "shopping_cart",
    "Inventario": "warehouse",
    "Pedidos": "local_shipping",
    "Todos": "list_alt",
    "Empresas": "business",
    "ML": "psychology",
    "Resumen": "monitoring",
    "Anomalías": "report_problem",
    "Pronóstico": "trending_up",
    "Recomendaciones": "recommend",
    "Asistente": "chat",
    "Consultar": "search",
    "Verificación": "fact_check",
    "Verificar factura": "fact_check",
    "Auditoría": "gavel",
    "Negocio": "settings",
    "Configuración": "settings",
    "Datos del negocio": "settings",
    "Mis compras": "shopping_cart",
    "Mis facturas": "receipt",
    "Facturas": "receipt",
    "Mi cuenta": "person",
    "Análisis": "insights",
    "Cambiar clave": "key",
}


def _icono(etiqueta: str) -> str:
    limpia = etiqueta.replace("✦", "").replace("↗", "").replace("◇", "").strip()
    return ICONOS.get(limpia, ICONOS.get(etiqueta, "chevron_right"))


def _guardar(clave: str, valor: Any) -> None:
    try:
        app.storage.user[clave] = valor
    except Exception:
        pass


def _leer(clave: str, predeterminado: Any) -> Any:
    try:
        return app.storage.user.get(clave, predeterminado)
    except Exception:
        return predeterminado


def _secciones(rol: str) -> Sequence[tuple[str, tuple[tuple[str, str], ...]]]:
    if rol == "admin":
        return SECCIONES_ADMIN
    if rol == "empresa":
        return SECCIONES_PORTAL
    return SECCIONES_NEGOCIO


def _barra_lateral(
    secciones: Sequence[tuple[str, tuple[tuple[str, str], ...]]],
    ruta_activa: str,
    rol: str,
) -> None:
    with ui.element("aside").classes("db-sidebar").props('aria-label="Navegación principal"'):
        with ui.row().classes("db-sidebar__marca w-full"):
            ui.html(
                '<span class="db-sidebar__icono" aria-hidden="true">spa</span>',
                sanitize=False,
            )
            ui.label("ACETATO").classes("db-sidebar__nombre")
        for grupo, enlaces in secciones:
            ui.label(grupo).classes("db-sidebar__grupo")
            for etiqueta, ruta in enlaces:
                activa = ruta == ruta_activa or (ruta_activa == "/admin" and ruta == "/admin/panel")
                enlace = ui.link("", ruta).classes(
                    "db-sidebar__enlace w-full"
                    + (" db-sidebar__enlace--activo" if activa else "")
                )
                enlace.props(f'aria-current="{"page" if activa else "false"}"')
                with enlace:
                    ui.html(
                        f'<span class="db-sidebar__icono" aria-hidden="true">{_icono(etiqueta)}</span>',
                        sanitize=False,
                    )
                    ui.label(etiqueta).classes("db-sidebar__texto")
        with ui.element("div").classes("db-sidebar__pie w-full"):
            destino = "/facturacion/nueva" if rol == "admin" else "/portal/catalogo"
            ui.link("Acción rápida", destino).classes("db-sidebar__enlace w-full")
            with ui.element("div").classes("db-sidebar__enlace w-full"):
                ui.html(
                    '<span class="db-sidebar__icono" aria-hidden="true">logout</span>',
                    sanitize=False,
                )
                ui.link("Cerrar sesión", "/logout").classes("db-sidebar__texto")


def _buscador(secciones: Sequence[tuple[str, tuple[tuple[str, str], ...]]]) -> None:
    with ui.element("div").classes("db-topbar__buscador relative w-full"):
        busqueda = ui.input(placeholder="Buscar secciones o acciones…").props("borderless dense")
        with busqueda:
            ui.html(
                '<span class="db-sidebar__icono" aria-hidden="true">search</span>',
                sanitize=False,
            ).classes("absolute left-2 top-2 opacity-60")
        resultados = ui.element("div").classes("db-acciones absolute bg-white shadow-lg z-50")

        def filtrar(evento: Any) -> None:
            resultados.clear()
            consulta = str(evento.value or "").strip().lower()
            if len(consulta) < 2:
                resultados.classes(add="db-oculto")
                return
            coincidencias = [
                (etiqueta, ruta)
                for grupo, enlaces in secciones
                for etiqueta, ruta in enlaces
                if consulta in etiqueta.lower() or consulta in grupo.lower()
            ][:6]
            resultados.classes(remove="db-oculto")
            with resultados:
                if coincidencias:
                    for etiqueta, ruta in coincidencias:
                        ui.link(f"{_icono(etiqueta)}  {etiqueta}", ruta).classes("db-boton-suave")
                else:
                    ui.label("Sin coincidencias en el menú").classes("db-card__subtitulo p-3")

        busqueda.on_value_change(filtrar)


def _notificaciones(avisos: Any) -> None:
    """Acepta una lista o una función que la calcula al abrir el diálogo."""
    with ui.dialog() as dialogo, ui.card().classes("db-card w-full max-w-md"):
        ui.label("Notificaciones").classes("db-card__titulo")
        contenido = ui.element("div").classes("w-full")

        def abrir() -> None:
            contenido.clear()
            items = avisos() if callable(avisos) else avisos
            with contenido:
                if not items:
                    ui.label("No hay avisos pendientes.").classes("db-card__subtitulo")
                for aviso in items:
                    with ui.element("div").classes("db-notificacion w-full"):
                        ui.element("span").classes("db-notificacion__punto")
                        with ui.column().classes("gap-0"):
                            ui.label(str(aviso.get("titulo") or "")).classes("font-semibold")
                            ui.label(str(aviso.get("detalle") or "")).classes("db-card__subtitulo")
                            if aviso.get("ruta"):
                                ui.link("Ver detalle", str(aviso["ruta"])).classes(
                                    "orq-boton orq-boton--texto"
                                )
            dialogo.open()

    inicial = avisos() if callable(avisos) else avisos
    icono = "notifications" if inicial else "notifications_none"
    boton = ui.button(icon=icono, on_click=abrir).props("flat round dense")
    if inicial:
        boton.props(f'badge-color="orange" badge="{len(inicial)}"')
    boton.props('aria-label="Notificaciones"')


def _perfil(rol: str, nombre: str) -> None:
    with ui.dialog() as dialogo, ui.card().classes("db-card w-full max-w-sm"):
        with ui.row().classes("items-center gap-3 w-full"):
            ui.element("div").classes("db-avatar").props("aria-hidden=true")
            with ui.column().classes("gap-0"):
                ui.label(nombre or ("Administración" if rol == "admin" else "Mi empresa")).classes("font-semibold")
                ui.label("Administrador" if rol == "admin" else "Empresa").classes("db-card__subtitulo")
        ui.link("Mi cuenta" if rol != "admin" else "Configuración", "/portal/mi-cuenta" if rol != "admin" else "/configuracion").classes("db-boton-suave w-full")
        ui.link("Cerrar sesión", "/logout").classes("db-boton-suave w-full")
    with ui.element("button").classes("db-perfil").props('aria-label="Menú del perfil"').on("click", dialogo.open):
        inicial = (nombre or "A").strip()[:1].upper()
        ui.html(f'<span class="db-avatar" aria-hidden="true">{inicial}</span>', sanitize=False)
        ui.label(nombre or ("Admin" if rol == "admin" else "Empresa")).classes("gt-sm")


def _carrito(rol: str) -> None:
    """Acceso al carrito con el contador real de la pestaña."""
    if rol != "empresa":
        return
    try:
        from state.sesion import contar_carrito, sesion

        cantidad = contar_carrito(sesion.carrito)
    except Exception:
        cantidad = 0
    enlace = ui.link("", "/portal/carrito").classes("db-carrito")
    enlace.props('aria-label="Ir al carrito"')
    with enlace:
        ui.html(
            '<span class="db-sidebar__icono" aria-hidden="true">shopping_cart</span>',
            sanitize=False,
        )
        ui.label(str(cantidad) if cantidad else "").classes(
            "orq-contador-carrito db-carrito__numero"
        ).props('aria-hidden="true"')


def _topbar(
    shell: Any,
    secciones: Sequence[tuple[str, tuple[tuple[str, str], ...]]],
    avisos: Sequence[Mapping[str, Any]],
    rol: str,
    nombre: str,
    buscador: bool = True,
) -> None:
    with ui.element("header").classes("db-topbar w-full"):
        cerrado = _leer("db_sidebar", "abierto") == "cerrado"

        def alternar_sidebar() -> None:
            no_cerrado = "db-shell--cerrado" not in (shell._classes or "")
            shell.classes(add="db-shell--cerrado" if no_cerrado else None, remove=None if no_cerrado else "db-shell--cerrado")
            shell.classes(add="db-shell--abierto" if not no_cerrado else None, remove=None if not no_cerrado else "db-shell--abierto")
            _guardar("db_sidebar", "cerrado" if no_cerrado else "abierto")

        ui.button(icon="menu", on_click=alternar_sidebar).props("flat round dense")
        if buscador:
            _buscador(secciones)
        _carrito(rol)
        _notificaciones(avisos)
        modo = ui.dark_mode(value=bool(_leer("db_modo_oscuro", False)))
        boton_modo = ui.button(
            icon="light_mode" if modo.value else "dark_mode",
            on_click=lambda: None,
        ).props("flat round dense")

        def alternar_modo() -> None:
            modo.value = not modo.value
            _guardar("db_modo_oscuro", bool(modo.value))
            boton_modo.set_icon("light_mode" if modo.value else "dark_mode")
            ui.run_javascript("location.reload()")

        boton_modo.on_click(alternar_modo)
        boton_modo.props('aria-label="Cambiar entre modo claro y oscuro"')
        _perfil(rol, nombre)


def construir_shell(
    titulo: str,
    *,
    ruta_activa: str,
    subtitulo: str = "",
    migas: Sequence[tuple[str, str | None]] | None = None,
    avisos: Any = (),
    acciones: Callable[[], None] | None = None,
    rol: str | None = None,
    buscador: bool = True,
) -> tuple[Any, Any]:
    """Construye el shell y deja el slot de contenido abierto para la página.

    Devuelve ``(shell, slot)``. El llamador debe cerrar el slot cuando termina
    la página; hacerlo con un generador que se abandona provoca errores al
    finalizar el contexto, porque la pila de slots ya está vacía.
    """
    rol = rol or rol_actual() or "empresa"
    nombre = nombre_negocio() if rol == "empresa" else ""
    secciones = _secciones(rol)
    cerrado = _leer("db_sidebar", "abierto") == "cerrado"
    clases = "db-shell w-full" + (" db-shell--cerrado" if cerrado else "")
    with ui.element("div").classes(clases) as shell:
        _barra_lateral(secciones, ruta_activa, rol)
        with ui.element("div").classes("db-principal"):
            _topbar(shell, secciones, avisos, rol, nombre, buscador)
            with ui.element("main").classes("db-contenido w-full") as contenido:
                encabezado(titulo, subtitulo, migas, acciones)
    slot = contenido.default_slot
    slot.__enter__()
    return shell, slot


@contextmanager
def dashboard(
    titulo: str,
    *,
    ruta_activa: str,
    subtitulo: str = "",
    migas: Sequence[tuple[str, str | None]] | None = None,
    avisos: Any = (),
    acciones: Callable[[], None] | None = None,
    rol: str | None = None,
    buscador: bool = True,
) -> Iterator[Any]:
    """Abre el layout del dashboard. Todo lo que se cree dentro va al contenido.

    ``buscador=False`` deja fuera la caja de texto de la topbar en pantallas
    cuyo contrato prohíbe entradas libres (por ejemplo, el asistente guiado).
    """
    shell, slot = construir_shell(
        titulo,
        ruta_activa=ruta_activa,
        subtitulo=subtitulo,
        migas=migas,
        avisos=avisos,
        acciones=acciones,
        rol=rol,
        buscador=buscador,
    )
    try:
        yield shell
    finally:
        slot.__exit__(None, None, None)


__all__ = ["construir_shell", "dashboard"]
