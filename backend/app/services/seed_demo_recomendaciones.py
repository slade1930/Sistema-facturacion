"""Datos de demostración para probar el arranque en frío.

No crea cuentas ni contraseñas: solo empresas, pedidos y líneas marcadas como
demo. Es idempotente por RUC y por `clave_idempotencia`, así que se puede volver
a ejecutar sin duplicar nada. Los productos salen del catálogo real con stock;
si un sector no tiene productos con existencias, se omite y se informa.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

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
from app.services.recomendaciones_frio import texto_sector

SECTORES_DEMO = (
    "tecnologia",
    "turismo",
    "supermercado",
    "alimentos",
    "construccion",
    "salud",
    "educacion",
    "comercio",
)
EMPRESAS_POR_SECTOR = 4
PRODUCTOS_POR_SECTOR = 3
PREFIJO_RUC = "DEMO-FRIO-"
NOTA_DEMO = "Datos de demostración para recomendaciones de arranque en frío."


@dataclass
class ResumenDemo:
    """Resultado legible de la siembra; nunca incluye secretos."""

    empresas_creadas: int = 0
    empresas_reutilizadas: int = 0
    pedidos_creados: int = 0
    pedidos_omitidos: int = 0
    sectores: dict[str, int] = field(default_factory=dict)
    omitidos: list[str] = field(default_factory=list)

    def lineas(self) -> list[str]:
        lineas = [
            f"Empresas demo creadas: {self.empresas_creadas} "
            f"(reutilizadas: {self.empresas_reutilizadas}).",
            f"Pedidos demo creados: {self.pedidos_creados} "
            f"(ya estaban: {self.pedidos_omitidos}).",
        ]
        for sector, cantidad in sorted(self.sectores.items()):
            lineas.append(f"  {sector}: {cantidad} pedidos.")
        for motivo in self.omitidos:
            lineas.append(f"  Omitido: {motivo}")
        return lineas


def _productos_con_stock(
    db: Session, sector: str, limite: int
) -> list[Producto]:
    return list(
        db.scalars(
            select(Producto)
            .join(Categoria, Categoria.id == Producto.categoria_id)
            .join(Inventario, Inventario.producto_id == Producto.id)
            .where(
                Categoria.sector == sector,
                Producto.estado_activo.is_(True),
                Inventario.existencias > 0,
            )
            .order_by(Producto.id)
            .limit(limite)
        ).all()
    )


def _empresa_demo(
    db: Session, sector: str, indice: int
) -> tuple[ClienteB2B, bool]:
    ruc = f"{PREFIJO_RUC}{sector.upper()}-{indice:02d}"
    empresa = db.scalar(select(ClienteB2B).where(ClienteB2B.ruc == ruc))
    if empresa is not None:
        return empresa, False
    empresa = ClienteB2B(
        nombre_empresa=f"Empresa demo {sector} {indice:02d}",
        ruc=ruc,
        email_contacto=f"demo-frio-{sector}-{indice:02d}@ejemplo.invalid",
        sucursal="Datos de demostración",
        sector=sector,
        activo=True,
        fecha_registro=datetime.now(timezone.utc),
    )
    db.add(empresa)
    db.flush()
    return empresa, True


def _pedido_existe(db: Session, empresa_id: int, clave: str) -> bool:
    return (
        db.scalar(
            select(func.count())
            .select_from(PedidoB2B)
            .where(
                PedidoB2B.cliente_id == empresa_id,
                PedidoB2B.clave_idempotencia == clave,
            )
        )
        or 0
    ) > 0


def _crear_pedido(
    db: Session,
    empresa: ClienteB2B,
    productos: list[Producto],
    clave: str,
    fecha: datetime,
) -> None:
    total = sum((Decimal(str(producto.precio_caja)) for producto in productos), Decimal("0"))
    pedido = PedidoB2B(
        cliente_id=empresa.id,
        estado=EstadoPedido.FACTURADO,
        total_estimado=total,
        notas=NOTA_DEMO,
        clave_idempotencia=clave,
        fecha_creacion=fecha,
        fecha_actualizacion=fecha,
    )
    db.add(pedido)
    db.flush()
    for orden, producto in enumerate(productos):
        db.add(
            LineaPedidoB2B(
                pedido_id=pedido.id,
                producto_id=producto.id,
                tipo_empaque=TipoEmpaque.CAJA,
                cantidad=Decimal("1.00"),
                subtotal=Decimal(str(producto.precio_caja)),
                orden=orden,
            )
        )
    db.flush()


def sembrar_demo(
    db: Session,
    *,
    sectores: Iterable[str] | None = None,
    ahora: datetime | None = None,
) -> ResumenDemo:
    """Siembra empresas y pedidos demo; no hace commit (lo hace el llamador)."""
    resumen = ResumenDemo()
    ahora = ahora or datetime.now(timezone.utc)
    if ahora.tzinfo is None:
        ahora = ahora.replace(tzinfo=timezone.utc)

    for sector_raw in sectores if sectores is not None else SECTORES_DEMO:
        sector = texto_sector(sector_raw)
        if sector is None:
            continue
        productos = _productos_con_stock(db, sector, PRODUCTOS_POR_SECTOR)
        if len(productos) < 2:
            resumen.omitidos.append(
                f"{sector}: se necesitan al menos 2 productos activos con stock."
            )
            continue

        resumen.sectores[sector] = 0
        for indice in range(1, EMPRESAS_POR_SECTOR + 1):
            empresa, creada = _empresa_demo(db, sector, indice)
            if creada:
                resumen.empresas_creadas += 1
            else:
                resumen.empresas_reutilizadas += 1

            clave = f"demo-frio-{sector}-{indice:02d}"
            if _pedido_existe(db, empresa.id, clave):
                resumen.pedidos_omitidos += 1
                continue
            fecha = ahora - timedelta(days=2 + indice)
            _crear_pedido(db, empresa, productos, clave, fecha)
            resumen.pedidos_creados += 1
            resumen.sectores[sector] += 1

    return resumen


__all__ = ["ResumenDemo", "SECTORES_DEMO", "sembrar_demo"]
