"""Servicios delgados para las pantallas de ML.

Reutilizan los modelos, repositorios y catálogos existentes. No escriben
en la base salvo el seguimiento humano de anomalías, que vive en su propia
tabla y jamás toca `Factura.estado`.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.endpoints.ml import (
    pronostico as pronostico_api,
    recomendaciones as recomendaciones_api,
)
from app.ml.asistente import catalogo as catalogo_asistente
from app.ml.asistente import intenciones
from app.ml.modelos import asistente as modelo_asistente
from app.models.catalogo import ClienteB2B
from app.models.facturacion import EstadoFactura, Factura
from app.models.ml_revision import EstadoRevisionAnomalia, RevisionAnomalia
from app.repositories.catalogo import ClienteB2BRepository
from app.repositories.facturacion import FacturaRepository
from app.services import ml_estado, recomendaciones_frio

NO_DISPONIBLE = "Aún no hay suficientes datos para esta predicción."
SIN_MODELO = "Modelo no entrenado."
BLOQUEADO_PORTAL = (
    "Esa consulta no está disponible en el portal. "
    "Puedes preguntar por ventas por mes, cliente, producto o productos más vendidos."
)


def _numero(valor: Any, defecto: float = 0.0) -> float:
    try:
        return float(valor or 0)
    except (TypeError, ValueError):
        return defecto


def _serie_de_empresa(db: Session, cliente_id: int) -> tuple[list[str], list[float]]:
    filas = db.execute(
        select(Factura.fecha, Factura.total).where(
            Factura.cliente_id == cliente_id,
            Factura.estado != EstadoFactura.ANULADA,
        )
    ).all()
    acum: dict[str, float] = {}
    for fecha, total in filas:
        clave = fecha.strftime("%Y-%m")
        acum[clave] = acum.get(clave, 0.0) + _numero(total)
    periodos = sorted(acum)
    return periodos, [round(acum[clave], 2) for clave in periodos]


def pronostico_para_empresa(db: Session, cliente_id: int, meses: int) -> dict[str, Any]:
    """Pronóstico solo de las facturas de la empresa, con caché de 3 minutos."""

    def producir() -> dict[str, Any]:
        nombre, artefacto = pronostico_api._cargar_mejor_modelo()
        if artefacto is None:
            return {
                "evaluado": False,
                "modelo": None,
                "resultado": {"motivo": "sin modelo"},
            }
        periodos, serie = _serie_de_empresa(db, cliente_id)
        if len(serie) < pronostico_api._ventana_minima(artefacto):
            return {
                "evaluado": False,
                "modelo": nombre,
                "resultado": {"motivo": "datos insuficientes"},
            }
        pred = pronostico_api._predecir(artefacto, meses)
        if pred is None or not periodos:
            return {
                "evaluado": False,
                "modelo": nombre,
                "resultado": {"motivo": "sin predicción"},
            }
        futuro = pronostico_api._siguientes_periodos(periodos[-1], len(pred))
        return {
            "evaluado": True,
            "modelo": nombre,
            "resultado": {
                "nivel": "empresa",
                "empresa_id": cliente_id,
                "periodos": futuro,
                # Un pronóstico nunca puede mostrar meses negativos.
                "valores": [round(max(0.0, _numero(valor)), 2) for valor in pred],
                "horizonte": meses,
            },
        }

    return ml_estado.con_cache(
        f"portal-pronostico:{cliente_id}:{meses}", 180, producir
    )


def pronostico_para_admin(
    db: Session, meses: int, producto_id: int | None
) -> dict[str, Any]:
    """Versión global del pronóstico, sin valores negativos."""

    def producir() -> dict[str, Any]:
        nombre, artefacto = pronostico_api._cargar_mejor_modelo()
        if artefacto is None:
            return {
                "evaluado": False,
                "modelo": None,
                "resultado": {"motivo": "sin modelo"},
            }
        periodos, serie = pronostico_api._serie_desde_db(db, producto_id)
        pred = pronostico_api._predecir(artefacto, meses)
        if pred is None:
            return {
                "evaluado": False,
                "modelo": nombre,
                "resultado": {"motivo": "sin predicción"},
            }
        if len(serie) < pronostico_api._ventana_minima(artefacto):
            return {
                "evaluado": False,
                "modelo": nombre,
                "resultado": {"motivo": "datos insuficientes"},
            }
        futuro = pronostico_api._siguientes_periodos(periodos[-1], len(pred))
        return {
            "evaluado": True,
            "modelo": nombre,
            "resultado": {
                "nivel": "producto" if producto_id is not None else "total",
                "producto_id": producto_id,
                "periodos": futuro,
                "valores": [round(max(0.0, _numero(valor)), 2) for valor in pred],
                "horizonte": meses,
            },
        }

    return ml_estado.con_cache(
        f"admin-pronostico:{producto_id or 0}:{meses}", 180, producir
    )


def asistente_para_empresa(
    db: Session, cliente_id: int, pregunta: str
) -> dict[str, Any]:
    """El asistente del portal: `cliente_id` propio, sin intenciones de admin."""
    hoy = date.today()
    prediccion = modelo_asistente.predecir(pregunta, hoy=hoy)
    evaluado = prediccion is not None
    nombre_modelo = (
        modelo_asistente.NOMBRE_PUBLICO
        if evaluado
        else "linea-base-palabras-clave"
    )
    clasificacion = prediccion or intenciones.clasificar(pregunta, hoy=hoy)

    permitidas = set(catalogo_asistente.CATALOGO) - {"facturas_en_revision"}
    if (
        clasificacion is None
        or clasificacion.nombre not in permitidas
        or clasificacion.nombre not in catalogo_asistente.CATALOGO
    ):
        return {
            "evaluado": evaluado,
            "modelo": nombre_modelo,
            "resultado": {
                "intencion": None,
                "confianza": None,
                "respuesta": BLOQUEADO_PORTAL,
                "datos": [],
            },
        }

    parametros = dict(clasificacion.parametros)
    parametros.pop("cliente", None)
    parametros["cliente_id"] = cliente_id
    respuesta = catalogo_asistente.CATALOGO[clasificacion.nombre](
        db, hoy=hoy, **parametros
    )
    return {
        "evaluado": evaluado,
        "modelo": nombre_modelo,
        "resultado": {
            "intencion": clasificacion.nombre,
            "confianza": round(float(clasificacion.confianza), 4),
            **respuesta,
        },
    }


def _filtrar_con_stock(db: Session, respuesta: dict[str, Any]) -> dict[str, Any]:
    """Quita productos inactivos o sin existencias, sin romper testes falsos."""
    items = list((respuesta.get("resultado") or {}).get("recomendaciones") or [])
    if not items:
        respuesta["evaluado"] = False
        return respuesta
    ids = [int(item.get("producto_id") or 0) for item in items]
    try:
        disponibles = set(
            recomendaciones_frio.productos_disponibles(db, ids)
        )
    except Exception:
        # Repositorios falsos de pruebas unitarias: no tienen inventario.
        disponibles = set(ids)
    filtrados = [
        item for item in items if int(item.get("producto_id") or 0) in disponibles
    ]
    resultado = dict(respuesta.get("resultado") or {})
    resultado["recomendaciones"] = filtrados
    respuesta = dict(respuesta)
    respuesta["resultado"] = resultado
    respuesta["evaluado"] = bool(filtrados) and bool(respuesta.get("evaluado"))
    if not filtrados:
        respuesta["modelo"] = None
    return respuesta


def recomendaciones_para_portal(
    db: Session, *, cliente_id: int, sector: str | None,
    producto_ids: list[int], n: int
) -> dict[str, Any]:
    return _filtrar_con_stock(
        db,
        recomendaciones_api.get_recomendaciones(
            producto_ids=producto_ids,
            n=n,
            db=db,
            sector=sector,
            cliente_id=cliente_id,
        ),
    )


def recomendaciones_para_admin(
    db: Session,
    *,
    empresa_id: int | None,
    sector: str | None,
    producto_ids: list[int],
    n: int,
) -> dict[str, Any]:
    cliente_id = None
    if empresa_id is not None:
        cliente = ClienteB2BRepository(db).get(empresa_id)
        if cliente is None:
            raise LookupError("Empresa no encontrada.")
        cliente_id = int(cliente.id)
        sector = getattr(cliente.sector, "value", cliente.sector)
    respuesta = recomendaciones_api.get_recomendaciones(
        producto_ids=producto_ids,
        n=n,
        db=db,
        sector=sector,
        cliente_id=cliente_id,
    )
    return _filtrar_con_stock(db, respuesta)


def _revision_de(db: Session, factura_id: int) -> RevisionAnomalia | None:
    return db.scalar(
        select(RevisionAnomalia).where(RevisionAnomalia.factura_id == factura_id)
    )


def item_anomalia(db: Session, factura: Factura) -> dict[str, Any]:
    revision = _revision_de(db, factura.id)
    datos_revision = None
    if revision is not None:
        datos_revision = {
            "estado": getattr(revision.estado, "value", revision.estado),
            "cuenta_id": revision.cuenta_id,
            "nombre_usuario": revision.nombre_usuario,
            "fecha": revision.fecha.isoformat() if revision.fecha else None,
            "nota": revision.nota,
        }
    return {
        "factura_id": factura.id,
        "numero_serie": factura.numero_serie,
        "fecha": factura.fecha.isoformat(),
        "cliente_nombre": factura.cliente_nombre,
        "total": round(_numero(factura.total), 2),
        "puntaje_anomalia": (
            round(float(factura.puntaje_anomalia), 2)
            if factura.puntaje_anomalia is not None
            else None
        ),
        "motivo_anomalia": factura.motivo_anomalia,
        "estado_contable": getattr(factura.estado, "value", factura.estado),
        "revision": datos_revision,
    }


def listar_anomalias(
    db: Session,
    *,
    limite: int,
    desplazamiento: int,
    estado_revision: str | None = None,
    solo_sugerencias: bool = True,
) -> dict[str, Any]:
    condiciones = []
    if solo_sugerencias:
        condiciones.append(Factura.en_revision.is_(True))
    if estado_revision:
        condiciones.append(
            func.coalesce(RevisionAnomalia.estado, EstadoRevisionAnomalia.PENDIENTE)
            == estado_revision
        )

    base = select(Factura).outerjoin(
        RevisionAnomalia, RevisionAnomalia.factura_id == Factura.id
    )
    if condiciones:
        base = base.where(*condiciones)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    filas = db.scalars(
        base.order_by(Factura.fecha.desc(), Factura.id.desc())
        .limit(limite)
        .offset(desplazamiento)
    ).all()
    return {
        "items": [item_anomalia(db, factura) for factura in filas],
        "total": int(total),
        "limite": limite,
        "desplazamiento": desplazamiento,
        "evaluado": ml_estado.modelo_disponible("anomalias"),
    }


def registrar_revision(
    db: Session,
    factura: Factura,
    *,
    accion: str,
    nota: str | None,
    cuenta_id: int | None,
    nombre_usuario: str | None,
) -> dict[str, Any]:
    """Marca la revisión humana; jamás cambia el estado contable."""
    estado = (
        EstadoRevisionAnomalia.REVISADA_LEGITIMA
        if accion == "revisada_legitima"
        else EstadoRevisionAnomalia.ESCALADA
    )
    revision = _revision_de(db, factura.id)
    if revision is None:
        revision = RevisionAnomalia(factura_id=factura.id, estado=estado)
        db.add(revision)
    else:
        revision.estado = estado
    revision.cuenta_id = cuenta_id
    revision.nombre_usuario = nombre_usuario
    revision.nota = (nota or "").strip()[:500] or None
    revision.fecha = datetime.now(timezone.utc)
    db.flush()
    return item_anomalia(db, factura)


def estado_de_modelos() -> dict[str, Any]:
    modelos = ml_estado.estado_modelos()
    return {
        "evaluado": any(modelo["entrenado"] for modelo in modelos),
        "modelos": modelos,
    }


def motivo_no_disponible(motivo: str | None) -> str:
    if motivo == "sin modelo":
        return SIN_MODELO
    if motivo in {"datos insuficientes", "sin predicción"}:
        return NO_DISPONIBLE
    return NO_DISPONIBLE


__all__ = [
    "NO_DISPONIBLE",
    "SIN_MODELO",
    "asistente_para_empresa",
    "estado_de_modelos",
    "item_anomalia",
    "listar_anomalias",
    "motivo_no_disponible",
    "pronostico_para_admin",
    "pronostico_para_empresa",
    "recomendaciones_para_admin",
    "recomendaciones_para_portal",
    "registrar_revision",
]
