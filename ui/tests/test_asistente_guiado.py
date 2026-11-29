"""Pruebas del asistente guiado: catálogo por rol, payload e historial."""

import sys
from pathlib import Path
from typing import Any

import pytest
from nicegui import ui
from nicegui.testing import User, user_simulation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from components import asistente_guiado
from pages.admin import ml_asistente as admin_asistente
from pages.empresa import asistente as portal_asistente
from state import auth

ESTADO = {
    "modelos": [
        {
            "clave": "asistente",
            "nombre": "Asistente de consultas",
            "fuente": "Ventas internas",
            "etiqueta": "Asistente",
            "entrenado": True,
            "entrenado_en": "2026-11-26T09:15:00Z",
        }
    ]
}

OPCIONES = {
    "categorias": [
        {"id": 2, "nombre": "Aceites"},
        {"id": 3, "nombre": "Lácteos"},
    ],
    "productos": [
        {
            "id": 12,
            "nombre": "Aceite de oliva",
            "categoria_id": 2,
            "categoria": "Aceites",
            "imagen": None,
        },
        {
            "id": 15,
            "nombre": "Leche entera",
            "categoria_id": 3,
            "categoria": "Lácteos",
            "imagen": None,
        },
    ],
    "empresas": [
        {"id": 7, "nombre": "Empresa Uno", "sector": "alimentos"},
        {"id": 8, "nombre": "Empresa Dos", "sector": "tecnologia"},
    ],
}


class ApiFalsa:
    """Doble del cliente HTTP; las respuestas pueden ser funciones."""

    client = object()

    def __init__(self, respuestas: dict[str, Any]) -> None:
        self.respuestas = respuestas
        self.llamadas: list[tuple[str, str, Any]] = []

    def _responder(self, ruta: str, datos: Any) -> Any:
        valor = self.respuestas.get(ruta, {})
        return valor(datos) if callable(valor) else valor

    def get(self, ruta: str, params: dict[str, Any] | None = None) -> Any:
        self.llamadas.append(("GET", ruta, params or {}))
        return self._responder(ruta, params or {})

    def post(self, ruta: str, json: Any = None) -> Any:
        self.llamadas.append(("POST", ruta, json))
        return self._responder(ruta, json)

    def rutas(self) -> list[str]:
        return [llamada[1] for llamada in self.llamadas]

    def guiadas(self) -> list[dict[str, Any]]:
        return [
            llamada[2]
            for llamada in self.llamadas
            if llamada[1] == asistente_guiado.RUTA_GUIADA
        ]


@pytest.fixture
def sesion_portal(monkeypatch):
    monkeypatch.setattr(auth, "token", lambda: "token-de-prueba", raising=False)
    monkeypatch.setattr(
        auth,
        "datos_usuario",
        lambda: {
            "rol": "empresa",
            "cuenta_id": 3,
            "empresa": {"id": 7, "nombre": "Empresa Uno"},
        },
        raising=False,
    )

    async def conectar() -> None:
        return None

    monkeypatch.setattr(auth, "conectar", conectar, raising=False)


def _respuesta_guiada(texto: str) -> dict[str, Any]:
    return {
        "evaluado": True,
        "modelo": "asistente",
        "resultado": {
            "intencion": "ventas_por_mes",
            "confianza": 0.96,
            "respuesta": texto,
            "consulta": "consulta interna del backend",
            "filtros": {},
            "datos": [{"mes": "11", "total": "125.50"}],
            "total": 1,
        },
    }


def _api_base(**extra: Any) -> ApiFalsa:
    respuestas: dict[str, Any] = {
        asistente_guiado.RUTA_ESTADO: ESTADO,
        asistente_guiado.RUTA_OPCIONES: OPCIONES,
    }
    respuestas.update(extra)
    return ApiFalsa(respuestas)


def _selector(user: User, etiqueta: str, valor: str) -> None:
    elemento = next(
        elemento
        for elemento in user.find(ui.select).elements
        if elemento.props.get("label") == etiqueta
    )
    with user.client:
        elemento.value = valor


@pytest.mark.anyio
async def test_portal_no_ofrece_facturas_en_revision_ni_empresa(monkeypatch, sesion_portal):
    api = _api_base()
    monkeypatch.setattr(auth, "cliente_portal", lambda: api, raising=False)
    monkeypatch.setattr(asistente_guiado, "_almacen_usuario", lambda: {})

    async with user_simulation(root=portal_asistente.pagina_asistente) as user:
        await user.open("/")
        await user.should_see("Ventas por mes")
        await user.should_see("Comparación de meses")
        await user.should_see("Empresas con más pedidos")
        await user.should_see("Tendencia de un producto")
        await user.should_see("Productos más vendidos")
        await user.should_not_see("Facturas en revisión")
        await user.should_not_see("Tu pregunta")
        with pytest.raises(AssertionError):
            user.find(ui.input)  # no hay caja de texto libre
        assert all(
            elemento.props.get("label") != "Empresa"
            for elemento in user.find(ui.select).elements
        )

    assert asistente_guiado.RUTA_OPCIONES in api.rutas()
    assert "/api/v1/ml/asistente/consultar" not in api.rutas()
    assert "/api/v1/portal/ml/asistente/consultar" not in api.rutas()


@pytest.mark.anyio
async def test_admin_si_ofrece_facturas_en_revision_y_selector_de_empresa(monkeypatch):
    api = _api_base()
    monkeypatch.setattr(admin_asistente, "cliente_admin", lambda: api, raising=False)
    monkeypatch.setattr(asistente_guiado, "_almacen_usuario", lambda: {})

    async with user_simulation(root=admin_asistente.pagina_asistente_admin) as user:
        await user.open("/")
        await user.should_see("Facturas en revisión")
        assert any(
            elemento.props.get("label") == "Empresa"
            for elemento in user.find(ui.select).elements
        )


@pytest.mark.anyio
async def test_payload_guiado_usa_intencion_y_parametros_de_selectores(monkeypatch):
    api = _api_base(
        **{
            asistente_guiado.RUTA_GUIADA: {
                "evaluado": True,
                "modelo": "asistente",
                "resultado": {
                    "intencion": "ventas_por_producto",
                    "confianza": 0.93,
                    "respuesta": "Las ventas del aceite aumentaron.",
                    "datos": [{"producto": "Aceite de oliva", "total": "10.00"}],
                },
            }
        }
    )
    monkeypatch.setattr(admin_asistente, "cliente_admin", lambda: api, raising=False)
    monkeypatch.setattr(asistente_guiado, "_almacen_usuario", lambda: {})

    async with user_simulation(root=admin_asistente.pagina_asistente_admin) as user:
        await user.open("/")
        user.find(kind=ui.button, content="Tendencia de un producto").click()
        _selector(user, "Año", "2026")
        _selector(user, "Categoría", "2")
        _selector(user, "Producto", "12")
        user.find(kind=ui.button, content="Consultar").click()
        await user.should_see("Entendí tu pregunta como: Ventas por producto")
        await user.should_see("Las ventas del aceite aumentaron.")
        await user.should_see("Aceite de oliva")
        await user.should_see("ⓘ Fuente: Ventas internas")

    assert api.guiadas() == [
        {
            "intencion": "ventas_por_producto",
            "parametros": {"anio": 2026, "producto_id": 12},
        }
    ]
    assert "/api/v1/ml/asistente/consultar" not in api.rutas()


@pytest.mark.anyio
async def test_historial_repite_la_ultima_consulta(monkeypatch, sesion_portal):
    contador = {"valor": 0}

    def responder_guiada(_datos: Any) -> dict[str, Any]:
        contador["valor"] += 1
        return _respuesta_guiada(f"Consulta número {contador['valor']}.")

    almacen: dict[str, Any] = {}
    api = _api_base(**{asistente_guiado.RUTA_GUIADA: responder_guiada})
    monkeypatch.setattr(auth, "cliente_portal", lambda: api, raising=False)
    monkeypatch.setattr(
        asistente_guiado, "_almacen_usuario", lambda: almacen, raising=False
    )

    async with user_simulation(root=portal_asistente.pagina_asistente) as user:
        await user.open("/")
        user.find(kind=ui.button, content="Comparación de meses").click()
        _selector(user, "Año", "2026")
        _selector(user, "Mes", "11")
        user.find(kind=ui.button, content="Consultar").click()
        await user.should_see("Consulta número 1.")
        await user.should_see("Repetir")
        user.find(kind=ui.button, content="Repetir").click()
        await user.should_see("Consulta número 2.")

    esperado = {
        "intencion": "ventas_por_mes",
        "parametros": {"anio": 2026, "mes": 11},
    }
    assert api.guiadas() == [esperado, esperado]
    assert almacen["ml_asistente_recientes_empresa"][0]["parametros"] == {
        "anio": 2026,
        "mes": 11,
    }


def test_historial_tope_cinco_y_storage_ausente(monkeypatch):
    monkeypatch.setattr(asistente_guiado, "_almacen_usuario", lambda: None)
    assert asistente_guiado.leer_recientes("empresa") == []
    asistente_guiado.guardar_reciente("empresa", {"clave": "sin-storage"})

    almacen: dict[str, Any] = {}
    monkeypatch.setattr(asistente_guiado, "_almacen_usuario", lambda: almacen)
    for indice in range(7):
        asistente_guiado.guardar_reciente(
            "admin", {"clave": "ventas_por_mes", "parametros": {"anio": 2020 + indice}}
        )

    recientes = asistente_guiado.leer_recientes("admin")
    assert len(recientes) == 5
    assert recientes[0]["parametros"]["anio"] == 2026
    assert asistente_guiado.leer_recientes("empresa") == []
