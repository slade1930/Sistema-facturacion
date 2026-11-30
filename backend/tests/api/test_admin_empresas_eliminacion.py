"""Eliminación administrativa segura de empresas sin historial comercial."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalogo import ClienteB2B, PedidoB2B
from app.services.auth import limpiar_intentos

NOMBRE = "Empresa Admin Eliminacion"
CLAVE = "Clave1234"


def _registrar(client: TestClient, nombre: str, ruc: str) -> int:
    respuesta = client.post(
        "/api/v1/auth/registro",
        json={
            "nombre_empresa": nombre,
            "ruc": ruc,
            "direccion": "Calle Admin 2",
            "telefono": "60000010",
            "correo": f"{ruc.lower()}-admin@ejemplo.local",
            "sucursal": "Central",
            "contrasena": CLAVE,
            "sector": "tecnologia",
        },
    )
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()["empresa"]["id"]


def test_eliminar_empresa_sin_historial(client: TestClient) -> None:
    limpiar_intentos("testclient", NOMBRE)
    empresa_id = _registrar(client, NOMBRE, "RUC-ADM-ELIM-1")

    respuesta = client.delete(f"/api/v1/admin/empresas/{empresa_id}")

    assert respuesta.status_code == 204, respuesta.text
    assert client.get(f"/api/v1/admin/empresas/{empresa_id}").status_code == 404
    limpiar_intentos("testclient", NOMBRE)


def test_no_eliminar_empresa_con_pedidos(client: TestClient, db: Session) -> None:
    nombre = f"{NOMBRE} Con Pedidos"
    limpiar_intentos("testclient", nombre)
    empresa_id = _registrar(client, nombre, "RUC-ADM-ELIM-2")
    db.add(
        PedidoB2B(
            cliente_id=empresa_id,
            estado="pendiente",
            total_estimado="10.00",
            notas="Pedido de prueba",
        )
    )
    db.commit()

    respuesta = client.delete(f"/api/v1/admin/empresas/{empresa_id}")

    assert respuesta.status_code == 409, respuesta.text
    assert (
        db.scalar(select(ClienteB2B).where(ClienteB2B.id == empresa_id)) is not None
    )
    limpiar_intentos("testclient", nombre)
