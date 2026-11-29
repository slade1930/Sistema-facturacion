"""Pruebas de interfaz de las pantallas de ML, sin depender del backend."""

import asyncio
import math
import sys
from pathlib import Path
from typing import Any

import pytest
from nicegui import ui
from nicegui.testing import user_simulation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from components import ml as ml_comun
from pages.admin import ml as ml_admin
from pages.admin import ml_anomalias
from pages.empresa import asistente as portal_asistente
from pages.empresa import pronostico as portal_pronostico
from pages.empresa import recomendaciones as portal_recomendaciones
from state import auth


ESTADO = {
    "modelos": [
        {
            "clave": "pronostico",
            "nombre": "Pronóstico de ingresos",
            "fuente": "Ventas internas",
            "etiqueta": "Pronóstico",
            "entrenado": True,
            "entrenado_en": "2026-11-28T15:06:00Z",
        },
        {
            "clave": "recomendaciones",
            "nombre": "Recomendador de productos",
            "fuente": "Pedidos de la empresa",
            "etiqueta": "Recomendaciones",
            "entrenado": True,
            "entrenado_en": "2026-11-27T10:30:00+00:00",
        },
        {
            "clave": "asistente",
            "nombre": "Asistente de consultas",
            "fuente": "Datos de la empresa",
            "etiqueta": "Asistente",
            "entrenado": True,
            "entrenado_en": "2026-11-26T09:15:00Z",
        },
        {
            "clave": "anomalias",
            "nombre": "Detección de anomalías",
            "fuente": "Facturas históricas",
            "etiqueta": "Anomalías",
            "entrenado": True,
            "entrenado_en": "2026-11-25T08:45:00Z",
        },
    ]
}


class ApiFalsa:
    client = object()

    def __init__(self, respuestas: dict[str, Any]) -> None:
        self.respuestas = respuestas
        self.llamadas: list[tuple[str, str, Any]] = []

    def get(self, ruta: str, params: dict[str, Any] | None = None) -> Any:
        self.llamadas.append(("GET", ruta, params or {}))
        return self.respuestas.get(ruta, {})

    def post(self, ruta: str, json: Any = None) -> Any:
        self.llamadas.append(("POST", ruta, json))
        return self.respuestas.get(ruta, {})

    def rutas(self) -> list[str]:
        return [llamada[1] for llamada in self.llamadas]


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


def test_ayudas_ml_no_muestran_valores_invalidos():
    assert ml_comun.fecha_entrenamiento("2026-11-28T15:06:00Z") == (
        "28/11/2026 15:06 UTC"
    )
    assert ml_comun.numero_seguro(None) == "—"
    assert ml_comun.numero_seguro(float("nan")) == "—"
    assert ml_comun.texto_seguro("NaN") == "—"
    assert ml_comun.series_de(
        {"periodos": ["2026-12", "2027-01"], "valores": [10, None]}
    ) == [{"periodo": "2026-12", "valor": 10.0}]
    assert ml_comun.motivo_no_disponible(
        {"motivo": "sin modelo"}, ESTADO, None, ()
    ) == ml_comun.SIN_MODELO
    assert ml_comun.motivo_no_disponible(
        {}, {"modelos": [{"clave": "x", "entrenado": False}]}, "x", ()
    ) == ml_comun.SIN_MODELO
    assert ml_comun.motivo_no_disponible({}, ESTADO, "pronostico", ()) == (
        ml_comun.SIN_DATOS
    )


@pytest.mark.anyio
async def test_portal_recomendaciones_usa_endpoint_del_portal(
    monkeypatch, sesion_portal
):
    api = ApiFalsa(
        {
            "/api/v1/ml/estado": ESTADO,
            "/api/v1/portal/ml/recomendaciones": {
                "evaluado": True,
                "modelo": "recomendaciones",
                "resultado": {
                    "recomendaciones": [
                        {
                            "producto_id": 2,
                            "razon": "Por tus compras",
                            "origen": "historial",
                            "precio_caja": "10.00",
                            "precio_unidad": "1.00",
                        }
                    ]
                },
            },
            "/api/v1/productos": {
                "items": [{"id": 2, "nombre": "Producto real"}]
            },
        }
    )
    monkeypatch.setattr(auth, "cliente_portal", lambda: api, raising=False)

    async with user_simulation(root=portal_recomendaciones.pagina_recomendaciones) as user:
        await user.open("/")
        await user.should_see("Recomendaciones para tu empresa")
        await user.should_see("Producto real")
        await user.should_see("Sugerencia automática")
        await user.should_see("ⓘ Fuente: Pedidos de la empresa")
        await user.should_see("27/11/2026 10:30 UTC")

    assert "/api/v1/portal/ml/recomendaciones" in api.rutas()
    assert not any(ruta.startswith("/api/v1/admin") for ruta in api.rutas())
    assert not any("anomalias" in ruta for ruta in api.rutas())


@pytest.mark.anyio
async def test_portal_pronostico_muestra_sus_cifras_y_fuente(
    monkeypatch, sesion_portal
):
    api = ApiFalsa(
        {
            "/api/v1/ml/estado": ESTADO,
            "/api/v1/portal/ml/pronostico": {
                "evaluado": True,
                "modelo": "pronostico",
                "resultado": {
                    "nivel": "empresa",
                    "empresa_id": 7,
                    "periodos": ["2026-12", "2027-01"],
                    "valores": [100.5, 200],
                    "horizonte": 6,
                },
            },
        }
    )
    monkeypatch.setattr(auth, "cliente_portal", lambda: api, raising=False)

    async with user_simulation(root=portal_pronostico.pagina_pronostico) as user:
        await user.open("/")
        await user.should_see("Pronóstico de tus ingresos")
        await user.should_see("Ingresos proyectados")
        await user.should_see("200.00")
        await user.should_see("ⓘ Fuente: Ventas internas")
        await user.should_see("28/11/2026 15:06 UTC")

    assert (
        "GET",
        "/api/v1/portal/ml/pronostico",
        {"meses": 6},
    ) in api.llamadas
    assert not any(ruta.startswith("/api/v1/admin") for ruta in api.rutas())


@pytest.mark.anyio
async def test_portal_asistente_usa_el_endpoint_guiado_y_sus_datos(
    monkeypatch, sesion_portal
):
    from components import asistente_guiado

    api = ApiFalsa(
        {
            "/api/v1/ml/estado": ESTADO,
            "/api/v1/ml/opciones": {
                "categorias": [],
                "productos": [],
                "empresas": [],
            },
            "/api/v1/ml/asistente/consultar-guiada": {
                "evaluado": True,
                "modelo": "asistente",
                "resultado": {
                    "intencion": "ventas_por_mes",
                    "confianza": None,
                    "respuesta": "Facturaste 125.50 en noviembre.",
                    "datos": [{"mes": "11", "total": "125.50"}],
                },
            },
        }
    )
    monkeypatch.setattr(auth, "cliente_portal", lambda: api, raising=False)
    monkeypatch.setattr(asistente_guiado, "_almacen_usuario", lambda: {})

    async with user_simulation(root=portal_asistente.pagina_asistente) as user:
        await user.open("/")
        await user.should_see("Ventas por mes")
        await user.should_not_see("Facturas en revisión")
        user.find(kind=ui.button, content="Ventas por mes").click()
        user.find(kind=ui.button, content="Consultar").click()
        await user.should_see("Entendí tu pregunta como: Ventas por mes")
        await user.should_see("Facturaste 125.50 en noviembre.")
        await user.should_see("125.50")

    guiadas = [
        llamada[2]
        for llamada in api.llamadas
        if llamada[1] == "/api/v1/ml/asistente/consultar-guiada"
    ]
    assert guiadas and "empresa_id" not in guiadas[0]["parametros"]
    assert "/api/v1/portal/ml/asistente/consultar" not in api.rutas()
    assert "/api/v1/ml/asistente/consultar" not in api.rutas()


def test_admin_reentrenar_construye_las_rutas_del_trabajo():
    api = ApiFalsa(
        {
            "/api/v1/admin/ml/reentrenar": {
                "job_id": "job-1",
                "estado": "en curso",
            },
            "/api/v1/ml/entrenamiento/job%201": {
                "job_id": "job 1",
                "estado": "completado",
                "pasos": [],
                "progreso": 100,
            },
        }
    )
    assert ml_admin.iniciar_reentrenamiento(api)["job_id"] == "job-1"
    assert ml_admin.estado_reentrenamiento(api, "job 1")["estado"] == "completado"
    assert api.llamadas[0] == ("POST", "/api/v1/admin/ml/reentrenar", {})
    assert api.llamadas[1][1] == "/api/v1/ml/entrenamiento/job%201"


@pytest.mark.anyio
async def test_admin_ml_muestra_cuatro_modulos_y_puede_reentrenar(monkeypatch):
    api = ApiFalsa(
        {
            "/api/v1/ml/estado": ESTADO,
            "/api/v1/admin/ml/anomalias": {
                "items": [],
                "total": 0,
                "limite": 5,
                "desplazamiento": 0,
                "evaluado": True,
            },
            "/api/v1/admin/ml/pronostico": {
                "evaluado": True,
                "modelo": "pronostico",
                "resultado": {"periodos": ["2026-12"], "valores": [10]},
            },
            "/api/v1/admin/ml/recomendaciones": {
                "evaluado": True,
                "modelo": "recomendaciones",
                "resultado": {"recomendaciones": []},
            },
        }
    )
    monkeypatch.setattr(auth, "cliente_portal", lambda: api, raising=False)

    async with user_simulation(root=ml_admin.pagina_ml) as user:
        await user.open("/")
        await user.should_see("Aprendizaje automático")
        await user.should_see("Anomalías")
        await user.should_see("Pronóstico")
        await user.should_see("Recomendaciones")
        await user.should_see("Asistente")
        await user.should_see("Reentrenar modelos")
        await user.should_see("ⓘ Fuente: Ventas internas")

    assert "/api/v1/ml/estado" in api.rutas()


@pytest.mark.anyio
async def test_admin_anomalias_revisa_sin_tocar_el_estado_contable(monkeypatch):
    item = {
        "factura_id": 7,
        "numero_serie": "FAC-2026-0007",
        "fecha": "2026-11-27",
        "cliente_nombre": "Cliente Uno",
        "total": 10.5,
        "puntaje_anomalia": 0.9,
        "motivo_anomalia": "Monto fuera de patrón",
        "estado_contable": "pendiente",
        "revision": None,
    }
    api = ApiFalsa(
        {
            "/api/v1/ml/estado": ESTADO,
            "/api/v1/admin/ml/anomalias": {
                "items": [item],
                "total": 1,
                "limite": 20,
                "desplazamiento": 0,
                "evaluado": True,
            },
            "/api/v1/admin/ml/anomalias/7/revision": dict(
                item, revision={"estado": "revisada_legitima"}
            ),
        }
    )
    monkeypatch.setattr(auth, "cliente_portal", lambda: api, raising=False)

    async with user_simulation(root=ml_anomalias.pagina_anomalias) as user:
        await user.open("/")
        await user.should_see("FAC-2026-0007")
        await user.should_see("Marcar como revisada/legítima")
        await user.should_see("Escalar")
        await user.should_see("Descargar CSV")
        await user.should_see("Descargar PDF")
        user.find(kind=ui.button, content="Marcar como revisada/legítima").click()
        await user.should_see("Confirmar revisión")
        await user.should_see("Nota (opcional)")
        user.find(kind=ui.button, content="Confirmar revisión").click()
        await user.should_see("Revisión guardada: revisada como legítima.")

    revisiones = [
        llamada
        for llamada in api.llamadas
        if llamada[1].endswith("/revision")
    ]
    assert revisiones and revisiones[0][2] == {"accion": "revisada_legitima"}
    assert not any(
        llamada[0] in {"PUT", "PATCH", "DELETE"} for llamada in api.llamadas
    )


def test_admin_anomalias_formatea_y_exporta():
    fila = ml_anomalias.fila_visible(
        {
            "numero_serie": "FAC-1",
            "total": 12.5,
            "puntaje_anomalia": float("nan"),
            "estado_contable": None,
            "revision": {"estado": "escalada"},
        }
    )
    assert fila["total"] == "12.50"
    assert fila["puntaje_anomalia"] == "—"
    assert fila["estado_contable"] == "—"
    assert fila["revision_estado"] == "escalada"

    api = ApiFalsa({})
    ml_anomalias.exportar(api, "pdf")
    assert (
        "GET",
        "/api/v1/admin/ml/anomalias/exportar",
        {"formato": "pdf"},
    ) in api.llamadas


def test_ayudas_ml_descartan_infinitos():
    assert math.isnan(float("nan"))
    assert not ml_comun.es_numero(float("inf"))
    assert ml_comun.limpiar_numero(float("nan")) is None
