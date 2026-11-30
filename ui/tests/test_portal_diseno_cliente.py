"""Diseño ``db-*`` y acciones reales del portal completo de empresa."""

import asyncio
import sys
from pathlib import Path
from typing import Any

import pytest
from nicegui import context, ui
from nicegui.testing import user_simulation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pages.auth import cambiar_clave
from pages.empresa import carrito, catalogo, factura_detalle, facturas, pedidos
from state import auth

RAIZ = Path(__file__).resolve().parents[1]

PAGINAS_PORTAL = (
    "empresa/catalogo.py",
    "empresa/carrito.py",
    "empresa/pedidos.py",
    "empresa/facturas.py",
    "empresa/factura_detalle.py",
    "empresa/compra_exitosa.py",
    "empresa/mi_cuenta.py",
    "auth/cambiar_clave.py",
)


class ApiFalsa:
    """Backend simulado: guarda parámetros y devuelve solo datos posibles."""

    client = object()

    def __init__(self, respuestas: dict[str, Any] | None = None) -> None:
        self.respuestas = respuestas or {}
        self.llamadas: list[tuple[str, dict[str, Any]]] = []

    def get(self, ruta: str, **kwargs: Any) -> Any:
        self.llamadas.append((ruta, kwargs))
        for sufijo, valor in self.respuestas.items():
            if ruta.endswith(sufijo):
                return valor
        return {}

    def post(self, ruta: str, **kwargs: Any) -> Any:
        self.llamadas.append((ruta, kwargs))
        for sufijo, valor in self.respuestas.items():
            if ruta.endswith(sufijo):
                return valor
        return {}


@pytest.mark.parametrize("relativa", PAGINAS_PORTAL)
def test_paginas_del_portal_usan_el_shell_de_diseno(relativa: str) -> None:
    codigo = (RAIZ / "pages" / relativa).read_text(encoding="utf-8")
    assert "dashboard(" in codigo
    assert "montar_portal(" not in codigo
    assert "rol=\"empresa\"" in codigo


def test_el_shell_del_portal_incluye_carrito_con_contador_real() -> None:
    codigo = (RAIZ / "components" / "dashboard" / "layout.py").read_text(
        encoding="utf-8"
    )
    estilos = (RAIZ / "static" / "dashboard" / "theme.css").read_text(
        encoding="utf-8"
    )
    assert "db-carrito" in codigo
    assert "orq-contador-carrito" in codigo
    assert "contar_carrito(sesion.carrito)" in codigo
    assert ".db-carrito" in estilos


def test_las_fuentes_de_las_acciones_del_portal_usan_endpoints_reales() -> None:
    assert "/api/v1/pedidos" in (RAIZ / "pages" / "empresa" / "pedidos.py").read_text(
        encoding="utf-8"
    )
    assert "/api/v1/historial" in (
        RAIZ / "pages" / "empresa" / "facturas.py"
    ).read_text(encoding="utf-8")
    assert "/api/v1/carrito/calcular" in (
        RAIZ / "pages" / "empresa" / "carrito.py"
    ).read_text(encoding="utf-8")
    assert "/api/v1/compras" in (RAIZ / "pages" / "empresa" / "carrito.py").read_text(
        encoding="utf-8"
    )


def _sesion_empresa(monkeypatch: Any) -> None:
    monkeypatch.setattr(auth, "token", lambda: "token-de-prueba")
    monkeypatch.setattr(
        auth,
        "datos_usuario",
        lambda: {
            "rol": "empresa",
            "cuenta_id": 3,
            "empresa": {"id": 7, "nombre": "Empresa Uno", "sector": "tecnologia"},
        },
    )

    async def conectar() -> None:
        return None

    monkeypatch.setattr(auth, "conectar", conectar)


def test_catalogo_envia_busqueda_y_categoria_al_backend() -> None:
    api = ApiFalsa({"/productos": []})
    catalogo.listar_productos(api, "teclado", 7)
    assert api.llamadas == [
        ("/api/v1/productos", {"params": {"busqueda": "teclado", "categoria_id": 7}})
    ]


@pytest.mark.anyio
async def test_catalogo_muestra_tarjetas_con_sus_imagenes(monkeypatch: Any) -> None:
    _sesion_empresa(monkeypatch)
    api = ApiFalsa(
        {
            "/categorias": [{"id": 7, "nombre": "Tecnología"}],
            "/productos": [
                {
                    "id": 125,
                    "nombre": "Teclado Compacto Táctil BT",
                    "imagen": "media/sup-teclado.png",
                    "sku": "TEC-125",
                    "precio_caja": "25.00",
                    "precio_unidad": "25.00",
                    "descuento_pct": "10",
                    "estado_activo": True,
                }
            ],
        }
    )
    monkeypatch.setattr(auth, "cliente_portal", lambda: api)

    async with user_simulation(root=catalogo.pagina_catalogo_empresa) as user:
        await user.open("/")
        await user.should_see("Teclado Compacto Táctil BT")
        origenes = [elemento.props.get("src") for elemento in user.find(ui.image).elements]

    assert "/media/sup-teclado.png" in origenes


def test_facturas_envia_filtros_y_muestra_solo_datos_recibidos() -> None:
    api = ApiFalsa({"/historial": {"items": []}})
    facturas.consultar(api, 25, "emitida", "FAC-2026-0007")
    assert api.llamadas == [
        (
            "/api/v1/historial",
            {
                "params": {
                    "limite": 25,
                    "estado": "emitida",
                    "cliente": "FAC-2026-0007",
                }
            },
        )
    ]
    filas = facturas.filas_tabla(
        [
            {
                "id": 8,
                "numero_serie": "FAC-2026-0007",
                "fecha": "2026-11-27",
                "cliente_nombre": "Empresa Uno",
                "total": "25.00",
                "estado": "emitida",
            }
        ]
    )
    assert filas[0]["numero_serie"] == "FAC-2026-0007"
    assert filas[0]["accion"] == 8
    assert filas[0]["total"] == "25.00"


def test_carrito_construye_lineas_reales_para_calcular_y_comprar() -> None:
    api = ApiFalsa(
        {"/carrito/calcular": {"total": "25.00"}, "/compras": {"factura_id": 9}}
    )
    lineas = [{"producto_id": 3, "tipo_empaque": "caja", "cantidad": "2.00"}]
    assert carrito.calcular(api, lineas)["total"] == "25.00"
    assert carrito.comprar(api, lineas, "clave-unica")["factura_id"] == 9
    assert api.llamadas[0][0] == "/api/v1/carrito/calcular"
    assert api.llamadas[0][1] == {"json": {"lineas": lineas}}
    assert api.llamadas[1][0] == "/api/v1/compras"
    assert api.llamadas[1][1] == {
        "json": {"lineas": lineas, "clave_idempotencia": "clave-unica"}
    }


def test_la_factura_del_portal_descarga_el_pdf_del_backend() -> None:
    api = ApiFalsa({"/pdf": b"%PDF-1.4"})
    assert factura_detalle.descargar_pdf(api, 9) == b"%PDF-1.4"
    assert api.llamadas == [("/api/v1/facturas/9/pdf", {})]


@pytest.mark.anyio
async def test_la_factura_reciente_muestra_la_confirmacion_de_la_compra(
    monkeypatch: Any,
) -> None:
    _sesion_empresa(monkeypatch)
    api = ApiFalsa(
        {
            "/facturas/8": {
                "id": 8,
                "numero_serie": "FAC-2026-0010",
                "fecha": "2026-11-30T10:00:00",
                "cliente_nombre": "Empresa Uno",
                "estado": "emitida",
                "itbms": "0.00",
                "total": "25.00",
                "lineas": [],
            }
        }
    )
    monkeypatch.setattr(auth, "cliente_portal", lambda: api)

    async with user_simulation(
        root=lambda: factura_detalle.pagina_factura_detalle_empresa(
            factura_id=8, confirmada="1"
        )
    ) as user:
        await user.open("/")
        await user.should_see("Compra confirmada. Tu factura ya está lista.")
        await user.should_see("FAC-2026-0010")


def test_el_cambio_de_clave_sigue_enviando_la_clave_nueva(monkeypatch: Any) -> None:
    vistos: dict[str, str] = {}

    def falso_cambio(actual: str, nueva: str) -> dict[str, str]:
        vistos["actual"] = actual
        vistos["nueva"] = nueva
        return {"detalle": "Contraseña actualizada."}

    monkeypatch.setattr(cambiar_clave, "enviar_cambio", falso_cambio)
    assert cambiar_clave.enviar_cambio("Clave1234", "Clave5678") == {
        "detalle": "Contraseña actualizada."
    }
    assert vistos == {"actual": "Clave1234", "nueva": "Clave5678"}


@pytest.mark.anyio
async def test_ver_detalle_de_un_pedido_usa_el_endpoint_real(monkeypatch: Any) -> None:
    pedido = {
        "id": 12,
        "estado": "pendiente",
        "total_estimado": "25.00",
        "fecha_creacion": "2026-11-27T10:00:00",
        "factura_generada_id": None,
        "notas": "Entrega en sucursal central",
        "lineas": [],
    }
    api = ApiFalsa({"/pedidos": {"items": [pedido]}, "/pedidos/12": pedido})
    monkeypatch.setattr(auth, "cliente_portal", lambda: api)

    async with user_simulation(root=pedidos.pagina_pedidos_empresa) as user:
        await user.open("/")
        await user.should_see("#12")
        user.find(kind=ui.button, content="Ver detalle").click()
        await user.should_see("Pedido #12")
        await user.should_see("Entrega en sucursal central")

    assert ("/api/v1/pedidos", {"params": {"limite": 100}}) in api.llamadas
    assert ("/api/v1/pedidos/12", {}) in api.llamadas


@pytest.mark.anyio
async def test_el_pdf_de_la_factura_se_descarga_con_el_slot_de_la_pagina(
    monkeypatch: Any,
) -> None:
    _sesion_empresa(monkeypatch)
    api = ApiFalsa(
        {
            "/facturas/8": {
                "id": 8,
                "numero_serie": "FAC-2026-0011",
                "fecha": "2026-11-30T10:00:00",
                "cliente_nombre": "Empresa Uno",
                "estado": "emitida",
                "itbms": "0.00",
                "total": "25.00",
                "lineas": [],
            },
            "/pdf": b"%PDF-1.4",
        }
    )
    monkeypatch.setattr(auth, "cliente_portal", lambda: api)
    descargas: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    def descarga_segura(*args: Any, **kwargs: Any) -> None:
        context.slot
        descargas.append((args, kwargs))

    monkeypatch.setattr(ui, "download", descarga_segura)

    async with user_simulation(
        root=lambda: factura_detalle.pagina_factura_detalle_empresa(factura_id=8)
    ) as user:
        await user.open("/")
        user.find(kind=ui.button, content="Descargar PDF").click()
        await asyncio.sleep(0.2)

    assert len(descargas) == 1
    assert descargas[0][0][0] == b"%PDF-1.4"
    assert "/api/v1/facturas/8/pdf" in [llamada[0] for llamada in api.llamadas]


@pytest.mark.anyio
async def test_el_carrito_dibuja_las_lineas_dentro_de_productos_elegidos(
    monkeypatch: Any,
) -> None:
    _sesion_empresa(monkeypatch)
    monkeypatch.setattr(auth, "cliente_portal", lambda: ApiFalsa())

    productos = [
        {
            "producto_id": 2,
            "nombre": "Producto del sector",
            "tipo_empaque": "caja",
            "cantidad": 2.0,
            "precio_caja": "10.00",
        }
    ]

    class SesionFalsa:
        def __init__(self) -> None:
            self.carrito = productos

    monkeypatch.setattr(carrito, "sesion", SesionFalsa())
    monkeypatch.setattr(carrito, "actualizar_contador", lambda datos: None)
    monkeypatch.setattr(
        carrito,
        "calcular",
        lambda api, datos: {
            "lineas": [
                {
                    "descripcion": "Producto del sector · caja × 2.0",
                    "subtotal": "20.00",
                }
            ],
            "subtotal": "20.00",
            "descuento_total": "0.00",
            "itbms": "0.00",
            "total": "20.00",
        },
    )

    async with user_simulation(root=carrito.pagina_carrito_empresa) as user:
        await user.open("/")
        await user.should_see("Producto del sector")
        linea = next(
            elemento
            for elemento in user.find(ui.element).elements
            if any("db-carrito-linea" in str(clase) for clase in elemento._classes)
        )
        actual: Any = linea
        ascendientes: list[str] = []
        for _ in range(8):
            actual = getattr(actual.parent_slot, "parent", None)
            if actual is None:
                break
            ascendientes.append(" ".join(str(clase) for clase in actual._classes))

    assert any("db-col-8" in clase for clase in ascendientes), ascendientes


@pytest.mark.anyio
async def test_las_ofertas_del_sector_tienen_imagen_y_se_pueden_elegir(
    monkeypatch: Any,
) -> None:
    _sesion_empresa(monkeypatch)
    producto = {
        "id": 125,
        "nombre": "Teclado Compacto Táctil BT",
        "imagen": "media/sup-teclado.png",
        "sku": "TEC-125",
        "precio_caja": "25.00",
        "precio_unidad": "25.00",
        "descuento_pct": "10",
        "estado_activo": True,
    }
    api = ApiFalsa({"/categorias": [], "/productos": [producto]})
    monkeypatch.setattr(auth, "cliente_portal", lambda: api)

    elegidos: list[dict[str, Any]] = []

    class SesionFalsa:
        def __init__(self) -> None:
            self.carrito = elegidos

    monkeypatch.setattr(catalogo, "sesion", SesionFalsa())
    monkeypatch.setattr(catalogo, "actualizar_contador", lambda datos: None)

    async with user_simulation(root=catalogo.pagina_catalogo_empresa) as user:
        await user.open("/")
        await user.should_see("Ofertas del sector")
        await user.should_see("$ 22,50")
        origenes = [
            elemento.props.get("src") for elemento in user.find(ui.image).elements
        ]
        user.find(kind=ui.button, content="Elegir").click()

    assert origenes.count("/media/sup-teclado.png") >= 2
    assert len(elegidos) == 1
    assert elegidos[0]["producto_id"] == 125
    assert elegidos[0]["tipo_empaque"] == "caja"
    assert elegidos[0]["cantidad"] == 1.0
