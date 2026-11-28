"""Recomendaciones de arranque en frío para empresas nuevas.

Complementa al ML existente sin reescribirlo: cuando la empresa todavía no
tiene pedidos se usa el agregado de su sector; a medida que compra, entra el
puntaje de `app.api.v1.endpoints.ml.recomendaciones`.

Reglas de privacidad y rendimiento:

- Solo se cuentan empresas distintas, nunca se devuelve qué empresa pidió qué.
- Un producto entra al ranking si lo pidieron al menos `min_empresas`
  empresas distintas (por defecto 3).
- El ranking sale de DOS consultas agregadas (por sector y global), no de
  cargar todos los pedidos en memoria.
- Solo productos activos y con existencias mayores a cero.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from math import log1p
from typing import Any, Iterable

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.catalogo import (
    ClienteB2B,
    EstadoPedido,
    LineaPedidoB2B,
    PedidoB2B,
    Producto,
)
from app.models.inventario import Inventario

ETIQUETAS_SECTOR = {
    "tecnologia": "tecnología",
    "turismo": "turismo",
    "supermercado": "supermercado",
    "alimentos": "alimentos",
    "construccion": "construcción",
    "salud": "salud",
    "educacion": "educación",
    "comercio": "comercio",
    "otros": "otros",
}


@dataclass(frozen=True)
class FilaRanking:
    """Fila agregada: nunca identifica a una empresa concreta."""

    producto_id: int
    empresas: int
    volumen: float
    sector: str | None = None

    @property
    def puntaje(self) -> float:
        # Las empresas distintas manda: el volumen solo desempata dentro
        # del mismo número de empresas (siempre aporta menos de 1).
        return self.empresas + log1p(max(self.volumen, 0.0)) / (
            1.0 + log1p(max(self.volumen, 0.0))
        )


def texto_sector(valor: Any) -> str | None:
    """Normaliza el enum de SQLAlchemy a texto para comparar y agrupar."""
    if valor is None:
        return None
    valor = valor.value if hasattr(valor, "value") else valor
    return str(valor) or None


def etiqueta_sector(sector: str | None) -> str:
    return ETIQUETAS_SECTOR.get(sector or "", sector or "sin sector")


def _peso_antiguedad(db: Session, fecha, hoy: datetime, semivida_dias: int):
    """Factor de decaimiento por antigüedad, portable entre Postgres y SQLite."""
    if db.get_bind().dialect.name == "sqlite":
        dias = func.julianday(hoy) - func.julianday(fecha)
    else:
        dias = func.extract("epoch", hoy - fecha) / 86400.0
    dias = case((dias < 0, 0.0), else_=dias)
    return func.exp(-func.ln(2) * dias / float(semivida_dias))


def _consulta_agregada(
    db: Session,
    *,
    hoy: datetime,
    min_empresas: int,
    ventana_dias: int,
    decaimiento_dias: int,
    por_sector: bool,
):
    """Una sola consulta GROUP BY; no trae pedidos ni líneas a memoria."""
    peso = _peso_antiguedad(db, PedidoB2B.fecha_creacion, hoy, decaimiento_dias)
    columnas = []
    if por_sector:
        columnas.append(ClienteB2B.sector.label("sector"))
    columnas.extend(
        (
            LineaPedidoB2B.producto_id.label("producto_id"),
            func.count(func.distinct(PedidoB2B.cliente_id)).label("empresas"),
            func.sum(LineaPedidoB2B.cantidad * peso).label("volumen"),
        )
    )
    consulta = (
        select(*columnas)
        .select_from(LineaPedidoB2B)
        .join(PedidoB2B, PedidoB2B.id == LineaPedidoB2B.pedido_id)
        .join(ClienteB2B, ClienteB2B.id == PedidoB2B.cliente_id)
        .join(Producto, Producto.id == LineaPedidoB2B.producto_id)
        .join(Inventario, Inventario.producto_id == Producto.id)
        .where(
            PedidoB2B.estado != EstadoPedido.CANCELADO.value,
            PedidoB2B.fecha_creacion >= hoy - timedelta(days=ventana_dias),
            PedidoB2B.fecha_creacion <= hoy,
            ClienteB2B.activo.is_(True),
            Producto.estado_activo.is_(True),
            Inventario.existencias > 0,
        )
        .group_by(*(columnas[:1] if por_sector else []), LineaPedidoB2B.producto_id)
    )
    filas = []
    for fila in db.execute(consulta).all():
        empresas = int(fila.empresas or 0)
        if empresas < min_empresas:
            continue
        filas.append(
            FilaRanking(
                producto_id=int(fila.producto_id),
                empresas=empresas,
                volumen=float(fila.volumen or 0.0),
                sector=texto_sector(fila.sector) if por_sector else None,
            )
        )
    return filas


def ranking_por_sector(db: Session, **parametros: Any) -> dict[str, list[FilaRanking]]:
    """Ranking agregado de todos los sectores en una sola consulta."""
    filas = _consulta_agregada(db, por_sector=True, **parametros)
    agrupado: dict[str, list[FilaRanking]] = {}
    for fila in filas:
        if fila.sector is None:
            continue
        agrupado.setdefault(fila.sector, []).append(fila)
    for items in agrupado.values():
        items.sort(key=lambda item: (-item.empresas, -item.volumen, item.producto_id))
    return agrupado


def ranking_global(db: Session, **parametros: Any) -> list[FilaRanking]:
    """Respaldo global, con el mismo mínimo de empresas distintas."""
    filas = _consulta_agregada(db, por_sector=False, **parametros)
    # Al agrupar sin sector, una empresa puede aportar el mismo producto en
    # más de una fila; el COUNT(DISTINCT cliente_id) ya evita inflarlo.
    filas.sort(key=lambda item: (-item.empresas, -item.volumen, item.producto_id))
    return filas


def total_empresas_del_sector(db: Session, sector: str | None) -> int:
    if sector is None:
        return 0
    return int(
        db.scalar(
            select(func.count())
            .select_from(ClienteB2B)
            .where(ClienteB2B.sector == sector, ClienteB2B.activo.is_(True))
        )
        or 0
    )


def pedidos_de_la_empresa(
    db: Session, empresa_id: int, *, hoy: datetime, ventana_dias: int
) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(PedidoB2B)
            .where(
                PedidoB2B.cliente_id == empresa_id,
                PedidoB2B.estado != EstadoPedido.CANCELADO.value,
                PedidoB2B.fecha_creacion >= hoy - timedelta(days=ventana_dias),
                PedidoB2B.fecha_creacion <= hoy,
            )
        )
        or 0
    )


def productos_disponibles(db: Session, ids: Iterable[int]) -> dict[int, Producto]:
    """Productos activos con stock; también se usa para el respaldo de catálogo."""
    ids = sorted({int(pid) for pid in ids if int(pid) > 0})
    if not ids:
        return {}
    productos = {
        int(producto.id): producto
        for producto in db.scalars(
            select(Producto).where(
                Producto.id.in_(ids), Producto.estado_activo.is_(True)
            )
        ).all()
    }
    existencias = {
        int(fila.producto_id): Decimal(str(fila.existencias or 0))
        for fila in db.execute(
            select(Inventario.producto_id, Inventario.existencias).where(
                Inventario.producto_id.in_(ids)
            )
        ).all()
    }
    return {
        pid: producto
        for pid, producto in productos.items()
        if existencias.get(pid, Decimal("0")) > 0
    }


def catalogo_reciente(db: Session, limite: int) -> list[Producto]:
    """Último respaldo: novedades activas con stock."""
    return list(
        db.scalars(
            select(Producto)
            .join(Inventario, Inventario.producto_id == Producto.id)
            .where(Producto.estado_activo.is_(True), Inventario.existencias > 0)
            .order_by(Producto.fecha_creacion.desc(), Producto.id.desc())
            .limit(limite)
        ).all()
    )


def _normalizar(puntajes: dict[int, float]) -> dict[int, float]:
    if not puntajes:
        return {}
    maximo = max(puntajes.values())
    if maximo <= 0:
        return {pid: 0.0 for pid in puntajes}
    return {pid: max(valor, 0.0) / maximo for pid, valor in puntajes.items()}


def _puntajes_ml(
    db: Session,
    empresa_id: int,
    sector: str | None,
    carrito: list[int],
    n: int,
) -> dict[int, float]:
    """Pide el puntaje al ML actual, sin duplicar su lógica."""
    try:
        from app.api.v1.endpoints.ml.recomendaciones import get_recomendaciones

        respuesta = get_recomendaciones(
            producto_ids=carrito,
            n=max(n * 3, 10),
            db=db,
            sector=sector,
            cliente_id=empresa_id,
        )
        items = (respuesta.get("resultado") or {}).get("recomendaciones") or []
        return {
            int(item["producto_id"]): float(item.get("puntaje") or 0.0)
            for item in items
            if str(item.get("producto_id") or "").isdigit()
        }
    except Exception:
        # El arranque en frío no depende de que haya artefacto de ML.
        return {}


def recomendar_para_empresa(
    db: Session,
    empresa_id: int,
    *,
    n: int = 5,
    producto_ids: Iterable[int] | None = None,
    min_empresas: int | None = None,
    k: int | None = None,
    decaimiento_dias: int | None = None,
    ventana_dias: int | None = None,
    hoy: datetime | None = None,
) -> dict[str, Any]:
    """Devuelve recomendaciones agregadas, legibles y sin datos de terceros."""
    min_empresas = settings.MIN_EMPRESAS if min_empresas is None else min_empresas
    k = settings.K if k is None else k
    decaimiento_dias = (
        settings.DECAIMIENTO_DIAS if decaimiento_dias is None else decaimiento_dias
    )
    ventana_dias = settings.VENTANA_DIAS if ventana_dias is None else ventana_dias
    hoy = hoy or datetime.now(timezone.utc)
    if hoy.tzinfo is None:
        hoy = hoy.replace(tzinfo=timezone.utc)

    empresa = db.get(ClienteB2B, empresa_id)
    if empresa is None:
        raise ValueError("Empresa no encontrada.")

    sector = texto_sector(empresa.sector)
    carrito = sorted({int(pid) for pid in producto_ids or [] if int(pid) > 0})
    parametros = {
        "hoy": hoy,
        "min_empresas": max(int(min_empresas), 1),
        "ventana_dias": max(int(ventana_dias), 1),
        "decaimiento_dias": max(int(decaimiento_dias), 1),
    }

    por_sector = (
        ranking_por_sector(db, **parametros).get(sector, []) if sector else []
    )
    globales = ranking_global(db, **parametros)
    n_pedidos = pedidos_de_la_empresa(
        db, empresa_id, hoy=hoy, ventana_dias=parametros["ventana_dias"]
    )
    peso_historial = n_pedidos / (n_pedidos + max(int(k), 0)) if n_pedidos else 0.0

    ml = _puntajes_ml(db, empresa_id, sector, carrito, n) if n_pedidos else {}
    puntajes_sector = {fila.producto_id: fila.puntaje for fila in por_sector}
    normal_sector = _normalizar(puntajes_sector)
    normal_ml = _normalizar(ml)

    final: dict[int, float] = {}
    for pid in set(normal_sector) | set(normal_ml):
        final[pid] = peso_historial * normal_ml.get(pid, 0.0) + (
            1 - peso_historial
        ) * normal_sector.get(pid, 0.0)

    disponibles = productos_disponibles(
        db, set(final) | {fila.producto_id for fila in globales}
    )
    final = {pid: valor for pid, valor in final.items() if pid in disponibles}

    ordenados = [pid for pid, _ in sorted(final.items(), key=lambda item: (-item[1], item[0]))]
    ordenados = [pid for pid in ordenados if pid not in carrito][:n]

    total_sector = total_empresas_del_sector(db, sector)
    por_id = {fila.producto_id: fila for fila in por_sector}
    globales_por_id = {fila.producto_id: fila for fila in globales}
    razones: dict[int, tuple[str, str]] = {}
    for pid in ordenados:
        fila = por_id.get(pid)
        if fila is not None:
            razon = (
                f"Lo piden {fila.empresas} de {max(total_sector, fila.empresas)} "
                f"empresas de {etiqueta_sector(sector)}"
            )
            origen = "sector"
        elif pid in ml:
            razon = "Basado en tus pedidos"
            origen = "historial propio"
        else:
            razon = "Muy pedido en la plataforma"
            origen = "global"
        if pid in ml and peso_historial >= 0.5:
            razon = "Basado en tus pedidos"
            origen = "historial propio"
        razones[pid] = (razon, origen)

    # Respaldo por niveles: sector -> global -> novedades del catálogo.
    if len(ordenados) < n:
        for fila in globales:
            if len(ordenados) >= n:
                break
            if fila.producto_id in carrito or fila.producto_id in ordenados:
                continue
            if fila.producto_id not in disponibles:
                continue
            ordenados.append(fila.producto_id)
            razones[fila.producto_id] = ("Muy pedido en la plataforma", "global")

    if len(ordenados) < n:
        for producto in catalogo_reciente(db, n + len(ordenados)):
            if len(ordenados) >= n:
                break
            if int(producto.id) in carrito or int(producto.id) in ordenados:
                continue
            disponibles[int(producto.id)] = producto
            ordenados.append(int(producto.id))
            razones[int(producto.id)] = (
                "Producto destacado del catálogo",
                "global",
            )

    items = []
    for pid in ordenados:
        producto = disponibles[pid]
        razon, origen = razones[pid]
        precio = float(producto.precio_caja)
        # La ficha de la interfaz reutiliza estos campos para añadir al carrito.
        ficha = {
            "id": pid,
            "nombre": producto.nombre,
            "imagen": producto.imagen,
            "sku": producto.sku,
            "marca": producto.marca,
            "presentacion": producto.presentacion,
            "precio": precio,
            "precio_caja": float(producto.precio_caja),
            "precio_media_caja": (
                float(producto.precio_media_caja)
                if producto.precio_media_caja is not None
                else None
            ),
            "precio_unidad": float(producto.precio_unidad),
            "permite_media_caja": bool(producto.permite_media_caja),
            "unidades_por_caja": int(producto.unidades_por_caja),
            "descuento_pct": float(producto.descuento_pct or 0),
            "estado_activo": True,
        }
        items.append(
            {
                "producto_id": pid,
                "producto": ficha,
                **ficha,
                "razon": razon,
                "origen": origen,
                "puntaje": round(final.get(pid, 0.0), 4),
            }
        )

    return {
        "empresa_id": int(empresa_id),
        "sector": sector,
        "titulo": "Recomendado para empezar" if n_pedidos == 0 else "Recomendado para ti",
        "es_arranque": n_pedidos == 0,
        "pedidos": n_pedidos,
        "peso_historial": round(peso_historial, 4),
        "parametros": {
            "min_empresas": parametros["min_empresas"],
            "k": max(int(k), 0),
            "decaimiento_dias": parametros["decaimiento_dias"],
            "ventana_dias": parametros["ventana_dias"],
        },
        "recomendaciones": items,
    }


__all__ = [
    "FilaRanking",
    "catalogo_reciente",
    "etiqueta_sector",
    "pedidos_de_la_empresa",
    "productos_disponibles",
    "ranking_global",
    "ranking_por_sector",
    "recomendar_para_empresa",
    "texto_sector",
]
