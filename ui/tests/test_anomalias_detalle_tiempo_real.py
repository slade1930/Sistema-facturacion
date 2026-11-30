"""Detalle real de anomalías y reflejo del KPI del panel sin recargar."""

import asyncio
import sys
from pathlib import Path
from typing import Any

import pytest
from nicegui import ui
from nicegui.testing import user_simulation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pages.admin import ml_anomalias, panel
from state import auth


class ApiAnomalias:
    """Backend simulado, sin red: responde como el endpoint real de anomalías."""

    client = object()

    def __init__(self, items: list[dict[str, Any]]) -> None:
        self.items = [dict(item) for item in items]
        self.pendientes = len(items)
        self.llamadas: list[tuple[str, str, Any]] = []

    def get(self, ruta: str, params: dict[str, Any] | None = None) -> Any:
        self.llamadas.append(("GET", ruta, params or {}))
        if ruta == "/api/v1/ml/estado":
            return {"modelos": []}
        if ruta == "/api/v1/admin/ml/anomalias":
            filtrar_pendientes = (params or {}).get("estado_revision") == "pendiente"
            items = [] if filtrar_pendientes and not self.pendientes else self.items
            return {
                "items": items,
                "total": self.pendientes,
                "limite": (params or {}).get("limite", 20),
                "desplazamiento": 0,
                "evaluado": True,
            }
        return {}

    def post(self, ruta: str, json: Any = None) -> Any:
        self.llamadas.append(("POST", ruta, json))
        if not ruta.endswith("/revision"):
            return {}
        factura_id = int(ruta.split("/")[-2])
        for item in self.items:
            if int(item.get("factura_id") or 0) == factura_id:
                item["revision"] = {
                    "estado": (json or {}).get("accion"),
                    "nombre_usuario": "Ana",
                    "fecha": "2026-11-28T10:15:00+00:00",
                    "nota": (json or {}).get("nota"),
                }
                self.pendientes = max(0, self.pendientes - 1)
                return dict(item)
        return {}


def _item(factura_id: int = 7) -> dict[str, Any]:
    return {
        "factura_id": factura_id,
        "numero_serie": "FAC-2026-0007",
        "fecha": "2026-11-27",
        "cliente_nombre": "Empresa de prueba",
        "total": "10.50",
        "puntaje_anomalia": 90.0,
        "motivo_anomalia": "Monto fuera de patron",
        "estado_contable": "emitida",
        "revision": {
            "estado": "pendiente",
            "nombre_usuario": None,
            "fecha": None,
            "nota": "Mensaje real del backend",
        },
        "mensaje": "La factura supera el patron habitual",
    }


def _revisiones(api: ApiAnomalias) -> list[Any]:
    return [llamada for llamada in api.llamadas if llamada[1].endswith("/revision")]


@pytest.mark.anyio
async def test_detalle_muestra_datos_reales_y_aviso_permanente(monkeypatch):
    api = ApiAnomalias([_item()])
    monkeypatch.setattr(auth, "cliente_portal", lambda: api, raising=False)

    async with user_simulation(root=ml_anomalias.pagina_anomalias) as user:
        await user.open("/")
        await user.should_see("FAC-2026-0007")
        await user.should_not_see("esta anomalia se ha corregido")

        user.find(kind=ui.button, content="Ver anomalía").click()
        await user.should_see("Detalle de la anomalía")
        await user.should_see("Número de factura: FAC-2026-0007")
        await user.should_see("Fecha: 2026-11-27")
        await user.should_see("Cliente: Empresa de prueba")
        await user.should_see("Puntaje: 90 / 100")
        await user.should_see("Motivo: Monto fuera de patron")
        await user.should_see("Estado contable: emitida")
        await user.should_see("Nota: Mensaje real del backend")
        await user.should_see("Mensaje: La factura supera el patron habitual")

        user.find(kind=ui.button, content="Marcar como revisada/legítima").click()
        await user.should_see("Confirmar revisión")
        user.find(kind=ui.button, content="Confirmar revisión").click()
        await user.should_see("Revisión guardada: revisada como legítima.")
        await user.should_see("esta anomalia se ha corregido")
        assert ml_anomalias.leer_pendientes() == 0

    revisiones = _revisiones(api)
    assert revisiones and revisiones[0][2] == {"accion": "revisada_legitima"}


@pytest.mark.anyio
async def test_kpi_del_panel_baja_de_cinco_a_cuatro_sin_recargar(monkeypatch):
    api = ApiAnomalias([_item(id) for id in range(1, 6)])
    monkeypatch.setattr(panel, "cliente_admin", lambda: api)
    monkeypatch.setattr(auth, "cliente_portal", lambda: api, raising=False)

    async def raiz() -> None:
        # Dos pestañas del mismo usuario: panel y bandeja.
        ui.page("/admin/ml/anomalias")(ml_anomalias.pagina_anomalias)
        await panel.pagina_panel()

    async with user_simulation(root=raiz) as user:
        await user.open("/")
        await user.should_see("Anomalías sugeridas por el modelo")
        etiqueta = next(
            iter(user.find(kind=ui.label, marker="kpi-anomalias-valor").elements)
        )
        assert etiqueta.text == "5"

        await user.open("/admin/ml/anomalias")
        await user.should_see("FAC-2026-0007")
        user.find(kind=ui.button, content="Marcar como revisada/legítima").click()
        await user.should_see("Confirmar revisión")
        user.find(kind=ui.button, content="Confirmar revisión").click()
        await user.should_see("Revisión guardada: revisada como legítima.")

        # La etiqueta vieja del panel se actualiza sola, sin volver a abrirlo.
        for _ in range(40):
            if etiqueta.text == "4":
                break
            await asyncio.sleep(0.1)
        assert etiqueta.text == "4"
        assert ml_anomalias.leer_pendientes() == 4

    revisiones = _revisiones(api)
    assert revisiones and revisiones[0][2] == {"accion": "revisada_legitima"}
    assert not any(
        llamada[0] in {"PUT", "PATCH", "DELETE"} for llamada in api.llamadas
    )
