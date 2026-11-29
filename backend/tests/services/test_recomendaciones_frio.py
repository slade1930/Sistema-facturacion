"""Pruebas del recomendador de arranque en frío (sin red y sin secretos)."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models.catalogo import (
    Categoria,
    ClienteB2B,
    EstadoPedido,
    LineaPedidoB2B,
    PedidoB2B,
    Producto,
    TipoEmpaque,
)
from app.models.inventario import Inventario
from app.services import recomendaciones_frio as servicio

HOY = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def db():
    motor = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(motor)
    sesion = sessionmaker(bind=motor, expire_on_commit=False)()
    try:
        yield sesion
    finally:
        sesion.close()
        motor.dispose()


def _empresa(db, nombre: str, sector: str) -> ClienteB2B:
    empresa = ClienteB2B(
        nombre_empresa=nombre,
        ruc=f"RUC-{nombre}",
        email_contacto=f"{nombre.lower().replace(' ', '')}@ejemplo.local",
        sector=sector,
        activo=True,
    )
    db.add(empresa)
    db.flush()
    return empresa


def _producto(
    db,
    nombre: str,
    *,
    sector: str = "tecnologia",
    activo: bool = True,
    stock: int = 20,
    dias_creacion: int = 30,
) -> Producto:
    categoria = db.query(Categoria).filter_by(nombre=f"Cat {sector}").first()
    if categoria is None:
        categoria = Categoria(nombre=f"Cat {sector}", sector=sector)
        db.add(categoria)
        db.flush()
    producto = Producto(
        categoria_id=categoria.id,
        nombre=nombre,
        sku=f"SKU-{nombre}",
        precio_caja=Decimal("10.00"),
        precio_unidad=Decimal("1.00"),
        unidades_por_caja=10,
        estado_activo=activo,
        imagen=f"https://res.cloudinary.com/demo/image/upload/{nombre}.jpg",
        fecha_creacion=HOY - timedelta(days=dias_creacion),
    )
    db.add(producto)
    db.flush()
    db.add(
        Inventario(
            producto_id=producto.id,
            existencias=Decimal(str(stock)),
            stock_minimo=Decimal("0"),
        )
    )
    db.flush()
    return producto


def _pedido(db, empresa, items, *, dias: int = 5, estado=EstadoPedido.FACTURADO):
    pedido = PedidoB2B(
        cliente_id=empresa.id,
        estado=estado,
        total_estimado=Decimal("10.00"),
        fecha_creacion=HOY - timedelta(days=dias),
    )
    db.add(pedido)
    db.flush()
    for orden, (producto, cantidad) in enumerate(items):
        db.add(
            LineaPedidoB2B(
                pedido_id=pedido.id,
                producto_id=producto.id,
                cantidad=Decimal(str(cantidad)),
                subtotal=Decimal(str(cantidad * 10)),
                orden=orden,
                tipo_empaque=TipoEmpaque.CAJA,
            )
        )
    db.flush()
    return pedido


def _parametros():
    return {
        "hoy": HOY,
        "min_empresas": 3,
        "ventana_dias": 365,
        "decaimiento_dias": 90,
    }


def _escenario_base(db):
    """7 empresas de tecnología, una nueva sin pedidos y productos variados."""
    empresas = [
        _empresa(db, f"Tecnológica {i}", "tecnologia") for i in range(1, 7)
    ]
    nueva = _empresa(db, "Nueva Tech", "tecnologia")
    turismo = _empresa(db, "Turismo Uno", "turismo")
    turismo2 = _empresa(db, "Turismo Dos", "turismo")

    teclado = _producto(db, "Teclado", stock=30)
    monitor = _producto(db, "Monitor", stock=30)
    laptop = _producto(db, "Laptop", stock=30)
    raton = _producto(db, "Ratón", stock=30, dias_creacion=400)
    sin_stock = _producto(db, "SinStock", stock=0)
    inactivo = _producto(db, "Inactivo", activo=False)
    playa = _producto(db, "Playa", sector="turismo", stock=30)

    for empresa in empresas[:5]:
        _pedido(db, empresa, [(teclado, 2)])
    for empresa in empresas[:4]:
        _pedido(db, empresa, [(monitor, 1)])
    for empresa in empresas[:3]:
        _pedido(db, empresa, [(laptop, 1)])
    for empresa in empresas[:2]:
        _pedido(db, empresa, [(raton, 9)])
    for empresa in empresas[:4]:
        _pedido(db, empresa, [(sin_stock, 3), (inactivo, 3)])
    for empresa in (turismo, turismo2, empresas[0]):
        _pedido(db, empresa, [(playa, 2)])
    db.commit()
    return nueva, teclado, monitor, laptop, raton, sin_stock, inactivo, playa


def test_empresa_nueva_recibe_top_de_su_sector_y_razon(db):
    nueva, teclado, monitor, laptop, *_ = _escenario_base(db)

    resultado = servicio.recomendar_para_empresa(
        db,
        nueva.id,
        n=3,
        hoy=HOY,
        min_empresas=3,
        decaimiento_dias=90,
        ventana_dias=365,
    )

    assert resultado["es_arranque"] is True
    assert resultado["titulo"] == "Recomendado para empezar"
    assert [item["producto_id"] for item in resultado["recomendaciones"]] == [
        teclado.id,
        monitor.id,
        laptop.id,
    ]
    assert resultado["recomendaciones"][0]["razon"] == (
        "Lo piden 5 de 7 empresas de tecnología"
    )
    assert resultado["recomendaciones"][0]["origen"] == "sector"
    assert resultado["recomendaciones"][0]["imagen"].startswith("https://")


def test_no_mecla_otros_sectores_y_respeta_minimo_de_empresas(db):
    nueva, _, _, _, raton, sin_stock, inactivo, playa = _escenario_base(db)

    resultado = servicio.recomendar_para_empresa(
        db,
        nueva.id,
        n=3,
        hoy=HOY,
        min_empresas=3,
        decaimiento_dias=90,
        ventana_dias=365,
    )
    ids = {item["producto_id"] for item in resultado["recomendaciones"]}
    assert playa.id not in ids
    assert raton.id not in ids
    assert sin_stock.id not in ids
    assert inactivo.id not in ids


def test_respaldo_global_cuando_el_sector_no_tiene_datos(db):
    _escenario_base(db)
    nueva_salud = _empresa(db, "Clínica Nueva", "salud")

    resultado = servicio.recomendar_para_empresa(
        db, nueva_salud.id, n=3, hoy=HOY
    )

    assert resultado["recomendaciones"]
    assert all(
        item["origen"] == "global" for item in resultado["recomendaciones"][:3]
    )
    assert resultado["recomendaciones"][0]["razon"] == (
        "Muy pedido en la plataforma"
    )


def test_peso_del_historial_crece_y_cambia_el_origen(monkeypatch, db):
    nueva, teclado, monitor, laptop, _, _, _, _ = _escenario_base(db)
    monkeypatch.setattr(
        servicio, "_puntajes_ml", lambda *args, **kwargs: {laptop.id: 1.0}
    )

    sin_historial = servicio.recomendar_para_empresa(db, nueva.id, n=4, hoy=HOY)
    assert sin_historial["peso_historial"] == 0.0

    _pedido(db, nueva, [(monitor, 1)], dias=2)
    db.commit()
    con_un_pedido = servicio.recomendar_para_empresa(db, nueva.id, n=4, hoy=HOY)
    assert 0 < con_un_pedido["peso_historial"] < 0.5

    for _ in range(5):
        _pedido(db, nueva, [(monitor, 1)], dias=1)
    db.commit()
    con_historial = servicio.recomendar_para_empresa(db, nueva.id, n=4, hoy=HOY)
    assert con_historial["peso_historial"] > con_un_pedido["peso_historial"]
    assert con_historial["peso_historial"] > 0.5
    assert con_historial["recomendaciones"][0]["producto_id"] == laptop.id
    assert con_historial["recomendaciones"][0]["origen"] == "historial propio"
    assert con_historial["titulo"] == "Recomendado para ti"


def test_carrito_y_respaldo_de_catalogo(db):
    db.query(PedidoB2B).delete()
    db.query(LineaPedidoB2B).delete()
    db.commit()
    empresa = _empresa(db, "Sin Datos", "salud")
    en_carrito = _producto(db, "Novedad", stock=5, dias_creacion=1)
    novedad = _producto(db, "Novedad Dos", stock=5, dias_creacion=2)

    resultado = servicio.recomendar_para_empresa(
        db, empresa.id, n=2, producto_ids=[en_carrito.id], hoy=HOY
    )

    ids = {item["producto_id"] for item in resultado["recomendaciones"]}
    assert en_carrito.id not in ids
    assert novedad.id in ids
    assert all(
        item["razon"] == "Producto destacado del catálogo"
        for item in resultado["recomendaciones"]
    )


def test_ranking_agregado_es_privado_y_decae_por_antiguedad(db):
    empresa = _empresa(db, "Vieja", "tecnologia")
    empresas = [empresa] + [
        _empresa(db, f"Reciente {i}", "tecnologia") for i in range(2)
    ]
    producto = _producto(db, "A", stock=10)
    for item in empresas:
        _pedido(db, item, [(producto, 1)], dias=0)
    viejo = _pedido(db, empresa, [(producto, 1)], dias=300)
    db.commit()

    filas = servicio.ranking_por_sector(db, **_parametros())
    fila = filas["tecnologia"][0]
    assert fila.empresas == 3  # tres empresas, no cuatro pedidos
    assert 3 < fila.volumen < 4  # el pedido viejo aporta menos que uno reciente
    assert viejo.fecha_creacion < HOY - timedelta(days=200)
