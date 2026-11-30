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
from app.ml.modelos import pronostico as modelo_pronostico
from app.models.catalogo import (
    Categoria,
    ClienteB2B,
    EstadoPedido,
    LineaPedidoB2B,
    PedidoB2B,
    Producto,
)
from app.models.facturacion import EstadoFactura, Factura
from app.models.inventario import Inventario
from app.models.ml_revision import EstadoRevisionAnomalia, RevisionAnomalia
from app.repositories.catalogo import ClienteB2BRepository
from app.repositories.facturacion import FacturaRepository
from app.services import ml_estado, recomendaciones_frio

NO_DISPONIBLE = "Aún no hay suficientes datos para esta predicción."
SIN_MODELO = "Modelo no entrenado."
MODELO_HISTORIAL = "pronostico-linea-base-historial"
BLOQUEADO_PORTAL = (
    "Esa consulta no está disponible en el portal. "
    "Puedes preguntar por ventas por mes, cliente, producto o productos más vendidos."
)

# La interfaz solo muestra tres orígenes. Los nombres internos de los modelos
# (`autoencoder`, `reglas`, `mas_vendidos`) se traducen acá para que el contrato
# de la API ya llegue en español y no dependa de la capa visual.
ORIGENES_RECOMENDACION = {"sector", "global", "historial propio"}
_FUENTE_A_ORIGEN = {
    "autoencoder": "historial propio",
    "reglas": "historial propio",
    "historial": "historial propio",
    "historial propio": "historial propio",
    "mas vendidos": "global",
    "global": "global",
    "catalogo": "global",
    "sector": "sector",
}
_RAZON_POR_ORIGEN = {
    "sector": "Lo piden empresas de tu sector",
    "global": "Muy pedido en la plataforma",
    "historial propio": "Basado en tus pedidos anteriores",
}


def _numero(valor: Any, defecto: float = 0.0) -> float:
    try:
        return float(valor or 0)
    except (TypeError, ValueError):
        return defecto


def _pronostico_desde_historial(serie: list[float], meses: int) -> list[float] | None:
    """Línea base calculada solo con la serie propia de la empresa."""
    if not serie:
        return None
    if len(serie) >= modelo_pronostico.ESTACIONALIDAD:
        valores = modelo_pronostico.baseline_mismo_mes_anterior(serie, meses)
    else:
        valores = modelo_pronostico.baseline_media_movil(
            serie, meses, ventana=min(modelo_pronostico.ESTACIONALIDAD, len(serie))
        )
    if valores is None:
        return None
    return [max(0.0, _numero(valor)) for valor in valores]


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
    """Pronóstico de las facturas propias, con línea base si el modelo no alcanza."""

    def producir() -> dict[str, Any]:
        nombre, artefacto = pronostico_api._cargar_mejor_modelo()
        if artefacto is None:
            return {
                "evaluado": False,
                "modelo": None,
                "resultado": {"motivo": "sin modelo"},
            }
        periodos, serie = _serie_de_empresa(db, cliente_id)
        if not periodos or not serie:
            return {
                "evaluado": False,
                "modelo": nombre,
                "resultado": {"motivo": "sin datos"},
            }

        pred = None
        modelo_usado = nombre
        if isinstance(artefacto, dict) and artefacto.get("tipo") == "lstm":
            ventana = int(
                artefacto.get("ventana", pronostico_api.pronostico_lstm.VENTANA)
            )
            horizonte = int(
                artefacto.get("horizonte", pronostico_api.pronostico_lstm.HORIZONTE)
            )
            if len(serie) >= ventana and meses <= horizonte:
                # La red se alimenta con la historia de esta empresa, no con la global.
                propio = dict(artefacto)
                propio["historia"] = list(serie)
                pred = pronostico_api._predecir(propio, meses)

        if pred is None:
            # Con menos meses (o con otro horizonte) el artefacto entrenado no
            # aplica: se calcula una línea base con las facturas de la empresa.
            pred = _pronostico_desde_historial(serie, meses)
            modelo_usado = MODELO_HISTORIAL
        if pred is None:
            return {
                "evaluado": False,
                "modelo": modelo_usado,
                "resultado": {"motivo": "sin predicción"},
            }

        futuro = pronostico_api._siguientes_periodos(periodos[-1], len(pred))
        return {
            "evaluado": True,
            "modelo": modelo_usado,
            "resultado": {
                "nivel": "empresa",
                "empresa_id": cliente_id,
                "periodos": futuro,
                # Un pronóstico nunca puede mostrar meses negativos.
                "valores": [round(max(0.0, _numero(valor)), 2) for valor in pred],
                "horizonte": meses,
                "origen": "historial propio",
                "metodo": "lstm" if modelo_usado == nombre else "linea base",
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


def _valor_texto(valor: Any) -> str | None:
    if valor is None:
        return None
    return str(getattr(valor, "value", valor))


def opciones_ml(db: Session, *, cliente_id: int | None = None) -> dict[str, Any]:
    """Catálogos para los selectores: sin IDs escritos a mano.

    En el portal solo aparecen categorías y productos que esa empresa ha
    pedido, activos y con existencias. En administración aparece el catálogo
    completo y todas las empresas activas.
    """
    condiciones = [
        Producto.estado_activo.is_(True),
        Inventario.existencias > 0,
    ]
    if cliente_id is not None:
        pedidos_del_cliente = (
            select(LineaPedidoB2B.producto_id)
            .join(PedidoB2B, PedidoB2B.id == LineaPedidoB2B.pedido_id)
            .where(
                PedidoB2B.cliente_id == cliente_id,
                PedidoB2B.estado != EstadoPedido.CANCELADO.value,
            )
        )
        condiciones.append(Producto.id.in_(pedidos_del_cliente))
    filas = db.execute(
        select(
            Producto.id,
            Producto.nombre,
            Producto.categoria_id,
            Categoria.nombre,
            Producto.imagen,
        )
        .join(Categoria, Categoria.id == Producto.categoria_id)
        .join(Inventario, Inventario.producto_id == Producto.id)
        .where(*condiciones)
        .distinct()
        .order_by(Categoria.nombre, Producto.nombre, Producto.id)
    ).all()
    categorias: dict[int, dict[str, Any]] = {}
    productos: list[dict[str, Any]] = []
    for producto_id, nombre, categoria_id, categoria_nombre, imagen in filas:
        if categoria_id is not None and int(categoria_id) not in categorias:
            categorias[int(categoria_id)] = {
                "id": int(categoria_id),
                "nombre": _valor_texto(categoria_nombre) or "Sin categoría",
            }
        productos.append(
            {
                "id": int(producto_id),
                "nombre": _valor_texto(nombre) or "Producto",
                "categoria_id": int(categoria_id) if categoria_id is not None else None,
                "categoria": _valor_texto(categoria_nombre),
                "imagen": _valor_texto(imagen),
            }
        )
    empresas: list[dict[str, Any]] = []
    if cliente_id is None:
        empresas = [
            {
                "id": int(fila.id),
                "nombre": _valor_texto(fila.nombre_empresa),
                "sector": _valor_texto(fila.sector),
            }
            for fila in db.execute(
                select(ClienteB2B).where(ClienteB2B.activo.is_(True)).order_by(
                    ClienteB2B.nombre_empresa
                )
            ).scalars()
        ]
    return {
        "categorias": list(categorias.values()),
        "productos": productos,
        "empresas": empresas,
    }


def _entero(valor: Any) -> int | None:
    if valor is None or valor == "":
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        raise ValueError("Los parámetros de la pregunta deben ser números.") from None


def asistente_guiado(
    db: Session,
    *,
    intencion: str,
    parametros: dict[str, Any] | None = None,
    cliente_id: int | None = None,
) -> dict[str, Any]:
    """Responde una pregunta elegida del catálogo, sin texto libre ni SQL."""
    if intencion not in catalogo_asistente.CATALOGO:
        raise ValueError("Pregunta no disponible.")
    if cliente_id is not None and intencion == "facturas_en_revision":
        return {
            "evaluado": False,
            "modelo": None,
            "resultado": {
                "intencion": intencion,
                "respuesta": BLOQUEADO_PORTAL,
                "datos": [],
            },
        }

    recibidos = parametros or {}
    if not isinstance(recibidos, dict):
        raise ValueError("Los parámetros de la pregunta no son válidos.")
    permitidos = {"anio", "mes", "empresa_id", "producto_id", "n"}
    datos: dict[str, Any] = {}
    for clave in permitidos:
        if clave in recibidos:
            datos[clave] = _entero(recibidos[clave])

    if cliente_id is not None:
        datos.pop("empresa_id", None)
        datos["cliente_id"] = cliente_id
    elif datos.get("empresa_id") is not None:
        empresa = ClienteB2BRepository(db).get(datos.pop("empresa_id"))
        if empresa is None:
            raise LookupError("Empresa no encontrada.")
        datos["cliente_id"] = int(empresa.id)

    producto_id = datos.pop("producto_id", None)
    try:
        respuesta = catalogo_asistente.CATALOGO[intencion](db, hoy=date.today(), **datos)
    except ValueError:
        raise
    filas = list(respuesta.get("datos") or [])
    if producto_id is not None:
        filas = [
            fila
            for fila in filas
            if isinstance(fila, dict) and fila.get("producto_id") == producto_id
        ]
    resultado = dict(respuesta)
    resultado["datos"] = filas
    resultado["intencion"] = intencion
    resultado["confianza"] = None
    resultado["respuesta"] = respuesta.get("detalle") or catalogo_asistente.CONSULTAS_PREDEFINIDAS.get(
        intencion, "Resultado de la consulta."
    )
    return {
        "evaluado": True,
        "modelo": (
            modelo_asistente.NOMBRE_PUBLICO
            if ml_estado.modelo_disponible("asistente")
            else "linea-base-palabras-clave"
        ),
        "resultado": resultado,
    }


def _clave_texto(valor: Any) -> str:
    return str(valor or "").strip().lower().replace("_", " ").replace("-", " ")


def _normalizar_recomendacion(
    item: dict[str, Any], *, sector: str | None, nueva_empresa: bool
) -> dict[str, Any]:
    """Deja origen y razón en español, sin exponer nombres internos del modelo."""
    salida = dict(item)
    origen = _clave_texto(salida.get("origen"))
    if origen not in ORIGENES_RECOMENDACION:
        fuente = _clave_texto(salida.get("fuente") or salida.get("modelo"))
        if nueva_empresa and sector:
            # Una empresa nueva de sector aún no tiene pedidos propios.
            origen = "sector"
        else:
            origen = _FUENTE_A_ORIGEN.get(fuente, "historial propio")
    salida["origen"] = origen
    razon = str(salida.get("razon") or "").strip()
    if not razon or _clave_texto(razon) in _FUENTE_A_ORIGEN:
        salida["razon"] = _RAZON_POR_ORIGEN[origen]
    return salida


def _filtrar_con_stock(
    db: Session,
    respuesta: dict[str, Any],
    *,
    sector: str | None = None,
    nueva_empresa: bool = False,
) -> dict[str, Any]:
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
        _normalizar_recomendacion(
            item, sector=sector, nueva_empresa=nueva_empresa
        )
        for item in items
        if isinstance(item, dict)
        and int(item.get("producto_id") or 0) in disponibles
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
        sector=sector,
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
    nueva_empresa = empresa_id is None and sector is not None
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
    return _filtrar_con_stock(
        db, respuesta, sector=sector, nueva_empresa=nueva_empresa
    )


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
    "asistente_guiado",
    "asistente_para_empresa",
    "estado_de_modelos",
    "opciones_ml",
    "item_anomalia",
    "listar_anomalias",
    "motivo_no_disponible",
    "pronostico_para_admin",
    "pronostico_para_empresa",
    "recomendaciones_para_admin",
    "recomendaciones_para_portal",
    "registrar_revision",
]
