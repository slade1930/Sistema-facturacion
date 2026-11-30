"""Pruebas del sistema de diseño compartido por portal, panel y pantallas ML."""

import os
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from nicegui import ui
from nicegui.testing.user_simulation import user_simulation
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from components.dashboard import dashboard, dashboard_admin, formatos
from pages.admin import panel
from pages.empresa import inicio
from state import auth


class ApiFalsa:
    """Backend simulado: devuelve solo lo que el endpoint real entregaría."""

    client = object()

    def __init__(self, respuestas: dict[str, Any] | None = None) -> None:
        self.respuestas = respuestas or {}
        self.llamadas: list[str] = []

    def get(self, ruta: str, **kwargs: Any) -> Any:
        self.llamadas.append(ruta)
        for sufijo, valor in self.respuestas.items():
            if ruta.endswith(sufijo):
                return valor
        return {}

    def post(self, ruta: str, **kwargs: Any) -> Any:
        self.llamadas.append(ruta)
        for sufijo, valor in self.respuestas.items():
            if ruta.endswith(sufijo):
                return valor
        return {}


@pytest.fixture
def sesion_empresa(monkeypatch):
    """Sesión de empresa con id conocido, sin tocar la base de trabajo."""
    almacen: dict[str, Any] = {}
    monkeypatch.setattr(auth, "_almacen", lambda: almacen)
    monkeypatch.setattr(auth, "token", lambda: "token-de-prueba")
    monkeypatch.setattr(
        auth,
        "datos_usuario",
        lambda: {
            "rol": "empresa",
            "cuenta_id": 3,
            "empresa": {"id": 7, "nombre": "Empresa Uno", "ruc": "123456789-1"},
        },
    )


@pytest.mark.anyio
@pytest.mark.parametrize(
    "rol, visible, oculto",
    [
        ("admin", "Auditoría", "Mis compras"),
        ("empresa", "Mis compras", "Auditoría"),
    ],
)
async def test_dashboard_muestra_el_menu_segun_el_rol(rol, visible, oculto):
    async def pagina() -> None:
        with dashboard("Menú de prueba", ruta_activa="/", rol=rol):
            ui.label("Contenido de prueba")

    async with user_simulation(root=pagina) as user:
        await user.open("/")
        await user.should_see(visible)
        await user.should_see("Contenido de prueba")
        await user.should_not_see(oculto)


@pytest.mark.anyio
async def test_dashboard_usa_la_sesion_cuando_no_recibe_rol(monkeypatch):
    monkeypatch.setattr(
        auth,
        "datos_usuario",
        lambda: {"rol": "empresa", "empresa": {"id": 7, "nombre": "Empresa Uno"}},
    )

    async def pagina() -> None:
        with dashboard("Menú de la empresa", ruta_activa="/portal/inicio"):
            ui.label("Contenido de la empresa")

    async with user_simulation(root=pagina) as user:
        await user.open("/")
        await user.should_see("Mis compras")
        await user.should_not_see("Auditoría")


@pytest.mark.anyio
async def test_dashboard_admin_usa_la_barra_lateral_y_no_la_cabecera_antigua():
    creado: dict[str, Any] = {}

    async def pagina() -> None:
        dashboard_admin("Empresas", ruta_activa="/admin/empresas")
        creado["etiqueta"] = ui.label("Contenido de empresas")

    async with user_simulation(root=pagina) as user:
        await user.open("/")
        await user.should_see("Auditoría")
        await user.should_see("Contenido de empresas")
        antiguas = [
            elemento
            for elemento in user.find(ui.html).elements
            if "orq-header-inner" in elemento.props.get("innerHTML", "")
        ]
        assert antiguas == []

    # El generador del contexto tiene que seguir vivo: si se descarta, el
    # contenido queda fuera del `<main>` y el shell se ve vacío.
    ancestros: list[Any] = []
    actual = creado["etiqueta"].parent_slot.parent
    while actual is not None:
        ancestros.append(actual)
        actual = actual.parent_slot.parent if actual.parent_slot else None
    assert any("db-shell" in (elemento._classes or "") for elemento in ancestros)


def test_el_shell_admin_ocupa_todo_el_ancho():
    css = (
        Path(__file__).resolve().parents[1] / "static" / "dashboard" / "theme.css"
    ).read_text(encoding="utf-8")

    assert "body:has(.db-shell) .nicegui-content" in css
    assert "max-width: none !important" in css
    assert "padding-top: 0 !important" in css


def test_todas_las_pantallas_admin_heredan_el_shell():
    raiz = Path(__file__).resolve().parents[1] / "pages"
    pantallas = [
        raiz / "admin" / nombre
        for nombre in (
            "auditoria.py",
            "catalogo.py",
            "empresas.py",
            "inventario.py",
            "pedidos.py",
            "por_facturar.py",
        )
    ] + [
        raiz / "facturacion" / "configuracion.py",
        raiz / "facturacion" / "nueva.py",
        raiz / "pedidos" / "convertir_a_factura.py",
        raiz / "pedidos" / "pedidos_pendientes.py",
    ]

    for pantalla in pantallas:
        codigo = pantalla.read_text(encoding="utf-8")
        assert "dashboard_admin(" in codigo, pantalla.name
        assert "montar_admin(" not in codigo, pantalla.name
        assert "montar_layout(" not in codigo, pantalla.name


@pytest.mark.anyio
async def test_portal_sin_datos_globales_no_inventa_cifras(monkeypatch, sesion_empresa):
    api = ApiFalsa({"portal/ml/pronostico": {"evaluado": False, "estado": "sin_datos"}})
    monkeypatch.setattr(auth, "cliente_portal", lambda: api)

    async with user_simulation(root=inicio.pagina_inicio) as user:
        await user.open("/")
        await user.should_see("Todavía no hay facturas.")
        await user.should_see("No hay pedidos todavía.")
        await user.should_see("Aún no hay productos pedidos.")
        await user.should_see("Proyección: sin evaluar")
        await user.should_not_see("$ 1.234,50")

    assert any(ruta.endswith("/historial") for ruta in api.llamadas)
    assert any(ruta.endswith("/pedidos") for ruta in api.llamadas)


@pytest.mark.anyio
async def test_admin_sin_evaluar_explica_el_estado_del_modelo(monkeypatch):
    respuestas = {
        "/api/v1/admin/panel/resumen": {
            "desde": "2026-11-01",
            "hasta": "2026-11-28",
            "ingresos_periodo": "0",
            "facturas_periodo": 0,
            "empresas_activas": 0,
            "empresas_total": 0,
            "facturas_en_revision": 0,
        },
        "/api/v1/admin/panel/ingresos": {},
        "/api/v1/admin/panel/productos": {},
        "/api/v1/ml/pronostico": {
            "evaluado": False,
            "estado": "insuficiente",
            "motivo": "No hay datos suficientes",
        },
        "/api/v1/admin/ml/anomalias": {"items": [], "total": 0},
    }
    api = ApiFalsa(respuestas)
    monkeypatch.setattr(panel, "cliente_admin", lambda: api)

    async with user_simulation(root=panel.pagina_panel) as user:
        await user.open("/")
        await user.should_see("Proyección: sin evaluar")
        await user.should_see("No hay sugerencias pendientes del modelo.")
        await user.should_see("Todavía no hay ingresos en este periodo.")


def test_exportar_csv_genera_archivo_con_bom_y_punto_y_coma(monkeypatch):
    descargas: list[tuple[bytes, str]] = []
    monkeypatch.setattr(
        formatos.ui, "download", lambda contenido, nombre: descargas.append((contenido, nombre))
    )
    columnas = (
        {"name": "numero_serie", "label": "Factura"},
        {"name": "total", "label": "Total"},
    )
    formatos.exportar_csv(
        "facturas", [{"numero_serie": "FAC-1", "total": 1234.5}], columnas
    )

    contenido, nombre = descargas[0]
    assert nombre == "facturas.csv"
    assert contenido.startswith(b"\xef\xbb\xbf")
    texto = contenido.decode("utf-8-sig")
    assert "Factura;Total" in texto
    assert "1.234,50" in texto


def test_exportar_pdf_genera_un_pdf_valido(monkeypatch):
    descargas: list[tuple[bytes, str]] = []
    monkeypatch.setattr(
        formatos.ui, "download", lambda contenido, nombre: descargas.append((contenido, nombre))
    )
    columnas = ({"name": "nombre", "label": "Producto"},)
    formatos.exportar_pdf("ranking", "Ranking de productos", [{"nombre": "Aceite"}], columnas)

    contenido, nombre = descargas[0]
    assert nombre == "ranking.pdf"
    assert contenido.startswith(b"%PDF-")
    assert contenido.rstrip().endswith(b"%%EOF")
    assert len(contenido) > 800


def _facturas_de_la_base_de_pruebas() -> list[dict[str, Any]]:
    """Lee la base aislada sin importar la app: la URL se toma del entorno."""
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        pytest.skip("TEST_DATABASE_URL no está definida")
    motor = create_engine(url)
    try:
        with motor.connect() as conexion:
            filas = conexion.execute(
                text(
                    "SELECT numero_serie, fecha, total, estado "
                    "FROM factura ORDER BY fecha, numero_serie"
                )
            ).mappings().all()
            return [dict(fila) for fila in filas]
    finally:
        motor.dispose()


@pytest.mark.anyio
async def test_cifras_del_portal_coinciden_con_la_base(monkeypatch, sesion_empresa):
    facturas = _facturas_de_la_base_de_pruebas()
    total_base = sum(
        (Decimal(str(factura["total"] or 0)) for factura in facturas), Decimal("0")
    )
    api = ApiFalsa(
        {
            "historial": {"items": facturas},
            "portal/ml/pronostico": {"evaluado": False},
        }
    )
    monkeypatch.setattr(auth, "cliente_portal", lambda: api)

    cifras = inicio.resumen_cifras(facturas, [])
    assert cifras["total"] == total_base
    assert len(inicio.leer_items({"items": facturas})) == len(facturas)

    async with user_simulation(root=inicio.pagina_inicio) as user:
        await user.open("/")
        await user.should_see("Total facturado")
        await user.should_see(formatos.moneda(total_base))
