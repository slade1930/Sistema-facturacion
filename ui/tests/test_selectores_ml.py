"""Pruebas de los selectores dependientes de ML, sin depender del backend."""

import asyncio
import sys
from pathlib import Path
from typing import Any

import pytest
from nicegui import ui
from nicegui.testing import user_simulation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from components.ml import SIN_DATOS, SIN_MODELO
from components.selectores_ml import (
    SIN_DATOS_PRODUCTO,
    TODOS_PRODUCTOS,
    motivo_pronostico,
    origen_legible,
    razon_espanol,
)
from pages.admin import ml_pronostico, ml_recomendaciones
from state import auth

ESTADO = {
    "modelos": [
        {
            "clave": "pronostico",
            "nombre": "Pronóstico de ingresos",
            "fuente": "Ventas internas",
            "entrenado": True,
            "entrenado_en": "2026-11-28T15:06:00Z",
        },
        {
            "clave": "recomendaciones",
            "nombre": "Recomendador de productos",
            "fuente": "Pedidos de la empresa",
            "entrenado": True,
            "entrenado_en": "2026-11-27T10:30:00+00:00",
        },
    ]
}

OPCIONES = {
    "categorias": [
        {"id": 1, "nombre": "Tecnología"},
        {"id": 2, "nombre": "Alimentos"},
    ],
    "productos": [
        {
            "id": 11,
            "nombre": "Laptop",
            "categoria_id": 1,
            "categoria": "Tecnología",
            "imagen": "media/laptop.png",
        },
        {
            "id": 12,
            "nombre": "Mouse",
            "categoria_id": 1,
            "categoria": "Tecnología",
            "imagen": "",
        },
        {
            "id": 21,
            "nombre": "Aceite",
            "categoria_id": 2,
            "categoria": "Alimentos",
            "imagen": "media/aceite.png",
        },
    ],
    "empresas": [
        {"id": 7, "nombre": "Empresa Uno", "sector": "tecnologia"},
        {"id": 8, "nombre": "Empresa Dos", "sector": "alimentos"},
    ],
}

PRONOSTICO = {
    "evaluado": True,
    "modelo": "pronostico",
    "resultado": {
        "nivel": "total",
        "periodos": ["2026-12", "2027-01"],
        "valores": [100.5, 200],
    },
}

RECOMENDACIONES = {
    "evaluado": True,
    "modelo": "recomendaciones",
    "resultado": {
        "recomendaciones": [
            {
                "producto_id": 12,
                "nombre": "Mouse",
                "imagen": "media/mouse.png",
                "razon": "Muy pedido en la plataforma",
                "origen": "global",
            }
        ]
    },
}


class ApiFalsa:
    client = object()

    def __init__(self, respuestas: dict[str, Any]) -> None:
        self.respuestas = respuestas
        self.llamadas: list[tuple[str, str, Any]] = []

    def get(self, ruta: str, params: dict[str, Any] | None = None) -> Any:
        self.llamadas.append(("GET", ruta, params or {}))
        return self.respuestas.get(ruta, {})

    def parametros(self, ruta: str) -> list[dict[str, Any]]:
        return [
            params
            for _, llamada, params in self.llamadas
            if llamada == ruta
        ]


def _api(monkeypatch) -> ApiFalsa:
    api = ApiFalsa(
        {
            "/api/v1/ml/estado": ESTADO,
            "/api/v1/ml/opciones": OPCIONES,
            "/api/v1/productos": {"items": OPCIONES["productos"]},
            "/api/v1/admin/ml/pronostico": PRONOSTICO,
            "/api/v1/admin/ml/recomendaciones": RECOMENDACIONES,
        }
    )
    monkeypatch.setattr(auth, "cliente_portal", lambda: api, raising=False)
    return api


def _selector(user: Any, etiqueta: str) -> Any:
    return next(
        elemento
        for elemento in user.find(ui.select).elements
        if elemento.props.get("label") == etiqueta
    )


def _etiquetas(selector: Any) -> list[str]:
    opciones = selector.options
    if isinstance(opciones, dict):
        return [str(valor) for valor in opciones.values()]
    return [
        str(opcion.get("label"))
        for opcion in opciones
        if isinstance(opcion, dict)
    ]


async def _esperar_llamada(api: ApiFalsa, ruta: str, cantidad: int) -> None:
    for _ in range(50):
        if len(api.parametros(ruta)) >= cantidad:
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"No se registraron {cantidad} llamadas a {ruta}")


async def _esperar_opcion(selector: Any, etiqueta: str) -> None:
    """La bandeja se llena en segundo plano: esperar a que la opción exista."""
    for _ in range(50):
        if etiqueta in _etiquetas(selector):
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"No apareció la opción {etiqueta!r}")


def test_motivo_de_producto_tiene_texto_propio_y_el_resto_no_cambia():
    assert (
        motivo_pronostico(
            {"motivo": "datos insuficientes para el producto"},
            ESTADO,
            None,
            (),
        )
        == SIN_DATOS_PRODUCTO
    )
    assert (
        motivo_pronostico({"motivo": "sin modelo"}, ESTADO, None, ())
        == SIN_MODELO
    )
    assert motivo_pronostico({}, ESTADO, "pronostico", ()) == SIN_DATOS


@pytest.mark.anyio
async def test_cambiar_categoria_recarga_los_productos(monkeypatch):
    _api(monkeypatch)

    async with user_simulation(root=ml_pronostico.pagina_pronostico_admin) as user:
        await user.open("/")
        categoria = _selector(user, "Categoría")
        producto = _selector(user, "Producto")

        await user.should_see("Todos los productos de la categoría")
        assert "Laptop" in _etiquetas(producto)
        assert "Mouse" in _etiquetas(producto)
        assert "Aceite" not in _etiquetas(producto)

        with user.client:
            categoria.value = 2

        assert "Aceite" in _etiquetas(producto)
        assert "Laptop" not in _etiquetas(producto)
        assert producto.value == TODOS_PRODUCTOS


@pytest.mark.anyio
async def test_todos_productos_envia_el_pronostico_sin_producto_id(monkeypatch):
    api = _api(monkeypatch)

    async with user_simulation(root=ml_pronostico.pagina_pronostico_admin) as user:
        await user.open("/")
        await user.should_see("Ingresos proyectados")
        producto = _selector(user, "Producto")
        boton = user.find(kind=ui.button, content="Consultar")

        boton.click()
        await _esperar_llamada(api, "/api/v1/admin/ml/pronostico", 2)
        assert api.parametros("/api/v1/admin/ml/pronostico")[-1] == {"meses": 6}

        with user.client:
            producto.value = "11"
        boton.click()
        await _esperar_llamada(api, "/api/v1/admin/ml/pronostico", 3)

    parametros = api.parametros("/api/v1/admin/ml/pronostico")
    assert parametros[-1] == {"meses": 6, "producto_id": 11}


@pytest.mark.anyio
async def test_exclusiones_de_recomendaciones_envian_producto_ids(monkeypatch):
    api = _api(monkeypatch)

    async with user_simulation(
        root=ml_recomendaciones.pagina_recomendaciones_admin
    ) as user:
        await user.open("/")
        # La bandeja se llena en una tarea en segundo plano: esperar a la
        # primera consulta evita leer las opciones a medio cargar.
        await _esperar_llamada(api, "/api/v1/admin/ml/recomendaciones", 1)
        excluidos = _selector(user, "Productos a excluir")
        await _esperar_opcion(excluidos, "Tecnología · Laptop")
        etiquetas = _etiquetas(excluidos)
        assert "Tecnología · Laptop" in etiquetas
        assert "Alimentos · Aceite" in etiquetas

        with user.client:
            excluidos.value = ["11", "21"]
        user.find(kind=ui.button, content="Ver recomendaciones").click()
        await _esperar_llamada(api, "/api/v1/admin/ml/recomendaciones", 2)
        await user.should_see("ⓘ Origen: Global")

    parametros = api.parametros("/api/v1/admin/ml/recomendaciones")
    assert parametros[-1] == {"n": 5, "producto_ids": "11,21"}


def test_origen_y_razon_nunca_exponen_nombres_de_modelo() -> None:
    item = {"fuente": "autoencoder"}
    assert origen_legible(item) == "Historial propio"
    assert razon_espanol(item) == "Basado en tus pedidos anteriores"


@pytest.mark.anyio
async def test_empresa_nueva_envia_sector_sin_empresa_id(monkeypatch):
    api = _api(monkeypatch)

    async with user_simulation(
        root=ml_recomendaciones.pagina_recomendaciones_admin
    ) as user:
        await user.open("/")
        empresa = _selector(user, "Empresa")
        await _esperar_opcion(empresa, "Empresa nueva de sector: Tecnología")
        assert "Empresa nueva de sector: Tecnología" in _etiquetas(empresa)

        with user.client:
            empresa.value = "nueva:tecnologia"
        user.find(kind=ui.button, content="Ver recomendaciones").click()
        await _esperar_llamada(api, "/api/v1/admin/ml/recomendaciones", 2)

    parametros = api.parametros("/api/v1/admin/ml/recomendaciones")
    assert parametros[-1] == {"n": 5, "sector": "tecnologia"}
    assert "empresa_id" not in parametros[-1]
