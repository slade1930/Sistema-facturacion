"""Acciones reales del administrador sobre pedidos: actualizar y eliminar."""

from datetime import datetime, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.catalogo import ClienteB2B, EstadoPedido, PedidoB2B


def _crear_pedido(db: Session, notas: str) -> PedidoB2B:
    cliente = ClienteB2B(
        nombre_empresa="Cliente Acciones Pedido",
        ruc="RUC-ACCIONES-PEDIDO",
        email_contacto="acciones-pedido@ejemplo.local",
        sector="tecnologia",
        activo=True,
    )
    db.add(cliente)
    db.flush()
    pedido = PedidoB2B(
        cliente_id=cliente.id,
        estado=EstadoPedido.PENDIENTE,
        total_estimado=Decimal("10.00"),
        notas=notas,
        fecha_creacion=datetime.now(timezone.utc),
    )
    db.add(pedido)
    db.flush()
    return pedido


def test_actualizar_pedido_desde_admin(client: TestClient, db: Session) -> None:
    pedido = _crear_pedido(db, "Notas originales")

    respuesta = client.patch(
        f"/api/v1/admin/pedidos/{pedido.id}",
        json={"estado": "procesando", "notas": "Notas actualizadas"},
    )

    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["estado"] == "procesando"
    assert datos["notas"] == "Notas actualizadas"
    db.refresh(pedido)
    assert pedido.estado == EstadoPedido.PROCESANDO


def test_eliminar_pedido_desde_admin(client: TestClient, db: Session) -> None:
    pedido = _crear_pedido(db, "Pedido a eliminar")
    identificador = pedido.id

    respuesta = client.delete(f"/api/v1/admin/pedidos/{identificador}")

    assert respuesta.status_code == 204, respuesta.text
    assert client.get(f"/api/v1/admin/pedidos/{identificador}").status_code == 404


def test_no_se_puede_facturar_un_pedido_con_el_parche(client: TestClient, db: Session) -> None:
    pedido = _crear_pedido(db, "Sin factura")

    respuesta = client.patch(
        f"/api/v1/admin/pedidos/{pedido.id}", json={"estado": "facturado"}
    )

    assert respuesta.status_code == 409, respuesta.text
    db.refresh(pedido)
    assert pedido.estado == EstadoPedido.PENDIENTE
