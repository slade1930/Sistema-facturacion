import os
import secrets
from hashlib import md5, sha256
from pathlib import Path
from urllib.parse import quote, urlencode

import httpx
from fastapi import Response
from fastapi.responses import RedirectResponse
from nicegui import app, ui

from components.acetato_recursos import color_token, inyectar_recursos
from components.forms import boton_orquidea, campo_orquidea, mostrar_error
from components.layout import datos_negocio, montar_layout
from components.shared import estado_cargando, estado_vacio, sello_estado, tabla_orquidea
from pages.auth import cambiar_clave as _pagina_cambiar_clave
from pages.auth import login as _pagina_login
from pages.auth import logout as _pagina_logout
from pages.auth import registro as _pagina_registro
from pages.catalogo import carrito as _pagina_carrito
from pages.catalogo import catalogo as _pagina_catalogo
from pages.empresa import asistente as _pagina_portal_asistente
from pages.empresa import carrito as _pagina_portal_carrito
from pages.empresa import catalogo as _pagina_portal_catalogo
from pages.empresa import compra_exitosa as _pagina_portal_compra_exitosa
from pages.empresa import factura_detalle as _pagina_portal_factura_detalle
from pages.empresa import facturas as _pagina_portal_facturas
from pages.empresa import inicio as _pagina_portal_inicio
from pages.empresa import mi_cuenta as _pagina_portal_mi_cuenta
from pages.empresa import pedidos as _pagina_portal_pedidos
from pages.empresa import pronostico as _pagina_portal_pronostico
from pages.empresa import recomendaciones as _pagina_portal_recomendaciones
from pages.facturacion import configuracion as _pagina_configuracion
from pages.facturacion import detalle as _pagina_detalle
from pages.facturacion import historial as _pagina_historial
from pages.facturacion import nueva as _pagina_nueva
from pages.pedidos import convertir_a_factura as _pagina_convertir
from pages.pedidos import detalle_pedido as _pagina_detalle_pedido
from pages.pedidos import formulario_pedido as _pagina_formulario
from pages.pedidos import pedido_exitoso as _pagina_exitoso
from pages.pedidos import pedidos_pendientes as _pagina_pedidos
from pages.verificar import verificar as _pagina_verificar
from state.cliente_api import ClienteApi
from theme import inyectar_tema


def _secreto_almacenamiento() -> str:
    """Secreto propio de la UI, nunca derivado de la API-Key del backend."""
    configurado = os.getenv("UI_STORAGE_SECRET", "").strip()
    if configurado:
        return sha256(configurado.encode("utf-8")).hexdigest()
    # Solo en pruebas: valor temporal aleatorio que no persiste entre ejecuciones.
    if os.getenv("PYTEST_CURRENT_TEST"):
        return sha256(secrets.token_bytes(32)).hexdigest()
    raise RuntimeError(
        "UI_STORAGE_SECRET no está configurada; no se puede iniciar la interfaz."
    )


app.add_static_files(
    "/static", str(Path(__file__).parent / "static"), max_cache_age=0
)


@app.get("/media/{nombre}")
def servir_logo(nombre: str) -> Response:
    """Muestra el logo guardado por el backend sin exponer su dirección interna."""
    if not nombre or "/" in nombre or "\\" in nombre or ".." in nombre:
        return Response(status_code=404)
    base = os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")
    try:
        with httpx.Client(timeout=5.0) as cliente:
            respuesta = cliente.get(f"{base}/media/{quote(nombre)}")
    except Exception:
        return Response(status_code=502)
    return Response(
        content=respuesta.content,
        status_code=respuesta.status_code,
        media_type=respuesta.headers.get("content-type", "application/octet-stream"),
    )


app.colors(
    primary=color_token("violeta"),
    secondary=color_token("ciruela"),
    accent=color_token("fucsia"),
    positive=color_token("exito"),
    negative=color_token("alerta"),
    warning=color_token("alerta"),
    info=color_token("violeta"),
    dark=color_token("ciruela"),
)
inyectar_recursos()
inyectar_tema()


cliente = ClienteApi()


def _obtener_historial(limite: int = 5) -> list[dict]:
    respuesta = cliente.get("/api/v1/historial", params={"limite": limite})
    return list(respuesta.get("items") or [])


def _obtener_pedidos_por_facturar() -> list[dict] | None:
    try:
        return list(
            cliente.get("/api/v1/pedidos/por-facturar", params={"limite": 500})
        )
    except Exception:
        return None


def _ticket_ultima(factura: dict) -> None:
    with ui.element("section").classes("orq-ticket w-full"):
        with ui.row().classes("orq-ticket-cabecera w-full"):
            with ui.column().classes("gap-0"):
                ui.label(str(factura.get("numero_serie") or "")).classes(
                    "orq-ticket-folio"
                )
                ui.label(f"Fecha {factura.get('fecha') or ''}").classes(
                    "orq-ticket-fecha"
                )
            sello_estado(str(factura.get("estado") or ""))
        with ui.column().classes("orq-ticket-datos w-full"):
            with ui.element("div").classes("orq-dato"):
                ui.label("Cliente").classes("orq-dato-etiqueta")
                ui.label(str(factura.get("cliente_nombre") or "")).classes(
                    "orq-dato-valor"
                )
            with ui.element("div").classes("orq-dato"):
                ui.label("RUC").classes("orq-dato-etiqueta")
                ui.label(str(factura.get("cliente_ruc") or "")).classes(
                    "orq-dato-valor"
                )
        with ui.column().classes("orq-ticket-totales"):
            ui.html(
                '<div class="orq-dato"><span class="orq-dato-etiqueta">Total</span>'
                '<span class="orq-total" data-valor="'
                + str(factura.get("total") or "0.00")
                + '">'
                + str(factura.get("total") or "0.00")
                + "</span></div>"
            )
        with ui.row().classes("orq-ticket-acciones w-full"):
            ui.link(
                "Ver factura",
                f"/facturacion/detalle?factura_id={factura.get('id') or ''}",
            ).classes("orq-boton orq-boton--texto")


@app.get("/", include_in_schema=False)
def raiz_a_login():
    """La raíz entra directo al portal; la portada sigue en /inicio."""
    return RedirectResponse(url="/login", status_code=307)


@ui.page("/inicio")
def inicio() -> None:
    montar_layout()

    with ui.element("section").classes("orq-hero w-full"):
        ui.label("Tu facturación, en orden").classes("orq-hero-titulo")
        ui.label(
            "Elige una acción, revisa lo emitido o comprueba una factura."
        ).classes("orq-hero-bajada")
        with ui.column().classes("orq-hero-ultima w-full") as ultima:
            estado_cargando(3)

    try:
        facturas = _obtener_historial(5)
    except Exception as error:
        ultima.clear()
        mostrar_error(ultima, error)
        facturas = []
    else:
        ultima.clear()
        with ultima:
            if facturas:
                ui.label("Última factura emitida").classes("orq-bloque-ayuda")
                _ticket_ultima(facturas[0])
            else:
                estado_vacio(
                    "Todavía no emitiste facturas.",
                    "Cuando emitas una, aparece acá.",
                )

    with ui.element("section").classes("orq-bloque w-full"):
        ui.label("¿Qué quieres hacer?").classes("orq-bloque-titulo")
        ui.label("Entradas directas a las tareas del negocio.").classes(
            "orq-bloque-ayuda"
        )
        entradas = (
            ("01", "Emitir una factura", "Facturación", "/facturacion/nueva"),
            ("02", "Revisar las emitidas", "Facturación", "/facturacion/historial"),
            ("03", "Armar un pedido", "Pedidos", "/pedidos/formulario"),
            ("04", "Ver productos", "Catálogo", "/catalogo"),
            ("05", "Comprobar una factura", "Consultar", "/verificar"),
            ("06", "Entrar al portal de empresas", "Empresas", "/login"),
        )
        with ui.column().classes("orq-entradas w-full"):
            for numero, texto, seccion, ruta in entradas:
                with ui.link("", ruta).classes("orq-entrada") as enlace:
                    ui.label(numero).classes("orq-entrada-numero")
                    ui.label(texto).classes("orq-entrada-titulo")
                    ui.label(seccion).classes("orq-entrada-seccion")
                enlace.props(f'aria-label="{texto}"')

    with ui.element("section").classes("orq-bloque w-full"):
        ui.label("Cómo funciona").classes("orq-bloque-titulo")
        ui.label("Del pedido a la verificación, sin pasos ocultos.").classes(
            "orq-bloque-ayuda"
        )
        pasos = (
            ("01", "Pedido", "Elige los productos y confirma la entrega."),
            ("02", "Factura", "Emite el talonario con cliente, líneas e ITBMS."),
            ("03", "QR", "La factura queda lista para compartir con su código."),
            ("04", "Verificación", "Cualquiera puede comprobar los datos con serie y código."),
        )
        with ui.row().classes("orq-pasos w-full"):
            for numero, titulo, texto in pasos:
                with ui.column().classes("orq-paso"):
                    ui.label(numero).classes("orq-paso-numero")
                    ui.label(titulo).classes("orq-paso-titulo")
                    ui.label(texto).classes("orq-paso-texto")

    with ui.element("section").classes("orq-bloque w-full"):
        ui.label("Actividad reciente").classes("orq-bloque-titulo")
        pedidos = _obtener_pedidos_por_facturar()
        if pedidos is not None:
            ui.label(f"Pedidos por facturar: {len(pedidos)}").classes(
                "orq-aviso-pedidos"
            )
        with ui.column().classes("w-full") as actividad:
            estado_cargando(5)
        actividad.clear()
        with actividad:
            if facturas:
                columnas = [
                    {
                        "name": "numero_serie",
                        "label": "Número",
                        "field": "numero_serie",
                        "align": "left",
                    },
                    {"name": "fecha", "label": "Fecha", "field": "fecha", "align": "left"},
                    {
                        "name": "cliente_nombre",
                        "label": "Cliente",
                        "field": "cliente_nombre",
                        "align": "left",
                    },
                    {
                        "name": "total",
                        "label": "Total",
                        "field": "total",
                        "align": "right",
                    },
                    {
                        "name": "estado",
                        "label": "Estado",
                        "field": "estado",
                        "align": "left",
                    },
                ]
                tabla_orquidea(columnas, facturas, row_key="numero_serie")
            else:
                estado_vacio("No hay actividad para mostrar.")

    with ui.element("section").classes("orq-bloque w-full"):
        ui.label("Verificación pública").classes("orq-bloque-titulo")
        ui.label(
            "Ingresa los datos impresos en la factura para comprobarla."
        ).classes("orq-bloque-ayuda")
        with ui.element("div").classes("orq-verificar-bloque"):
            with ui.column().classes("orq-verificar-campos w-full"):
                serie = campo_orquidea(
                    "Número de serie", placeholder="FAC-2026-0001"
                )
                codigo = campo_orquidea(
                    "Código de verificación", placeholder="El que aparece en la factura"
                )

            def verificar_desde_inicio() -> None:
                if not str(serie.value or "").strip() or not str(
                    codigo.value or ""
                ).strip():
                    ui.notify(
                        "Ingresa el número de serie y el código de verificación.",
                        type="warning",
                    )
                    return
                consulta = urlencode(
                    {
                        "numero_serie": str(serie.value).strip(),
                        "codigo": str(codigo.value).strip(),
                    }
                )
                ui.navigate.to(f"/verificar?{consulta}")

            boton_orquidea("Verificar", verificar_desde_inicio)

    negocio = datos_negocio()
    partes = []
    if negocio.get("nombre"):
        partes.append(negocio["nombre"])
    if negocio.get("ruc"):
        partes.append(f"RUC {negocio['ruc']}")
    if partes:
        ui.label(" · ".join(partes)).classes("orq-pie")


# Registro de rutas del administrador (etapa C2): solo imports, sin tocar el
# comportamiento existente ni la configuración de la aplicación.
from pages.admin import auditoria as _pagina_admin_auditoria  # noqa: E402
from pages.admin import catalogo as _pagina_admin_catalogo  # noqa: E402
from pages.admin import empresas as _pagina_admin_empresas  # noqa: E402
from pages.admin import inventario as _pagina_admin_inventario  # noqa: E402
from pages.admin import ml as _pagina_admin_ml  # noqa: E402
from pages.admin import ml_anomalias as _pagina_admin_ml_anomalias  # noqa: E402
from pages.admin import ml_asistente as _pagina_admin_ml_asistente  # noqa: E402
from pages.admin import ml_pronostico as _pagina_admin_ml_pronostico  # noqa: E402
from pages.admin import ml_recomendaciones as _pagina_admin_ml_recomendaciones  # noqa: E402
from pages.admin import panel as _pagina_admin_panel  # noqa: E402
from pages.admin import pedidos as _pagina_admin_pedidos  # noqa: E402
from pages.admin import por_facturar as _pagina_admin_por_facturar  # noqa: E402


ui.run(
    host="0.0.0.0",
    port=int(os.getenv("UI_PORT", "8080")),
    title="Orquídea",
    storage_secret=_secreto_almacenamiento(),
)
