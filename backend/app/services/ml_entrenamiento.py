"""Reentrenamiento de los cuatro modelos desde la base configurada.

Los artefactos siguen en `backend/ml_models/` y nunca entran a Git.
Este servicio solo orquesta las funciones de entrenamiento que ya existen:
no reescribe ningún modelo ni cambia datos contables.
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.v1.endpoints.ml import pronostico as pronostico_api
from app.api.v1.endpoints.ml import recomendaciones as recomendaciones_api
from app.db.session import get_session_local
from app.ml.asistente.frases_entrenamiento import FRASES_ROTULOADAS
from app.ml.entrenamiento import (
    entrenar_asistente,
    entrenar_recomendaciones,
)
from app.ml.evaluacion.recomendaciones import comparar, preparar_casos
from app.ml.features.recomendaciones import matriz_cliente_producto
from app.ml.modelos import anomalias as modelo_anomalias
from app.ml.modelos import asistente as modelo_asistente
from app.ml.modelos import pronostico as modelo_pronostico
from app.ml.modelos import pronostico_lstm as modelo_lstm
from app.ml.modelos import recomendaciones as modelo_recomendaciones
from app.models.catalogo import PedidoB2B
from app.models.facturacion import Factura
from app.services import ml_estado

MODELOS = ("anomalias", "pronostico", "recomendaciones", "asistente")
_CANDADO = threading.RLock()
_TRABAJOS: dict[str, dict[str, Any]] = {}


def _marcar(job_id: str, clave: str, estado: str, detalle: str) -> None:
    with _CANDADO:
        trabajo = _TRABAJOS.get(job_id)
        if trabajo is None:
            return
        for paso in trabajo["pasos"]:
            if paso["clave"] == clave:
                paso["estado"] = estado
                paso["detalle"] = detalle
                break
        if all(paso["estado"] == "completado" for paso in trabajo["pasos"]):
            trabajo["estado"] = "completado"
            trabajo["finalizado_en"] = datetime.now(timezone.utc).isoformat(
                timespec="seconds"
            )
        elif any(paso["estado"] == "error" for paso in trabajo["pasos"]):
            trabajo["estado"] = "error"
            trabajo["finalizado_en"] = datetime.now(timezone.utc).isoformat(
                timespec="seconds"
            )


def _entrenar_anomalias(db: Session) -> dict[str, Any]:
    filas = db.scalars(
        select(Factura)
        .options(selectinload(Factura.lineas))
        .order_by(Factura.fecha, Factura.id)
    ).all()
    rasgos = modelo_anomalias.marcar_series_repetidas(
        [modelo_anomalias.desde_factura(factura) for factura in filas]
    )
    datos = modelo_anomalias.entrenar(rasgos)
    if datos is None:
        raise RuntimeError("No hay facturas suficientes para entrenar anomalías.")
    ruta = modelo_anomalias.guardar(datos)
    metricas = {
        "facturas": datos["n"],
        "umbral": modelo_anomalias.UMBRAL_REVISION,
    }
    ml_estado.registrar_entrenamiento(
        "anomalias", metricas=metricas, detalles={"ruta": str(ruta)}
    )
    return metricas


def _entrenar_pronostico(db: Session) -> dict[str, Any]:
    periodos, serie = pronostico_api._serie_desde_db(db, None)
    if len(serie) < 14:
        raise RuntimeError("La serie mensual es demasiado corta para el pronóstico.")
    train, prueba = serie[:-6], serie[-6:]
    temporal = modelo_pronostico.entrenar_modelo(train, horizonte=6)
    metricas = modelo_pronostico.metricas(
        prueba, modelo_pronostico.predecir(temporal, horizonte=6)
    ) or {}
    modelo_completo = modelo_pronostico.entrenar_modelo(serie, horizonte=6)
    ruta_clasico = modelo_pronostico.guardar_modelo(
        modelo_completo, modelo_pronostico.MODELOS_DIR
    )
    try:
        lstm = modelo_lstm.entrenar_lstm(serie, horizonte=modelo_lstm.HORIZONTE)
        ruta_lstm = modelo_lstm.guardar_modelo(lstm, modelo_lstm.MODELOS_DIR)
        detalle_lstm = str(ruta_lstm)
    except Exception as error:  # el clásico sigue disponible sin torch
        detalle_lstm = f"LSTM no disponible: {type(error).__name__}"
    ml_estado.registrar_entrenamiento(
        "pronostico",
        metricas={
            "mae": metricas.get("mae") or 0,
            "rmse": metricas.get("rmse") or 0,
            "smape": metricas.get("smape") or 0,
        },
        detalles={
            "meses": len(serie),
            "clasico": str(ruta_clasico),
            "lstm": detalle_lstm,
        },
    )
    return {"meses": len(serie), **metricas}


def _entrenar_recomendaciones(db: Session) -> dict[str, Any]:
    facturas = db.scalars(
        select(Factura)
        .options(selectinload(Factura.lineas))
        .order_by(Factura.id)
    ).all()
    pedidos = db.scalars(
        select(PedidoB2B)
        .options(selectinload(PedidoB2B.lineas))
        .order_by(PedidoB2B.id)
    ).all()
    cestas = recomendaciones_api.cestas_desde_dataset(
        {
            "facturas": [recomendaciones_api._factura_dict(f) for f in facturas],
            "pedidos": [recomendaciones_api._pedido_dict(p) for p in pedidos],
        }
    )
    matriz = matriz_cliente_producto(cestas, valor="presencia")
    if matriz.empty:
        raise RuntimeError("No hay cestas suficientes para entrenar recomendaciones.")
    artefacto = modelo_recomendaciones.entrenar_autoencoder(matriz)
    ruta = modelo_recomendaciones.guardar_modelo(
        artefacto, modelo_recomendaciones.MODELOS_DIR
    )
    casos = entrenar_recomendaciones.casos_desde_cestas(cestas)
    evaluados = preparar_casos(casos)
    comparacion = comparar(
        entrenar_recomendaciones._recomendador_modelo(artefacto),
        entrenar_recomendaciones._recomendador_linea_base(cestas),
        evaluados,
        k=5,
    )
    metricas = {
        "clientes": int(matriz.shape[0]),
        "productos": int(matriz.shape[1]),
        "cestas": int(comparacion.get("casos") or 0),
        "hit_rate": comparacion.get("hit_rate") or 0,
        "precision_at_k": comparacion.get("precision_at_k") or 0,
    }
    ml_estado.registrar_entrenamiento(
        "recomendaciones", metricas=metricas, detalles={"ruta": str(ruta)}
    )
    return metricas


def _entrenar_asistente(db: Session) -> dict[str, Any]:
    ruta = entrenar_asistente.entrenar_asistente()
    metricas = {"frases": len(FRASES_ROTULOADAS)}
    ml_estado.registrar_entrenamiento(
        "asistente",
        metricas=metricas,
        detalles={
            "ruta": str(ruta),
            "modelo": modelo_asistente.NOMBRE_PUBLICO,
        },
    )
    return metricas


ENTRENADORES = {
    "anomalias": _entrenar_anomalias,
    "pronostico": _entrenar_pronostico,
    "recomendaciones": _entrenar_recomendaciones,
    "asistente": _entrenar_asistente,
}


def entrenar_modelo(clave: str) -> dict[str, Any]:
    """Entrena un modelo con su propia sesión de solo lectura."""
    if clave not in ENTRENADORES:
        raise ValueError(f"Modelo desconocido: {clave}")
    db = get_session_local()()
    try:
        return ENTRENADORES[clave](db)
    finally:
        db.close()


def entrenar_todos(modelos: list[str] | None = None) -> dict[str, Any]:
    """Entrena en orden; se usa desde el script y desde el job en segundo plano."""
    claves = validar_modelos(modelos)
    salida: dict[str, Any] = {}
    for clave in claves:
        salida[clave] = entrenar_modelo(clave)
    ml_estado.invalidar_cache()
    return salida


def validar_modelos(modelos: list[str] | None) -> list[str]:
    if not modelos:
        return list(MODELOS)
    desconocidos = [clave for clave in modelos if clave not in MODELOS]
    if desconocidos:
        raise ValueError(
            "Modelos desconocidos: " + ", ".join(sorted(desconocidos))
        )
    return [clave for clave in MODELOS if clave in modelos]


def estado(job_id: str) -> dict[str, Any]:
    with _CANDADO:
        trabajo = _TRABAJOS.get(job_id)
        if trabajo is None:
            raise LookupError("Trabajo de reentrenamiento no encontrado.")
        salida: dict[str, Any] = {}
        for clave, valor in trabajo.items():
            if isinstance(valor, dict):
                salida[clave] = dict(valor)
            elif isinstance(valor, list):
                salida[clave] = [dict(paso) for paso in valor]
            else:
                salida[clave] = valor
        return salida


def ejecutar(job_id: str, claves: list[str]) -> None:
    for clave in claves:
        _marcar(job_id, clave, "en_curso", "Entrenando desde la base configurada…")
        try:
            resultado = entrenar_modelo(clave)
            detalle = ", ".join(
                f"{nombre}: {valor}"
                for nombre, valor in sorted(resultado.items())
                if isinstance(valor, (int, float))
            )[:300]
            _marcar(job_id, clave, "completado", detalle or "Listo")
        except Exception as error:
            _marcar(job_id, clave, "error", f"{type(error).__name__}: {error}"[:300])
    ml_estado.invalidar_cache()


def iniciar(
    modelos: list[str] | None = None,
    *,
    background: Any = None,
) -> dict[str, Any]:
    claves = validar_modelos(modelos)
    job_id = uuid.uuid4().hex[:12]
    trabajo = {
        "job_id": job_id,
        "estado": "en_curso",
        "iniciado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pasos": [
            {"clave": clave, "estado": "pendiente", "detalle": "En cola"}
            for clave in claves
        ],
    }
    with _CANDADO:
        _TRABAJOS[job_id] = trabajo
    if background is not None:
        background.add_task(ejecutar, job_id, claves)
    else:
        threading.Thread(
            target=ejecutar, args=(job_id, claves), daemon=True
        ).start()
    return estado(job_id)


__all__ = ["MODELOS", "ejecutar", "entrenar_todos", "estado", "iniciar", "validar_modelos"]
