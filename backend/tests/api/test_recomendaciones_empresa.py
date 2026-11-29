"""Acceso al endpoint de recomendaciones y corrección de sector por admin."""

from uuid import uuid4

from fastapi.testclient import TestClient


def _registro(sufijo: str) -> dict:
    return {
        "nombre_empresa": f"Recomendación {sufijo}",
        "ruc": f"RUC-REC-{sufijo}",
        "correo": f"rec-{sufijo}@ejemplo.local",
        "contrasena": "Clave1234",
        "sector": "tecnologia",
    }


def _registrar(client: TestClient) -> dict:
    sufijo = uuid4().hex[:10]
    respuesta = client.post("/api/v1/auth/registro", json=_registro(sufijo))
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


def _bearer(datos: dict) -> dict:
    return {"Authorization": "Bearer " + datos["token"]}


def test_empresa_solo_ve_sus_recomendaciones(client: TestClient):
    empresa_a = _registrar(client)
    empresa_b = _registrar(client)

    propia = client.get(
        f"/api/v1/empresas/{empresa_a['empresa']['id']}/recomendaciones",
        headers=_bearer(empresa_a),
    )
    assert propia.status_code == 200, propia.text
    cuerpo = propia.json()
    assert cuerpo["empresa_id"] == empresa_a["empresa"]["id"]
    assert cuerpo["es_arranque"] is True
    assert cuerpo["titulo"] == "Recomendado para empezar"
    assert isinstance(cuerpo["recomendaciones"], list)
    # Nunca se filtra información de otras empresas en las tarjetas.
    assert all(
        "cliente_id" not in item and "nombre_empresa" not in item
        for item in cuerpo["recomendaciones"]
    )

    ajena = client.get(
        f"/api/v1/empresas/{empresa_b['empresa']['id']}/recomendaciones",
        headers=_bearer(empresa_a),
    )
    assert ajena.status_code == 403
    assert ajena.json()["detail"] == (
        "Solo puedes ver las recomendaciones de tu empresa."
    )


def test_recomendaciones_requieren_api_key(client: TestClient):
    empresa = _registrar(client)
    respuesta = client.get(
        f"/api/v1/empresas/{empresa['empresa']['id']}/recomendaciones",
        headers={"X-API-Key": "", **_bearer(empresa)},
    )
    assert respuesta.status_code == 401


def test_admin_puede_corregir_el_sector(client: TestClient):
    empresa = _registrar(client)
    empresa_id = empresa["empresa"]["id"]

    respuesta = client.put(
        f"/api/v1/admin/empresas/{empresa_id}/sector",
        json={"sector": "turismo"},
    )
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["sector"] == "turismo"

    rechazada = client.put(
        f"/api/v1/admin/empresas/{empresa_id}/sector",
        json={"sector": "salud"},
    )
    assert rechazada.status_code == 422

    denegada = client.put(
        f"/api/v1/admin/empresas/{empresa_id}/sector",
        json={"sector": "comercio"},
        headers=_bearer(empresa),
    )
    assert denegada.status_code == 403
