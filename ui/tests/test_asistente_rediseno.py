"""Guardarraíles del rediseño del asistente guiado."""

import sys
from pathlib import Path
from typing import Any

import pytest
from nicegui import ui
from nicegui.testing import user_simulation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from components import asistente_guiado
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


class ApiFalsa:
    """Doble mínimo: el único POST permitido es el endpoint guiado."""

    client = object()

    def __init__(self, respuesta_guiada: dict[str, Any] | None = None) -> None:
        self.respuestas = {
            asistente_guiado.RUTA_ESTADO: ESTADO,
            asistente_guiado.RUTA_OPCIONES: {
                "categorias": [],
                "productos": [],
                "empresas": [],
            },
            asistente_guiado.RUTA_GUIADA: respuesta_guiada or {},
        }
        self.llamadas: list[tuple[str, str, Any]] = []

    def get(self, ruta: str, params: dict[str, Any] | None = None) -> Any:
        self.llamadas.append(("GET", ruta, params or {}))
        return self.respuestas.get(ruta, {})

    def post(self, ruta: str, json: Any = None) -> Any:
        self.llamadas.append(("POST", ruta, json))
        return self.respuestas.get(ruta, {})


@pytest.fixture
def sesion_portal(monkeypatch):
    monkeypatch.setattr(auth, "token", lambda: "token-de-prueba", raising=False)
    monkeypatch.setattr(
        auth,
        "datos_usuario",
        lambda: {"rol": "empresa", "cuenta_id": 3, "empresa": {"id": 7}},
        raising=False,
    )

    async def conectar() -> None:
        return None

    monkeypatch.setattr(auth, "conectar", conectar, raising=False)


def _elementos(user: Any) -> list[Any]:
    return list(user.current_layout.descendants())


@pytest.mark.anyio
async def test_rediseno_usa_opciones_en_rejilla_sin_tarjetas_anidadas(
    monkeypatch, sesion_portal
):
    api = ApiFalsa()
    monkeypatch.setattr(auth, "cliente_portal", lambda: api, raising=False)
    monkeypatch.setattr(asistente_guiado, "_almacen_usuario", lambda: {}, raising=False)

    async with user_simulation(root=portal_asistente.pagina_asistente) as user:
        await user.open("/")
        await user.should_see("Ventas por mes")
        elementos = _elementos(user)

    articulos = [elemento for elemento in elementos if elemento.tag == "article"]
    assert len(articulos) == len(asistente_guiado.preguntas_para("empresa")) == 8
    assert all("db-asistente-opcion" in articulo.classes for articulo in articulos)
    activos = [
        articulo
        for articulo in articulos
        if "db-asistente-opcion--activa" in articulo.classes
    ]
    assert len(activos) == 1

    assert any(
        "db-asistente" in elemento.classes and "db-grilla" in elemento.classes
        for elemento in elementos
    )
    assert not any(
        clase.startswith("acetato-asistente-")
        for elemento in elementos
        for clase in elemento.classes
    )
    assert not any(
        "db-card" in elemento.classes
        and any("db-card" in antecesor.classes for antecesor in elemento.ancestors())
        for elemento in elementos
    )


@pytest.mark.anyio
async def test_kpi_historial_refleja_las_consultas_guardadas(monkeypatch, sesion_portal):
    almacen: dict[str, Any] = {
        asistente_guiado.clave_historial("empresa"): [
            {"clave": "ventas_por_mes", "etiqueta": "Ventas por mes"},
            {"clave": "comparacion_meses", "etiqueta": "Comparación de meses"},
        ]
    }
    monkeypatch.setattr(
        asistente_guiado, "_almacen_usuario", lambda: almacen, raising=False
    )
    monkeypatch.setattr(
        auth,
        "cliente_portal",
        lambda: ApiFalsa(),
        raising=False,
    )

    async with user_simulation(root=portal_asistente.pagina_asistente) as user:
        await user.open("/")
        await user.should_see("De 5 como máximo")
        valores = [
            elemento.text
            for elemento in _elementos(user)
            if isinstance(elemento, ui.label) and "db-kpi__valor" in elemento.classes
        ]

    assert len(asistente_guiado.leer_recientes("empresa")) == 2
    assert valores == ["8", "2"]


@pytest.mark.anyio
async def test_respuesta_no_repite_la_cifra_en_resumenes(monkeypatch, sesion_portal):
    api = ApiFalsa(
        {
            "evaluado": True,
            "modelo": "asistente",
            "resultado": {
                "intencion": "ventas_por_mes",
                "confianza": 0.96,
                "respuesta": "Facturaste 125.50 en noviembre.",
                "detalle": "1 factura en noviembre",
                "datos": [{"mes": "11", "total": "125.50"}],
            },
        }
    )
    monkeypatch.setattr(auth, "cliente_portal", lambda: api, raising=False)
    monkeypatch.setattr(asistente_guiado, "_almacen_usuario", lambda: {}, raising=False)

    async with user_simulation(root=portal_asistente.pagina_asistente) as user:
        await user.open("/")
        user.find(kind=ui.button, content="Ventas por mes").click()
        user.find(kind=ui.button, content="Consultar").click()
        await user.should_see("Facturaste 125.50 en noviembre.")
        await user.should_see("ⓘ Fuente: Ventas internas")
        elementos = _elementos(user)

    etiquetas = [
        elemento.text for elemento in elementos if isinstance(elemento, ui.label)
    ]
    assert etiquetas.count("Facturaste 125.50 en noviembre.") == 1
    assert etiquetas.count("Consulta guiada") == 1
    assert not any(texto.startswith("Intención:") for texto in etiquetas)

    cifras = [
        elemento.text
        for elemento in elementos
        if "db-asistente-cifra" in elemento.classes
    ]
    assert cifras == ["Detalle: 1 factura en noviembre", "Confianza: 0.96"]

    filas = [
        fila
        for tabla in elementos
        if isinstance(tabla, ui.table)
        for fila in tabla.props.get("rows", [])
    ]
    assert sum("125.50" in " ".join(map(str, fila.values())) for fila in filas) == 1
    assert api.llamadas[-1][:2] == ("POST", asistente_guiado.RUTA_GUIADA)
