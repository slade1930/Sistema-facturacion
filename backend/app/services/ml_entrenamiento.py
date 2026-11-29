"""Reentrenamiento de los cuatro modelos desde la base configurada.

Los artefactos siguen en `backend/ml_models/` y nunca entran a Git.
Este servicio solo orquesta las funciones de entrenamiento que ya existen:
no reescribe ningún modelo ni cambia datos contables. El progreso se guarda
en `ml_jobs` para que se pueda consultar desde la interfaz y tras recargar.
"""

from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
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
from app.models.ml_job import TrabajoML
from app.services import ml_estado

logger = logging.getLogger(__name__)

MODELOS = ("anomalias", "pronostico", "recomendaciones", "asistente")
ESTADOS_ACTIVOS = ("pendiente", "en curso")
ESTADOS_TERMINALES = (
    "completado",
    "completado con respaldo",
    "completado con avisos",
    "omitido",
    "error",
)
SEGUNDOS_AVISO = 300
ARCHIVOS_POR_MODELO = {
    "anomalias": ("anomalias.pkl",),
    "pronostico": ("pronostico_clasico.joblib", "pronostico_lstm.pt"),
    "recomendaciones": ("recomendaciones.pt",),
    "asistente": ("asistente.pt",),
}

_CANDADO = threading.RLock()
_CONTEXTO = threading.local()
_TRABAJOS: dict[str, dict[str, Any]] = {}
_CANCELADOS: set[str] = set()


class CanceladoEntrenamiento(Exception):
    """El usuario pidió cancelar el trabajo antes de guardar el modelo."""


def progreso_actual() -> "ProgresoPaso | None":
    """Progreso del modelo que se está entrenando en este hilo."""
    return getattr(_CONTEXTO, "progreso", None)


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _json(valor: Any) -> str:
    return json.dumps(valor, ensure_ascii=False, default=str)


def _desde_json(valor: str | None, defecto: Any) -> Any:
    try:
        return json.loads(valor) if valor else defecto
    except (TypeError, ValueError):
        return defecto


def _fila_a_trabajo(fila: TrabajoML) -> dict[str, Any]:
    return {
        "job_id": fila.job_id,
        "estado": fila.estado,
        "modelos": _desde_json(fila.modelos, []),
        "pasos": _desde_json(fila.pasos, []),
        "progreso": int(fila.progreso or 0),
        "etapa": fila.etapa,
        "detalle": fila.detalle,
        "resultado": _desde_json(fila.resultado, None),
        "error": fila.error,
        "cancelado": bool(fila.cancelado),
        "aviso_bloqueo": bool(fila.aviso_bloqueo),
        "iniciado_en": fila.iniciado_en.isoformat() if fila.iniciado_en else None,
        "actualizado_en": fila.actualizado_en.isoformat() if fila.actualizado_en else None,
        "finalizado_en": fila.finalizado_en.isoformat() if fila.finalizado_en else None,
    }


def _leer_fila(job_id: str) -> TrabajoML | None:
    db = get_session_local()()
    try:
        return db.get(TrabajoML, job_id)
    except Exception as error:  # la tabla puede faltar en despliegues atrasados
        logger.warning("No se pudo leer el trabajo %s: %s", job_id, type(error).__name__)
        return None
    finally:
        db.close()


def _sincronizar(job_id: str) -> None:
    """Copia el estado en memoria a la tabla de trabajos."""
    with _CANDADO:
        trabajo = _TRABAJOS.get(job_id)
        if trabajo is None:
            return
        valores = {
            "estado": trabajo["estado"],
            "modelos": _json(trabajo.get("modelos") or []),
            "pasos": _json(trabajo.get("pasos") or []),
            "progreso": int(trabajo.get("progreso") or 0),
            "etapa": trabajo.get("etapa") or "En cola",
            "detalle": trabajo.get("detalle"),
            "resultado": _json(trabajo["resultado"]) if trabajo.get("resultado") else None,
            "error": trabajo.get("error"),
            "cancelado": bool(trabajo.get("cancelado")),
            "aviso_bloqueo": bool(trabajo.get("aviso_bloqueo")),
            "actualizado_en": datetime.now(timezone.utc),
        }
        if trabajo.get("finalizado_en"):
            valores["finalizado_en"] = datetime.fromisoformat(trabajo["finalizado_en"])
    db = get_session_local()()
    try:
        fila = db.get(TrabajoML, job_id)
        if fila is None:
            db.add(TrabajoML(job_id=job_id, **valores))
        else:
            for clave, valor in valores.items():
                setattr(fila, clave, valor)
        db.commit()
    except Exception as error:
        db.rollback()
        logger.warning("No se pudo guardar el progreso %s: %s", job_id, type(error).__name__)
    finally:
        db.close()


class ProgresoPaso:
    """Publica etapas y épocas reales dentro del rango asignado al modelo."""

    def __init__(self, job_id: str, clave: str, inicio: int, fin: int) -> None:
        self.job_id = job_id
        self.clave = clave
        self.inicio = inicio
        self.fin = fin
        self._ultimo = -1
        self.etapa = "Preparando datos"
        self.detalle = "Preparando datos…"

    def fase(self, etapa: str, detalle: str, fraccion: float) -> None:
        if self.job_id in _CANCELADOS:
            raise CanceladoEntrenamiento("Cancelado por el usuario.")
        self.etapa = etapa
        self.detalle = detalle
        porcentaje = int(
            round(self.inicio + (self.fin - self.inicio) * min(max(fraccion, 0.0), 1.0))
        )
        with _CANDADO:
            trabajo = _TRABAJOS.get(self.job_id)
            if trabajo is None:
                return
            paso = next(
                (item for item in trabajo["pasos"] if item["clave"] == self.clave), None
            )
            if paso is None:
                return
            paso["detalle"] = detalle[:300]
            paso["progreso"] = max(paso.get("progreso") or 0, porcentaje)
            trabajo["progreso"] = max(
                int(trabajo.get("progreso") or 0),
                min(100, int(round(sum(p["progreso"] for p in trabajo["pasos"]) / len(trabajo["pasos"])))),
            )
            trabajo["etapa"] = f"{self.clave}: {etapa}"[:120]
            trabajo["detalle"] = detalle[:300]
            cambio = porcentaje != self._ultimo
            self._ultimo = porcentaje
        if cambio or fraccion >= 1.0:
            _sincronizar(self.job_id)

    def epoca(
        self,
        epoca: int,
        total: int,
        perdida: float | None = None,
        *,
        desde: float = 0.45,
        hasta: float = 0.85,
    ) -> None:
        fraccion = desde + (hasta - desde) * (int(epoca) / max(int(total), 1))
        detalle = f"Época {int(epoca)} de {int(total)}"
        if perdida is not None:
            detalle += f" · pérdida {float(perdida):.4f}"
        with _CANDADO:
            trabajo = _TRABAJOS.get(self.job_id)
            if trabajo is not None:
                paso = next(
                    (item for item in trabajo["pasos"] if item["clave"] == self.clave),
                    None,
                )
                if paso is not None:
                    paso["epoca"] = int(epoca)
                    paso["total_epocas"] = int(total)
                    paso["perdida"] = round(float(perdida), 6) if perdida is not None else None
        self.fase("Entrenando", detalle, fraccion)


def _marcar(
    job_id: str,
    clave: str,
    estado: str,
    detalle: str,
    *,
    progreso: int | None = None,
) -> None:
    with _CANDADO:
        trabajo = _TRABAJOS.get(job_id)
        if trabajo is None:
            return
        for paso in trabajo["pasos"]:
            if paso["clave"] == clave:
                paso["estado"] = estado
                paso["detalle"] = detalle[:300]
                paso["progreso"] = (
                    100 if estado in ESTADOS_TERMINALES else (progreso or paso.get("progreso") or 0)
                )
                break
        trabajo["progreso"] = int(
            round(sum(p["progreso"] for p in trabajo["pasos"]) / len(trabajo["pasos"]))
        )
        estados = [paso["estado"] for paso in trabajo["pasos"]]
        if any(estado == "error" for estado in estados):
            trabajo["estado"] = "error"
        elif any(estado == "omitido" for estado in estados):
            trabajo["estado"] = "completado con avisos"
        elif any(estado in ESTADOS_ACTIVOS for estado in estados):
            trabajo["estado"] = "en curso"
        else:
            trabajo["estado"] = (
                "completado con respaldo"
                if "completado con respaldo" in estados
                else "completado"
            )
        trabajo["detalle"] = detalle[:300]
        trabajo["etapa"] = f"{clave}: {estado}"[:120]
        if all(estado in ESTADOS_TERMINALES for estado in estados):
            trabajo["progreso"] = 100
            trabajo["finalizado_en"] = _ahora()
        elif trabajo["estado"] != "en curso":
            trabajo["estado"] = "en curso"
    _sincronizar(job_id)


def _respaldar(clave: str, job_id: str) -> list[tuple[Path, Path]]:
    """Copia los artefactos actuales antes de sobrescribirlos."""
    respaldos = []
    for nombre in ARCHIVOS_POR_MODELO.get(clave, ()):
        original = ml_estado.ARCHIVO_METADATOS.parent / nombre
        if original.is_file():
            copia = original.with_name(f"{nombre}.bak-{job_id}")
            try:
                copia.write_bytes(original.read_bytes())
                respaldos.append((copia, original))
            except OSError as error:
                logger.warning("No se pudo respaldar %s: %s", nombre, type(error).__name__)
    return respaldos


def _restaurar(respaldos: list[tuple[Path, Path]]) -> None:
    for copia, original in respaldos:
        try:
            original.write_bytes(copia.read_bytes())
        except OSError as error:
            logger.warning("No se pudo restaurar %s: %s", original.name, type(error).__name__)


def _limpiar_respaldos(respaldos: list[tuple[Path, Path]]) -> None:
    for copia, _ in respaldos:
        try:
            copia.unlink()
        except OSError:
            pass


def _entrenar_anomalias(db: Session) -> dict[str, Any]:
    progreso = progreso_actual()
    if progreso:
        progreso.fase("Leyendo facturas", "Reuniendo el histórico de facturas", 0.1)
    filas = db.scalars(
        select(Factura)
        .options(selectinload(Factura.lineas))
        .order_by(Factura.fecha, Factura.id)
    ).all()
    if progreso:
        progreso.fase("Extrayendo rasgos", f"{len(filas)} facturas leídas", 0.4)
    rasgos = modelo_anomalias.marcar_series_repetidas(
        [modelo_anomalias.desde_factura(factura) for factura in filas]
    )
    if progreso:
        progreso.fase("Isolation Forest", "Ajustando el modelo con los rasgos", 0.7)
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
    if progreso:
        progreso.fase("Guardando", "Modelo actualizado", 1.0)
    return {"estado": "completado", "detalle": f"{datos['n']} facturas", **metricas}


def _entrenar_pronostico(db: Session) -> dict[str, Any]:
    """Usa la MISMA serie del pronóstico en vivo; serie corta nunca es error."""
    progreso = progreso_actual()
    if progreso:
        progreso.fase("Leyendo serie", "Usando la serie del pronóstico en vivo", 0.05)
    periodos, serie = pronostico_api._serie_desde_db(db, None)
    meses = len(serie)
    if meses < 14:
        detalle = (
            f"Serie de {meses} meses: se necesitan al menos 14. "
            "Se conserva el modelo anterior."
        )
        return {"estado": "omitido", "detalle": detalle, "meses": meses}
    if progreso:
        progreso.fase("Validando", f"{meses} meses disponibles", 0.15)

    metricas: dict[str, Any] = {}
    estado = "completado"
    if meses >= 20:
        train, prueba = serie[:-6], serie[-6:]
        temporal = modelo_pronostico.entrenar_modelo(train, horizonte=6)
        metricas = modelo_pronostico.metricas(
            prueba, modelo_pronostico.predecir(temporal, horizonte=6)
        ) or {}
        validacion = f"validación temporal con {len(prueba)} meses"
    else:
        # No hay suficientes meses para holdout: se entrena con la serie
        # completa y se reporta el respaldo, sin fingir métricas.
        estado = "completado con respaldo"
        validacion = "sin validación temporal, serie completa"

    if progreso:
        progreso.fase("Modelo clásico", f"SARIMAX/Holt-Winters · {validacion}", 0.35)
    modelo_completo = modelo_pronostico.entrenar_modelo(serie, horizonte=6)
    ruta_clasico = modelo_pronostico.guardar_modelo(
        modelo_completo, modelo_pronostico.MODELOS_DIR
    )

    if meses >= modelo_lstm.MINIMO_SERIE:
        if progreso:
            progreso.fase("LSTM", "Entrenando la red en CPU", 0.45)
        try:
            lstm = modelo_lstm.entrenar_lstm(
                serie,
                horizonte=modelo_lstm.HORIZONTE,
                callback=progreso.epoca if progreso else None,
            )
            ruta_lstm = modelo_lstm.guardar_modelo(lstm, modelo_lstm.MODELOS_DIR)
            detalle_lstm = "LSTM actualizada"
        except CanceladoEntrenamiento:
            raise
        except Exception as error:  # el clásico sigue disponible sin torch
            detalle_lstm = f"LSTM no disponible: {type(error).__name__}"
    else:
        detalle_lstm = "LSTM omitida por serie corta"

    ml_estado.registrar_entrenamiento(
        "pronostico",
        metricas={
            "mae": metricas.get("mae") or 0,
            "rmse": metricas.get("rmse") or 0,
            "smape": metricas.get("smape") or 0,
        },
        detalles={
            "meses": meses,
            "clasico": str(ruta_clasico),
            "lstm": detalle_lstm,
            "validacion": validacion,
        },
    )
    if progreso:
        progreso.fase("Guardando", "Modelo actualizado", 1.0)
    detalle = f"Serie de {meses} meses; {validacion}; {detalle_lstm}."
    return {"estado": estado, "detalle": detalle, "meses": meses, **metricas}


def _entrenar_recomendaciones(db: Session) -> dict[str, Any]:
    progreso = progreso_actual()
    if progreso:
        progreso.fase("Leyendo cestas", "Reuniendo facturas y pedidos", 0.1)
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
    if progreso:
        progreso.fase("Preparando matriz", "Construyendo cliente × producto", 0.3)
    cestas = recomendaciones_api.cestas_desde_dataset(
        {
            "facturas": [recomendaciones_api._factura_dict(f) for f in facturas],
            "pedidos": [recomendaciones_api._pedido_dict(p) for p in pedidos],
        }
    )
    matriz = matriz_cliente_producto(cestas, valor="presencia")
    if matriz.empty:
        raise RuntimeError("No hay cestas suficientes para entrenar recomendaciones.")
    if progreso:
        progreso.fase("Autoencoder", "Entrenando la red", 0.45)
    artefacto = modelo_recomendaciones.entrenar_autoencoder(
        matriz,
        callback=progreso.epoca if progreso else None,
    )
    if artefacto is None:
        raise RuntimeError("No se pudo entrenar el recomendador.")
    ruta = modelo_recomendaciones.guardar_modelo(
        artefacto, modelo_recomendaciones.MODELOS_DIR
    )
    if progreso:
        progreso.fase("Evaluando", "Comparando con la línea base", 0.9)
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
    if progreso:
        progreso.fase("Guardando", "Modelo actualizado", 1.0)
    return {
        "estado": "completado",
        "detalle": f"{metricas['clientes']} clientes · {metricas['productos']} productos",
        **metricas,
    }


def _entrenar_asistente(db: Session) -> dict[str, Any]:
    progreso = progreso_actual()
    if progreso:
        progreso.fase("Preparando frases", "Reuniendo las preguntas de ejemplo", 0.1)
    ruta = entrenar_asistente.entrenar_asistente(
        callback=progreso.epoca if progreso else None
    )
    metricas = {"frases": len(FRASES_ROTULOADAS)}
    ml_estado.registrar_entrenamiento(
        "asistente",
        metricas=metricas,
        detalles={
            "ruta": str(ruta),
            "modelo": modelo_asistente.NOMBRE_PUBLICO,
        },
    )
    if progreso:
        progreso.fase("Guardando", "Modelo actualizado", 1.0)
    return {
        "estado": "completado",
        "detalle": f"{metricas['frases']} frases de ejemplo",
        **metricas,
    }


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


def _medir_tiempos(trabajo: dict[str, Any]) -> dict[str, Any]:
    salida = dict(trabajo)
    iniciado = salida.get("iniciado_en")
    try:
        inicio = datetime.fromisoformat(str(iniciado))
    except (TypeError, ValueError):
        inicio = None
    if inicio is None:
        salida["transcurrido_segundos"] = 0
        salida["eta_segundos"] = None
        salida["aviso_bloqueo"] = False
        return salida
    ahora = datetime.now(timezone.utc)
    transcurrido = max(0, int((ahora - inicio).total_seconds()))
    progreso = int(salida.get("progreso") or 0)
    eta = (
        int(transcurrido * (100 - progreso) / progreso)
        if progreso > 0 and salida.get("estado") in ESTADOS_ACTIVOS
        else None
    )
    salida["transcurrido_segundos"] = transcurrido
    salida["eta_segundos"] = eta
    if salida.get("estado") in ESTADOS_ACTIVOS and transcurrido >= SEGUNDOS_AVISO:
        salida["aviso_bloqueo"] = True
    return salida


def estado(job_id: str) -> dict[str, Any]:
    with _CANDADO:
        trabajo = _TRABAJOS.get(job_id)
        if trabajo is None:
            fila = _leer_fila(job_id)
            if fila is not None:
                trabajo = _fila_a_trabajo(fila)
                _TRABAJOS[job_id] = trabajo
        if trabajo is None:
            raise LookupError("Trabajo de reentrenamiento no encontrado.")
        copia: dict[str, Any] = {}
        for clave, valor in trabajo.items():
            if isinstance(valor, dict):
                copia[clave] = dict(valor)
            elif isinstance(valor, list):
                copia[clave] = [dict(paso) if isinstance(paso, dict) else paso for paso in valor]
            else:
                copia[clave] = valor
    return _medir_tiempos(copia)


def cancelar(job_id: str) -> dict[str, Any]:
    """Marca la cancelación; el entrenamiento la respeta antes de guardar."""
    with _CANDADO:
        _CANCELADOS.add(job_id)
        trabajo = _TRABAJOS.get(job_id)
        if trabajo is not None:
            trabajo["cancelado"] = True
            trabajo["detalle"] = "Cancelando el reentrenamiento…"
    _sincronizar(job_id)
    try:
        return estado(job_id)
    except LookupError:
        raise


def _hay_trabajo_en_memoria(ignorar: str | None = None) -> bool:
    """Comprobación barata para responder el POST sin esperar a la base."""
    with _CANDADO:
        return any(
            trabajo.get("estado") in ESTADOS_ACTIVOS
            and trabajo.get("job_id") != ignorar
            and trabajo.get("job_id") not in _CANCELADOS
            for trabajo in _TRABAJOS.values()
        )


def hay_trabajo_activo(*, ignorar: str | None = None) -> bool:
    """Bloqueo de doble entrenamiento, también entre reinicios del proceso."""
    if _hay_trabajo_en_memoria(ignorar):
        return True
    db = get_session_local()()
    try:
        # Un trabajo interrumpido por reiniciar el proceso no bloquea para
        # siempre el reentrenamiento: se cierra como error y se conserva el
        # artefacto que quedó guardado.
        corte = datetime.now(timezone.utc) - timedelta(minutes=10)
        db.query(TrabajoML).filter(
            TrabajoML.estado.in_(ESTADOS_ACTIVOS),
            TrabajoML.actualizado_en < corte,
        ).update(
            {
                "estado": "error",
                "detalle": "Trabajo interrumpido al reiniciar el servicio.",
                "finalizado_en": datetime.now(timezone.utc),
            },
            synchronize_session=False,
        )
        db.commit()
        consulta = select(TrabajoML).where(
            TrabajoML.estado.in_(ESTADOS_ACTIVOS)
        )
        if ignorar:
            consulta = consulta.where(TrabajoML.job_id != ignorar)
        return bool(db.scalar(consulta))
    except Exception as error:
        logger.warning("No se pudo comprobar trabajos activos: %s", type(error).__name__)
        return False
    finally:
        db.close()


def _estado_final(job_id: str) -> None:
    with _CANDADO:
        trabajo = _TRABAJOS.get(job_id)
        if trabajo is None:
            return
        estados = [paso.get("estado") for paso in trabajo["pasos"]]
        if "error" in estados:
            trabajo["estado"] = "error"
        elif "omitido" in estados:
            trabajo["estado"] = "completado con avisos"
        elif "completado con respaldo" in estados:
            trabajo["estado"] = "completado con respaldo"
        else:
            trabajo["estado"] = "completado"
        trabajo["progreso"] = 100
        trabajo["etapa"] = "Finalizado"
        trabajo["finalizado_en"] = _ahora()
    _sincronizar(job_id)
    ml_estado.invalidar_cache()


def ejecutar(job_id: str, claves: list[str]) -> None:
    total = len(claves) or 1
    _sincronizar(job_id)
    try:
        for indice, clave in enumerate(claves):
            inicio = int(100 * indice / total)
            fin = int(100 * (indice + 1) / total)
            progreso = ProgresoPaso(job_id, clave, inicio, fin)
            _CONTEXTO.progreso = progreso
            progreso.fase("Preparando datos", f"Preparando {clave}…", 0.0)
            respaldos = _respaldar(clave, job_id)
            try:
                resultado = entrenar_modelo(clave)
                if not isinstance(resultado, dict):
                    resultado = {"estado": "completado", "detalle": "Listo"}
                estado_paso = str(resultado.get("estado") or "completado")
                if estado_paso not in ESTADOS_TERMINALES:
                    estado_paso = "completado"
                detalle = str(resultado.get("detalle") or "Listo")
                progreso.fase("Guardando", "Modelo actualizado", 1.0)
                _limpiar_respaldos(respaldos)
                _marcar(job_id, clave, estado_paso, detalle)
            except CanceladoEntrenamiento:
                _restaurar(respaldos)
                _limpiar_respaldos(respaldos)
                _marcar(job_id, clave, "error", "Cancelado por el usuario.")
                break
            except Exception as error:
                _restaurar(respaldos)
                _limpiar_respaldos(respaldos)
                logger.exception("Fallo al entrenar %s", clave)
                _marcar(
                    job_id,
                    clave,
                    "error",
                    f"No se pudo entrenar {clave}: {type(error).__name__}.",
                )
            finally:
                _CONTEXTO.progreso = None
    finally:
        with _CANDADO:
            _CANCELADOS.discard(job_id)
        _estado_final(job_id)


def _preparar(job_id: str, claves: list[str]) -> None:
    """Comprueba el bloqueo en segundo plano y luego entrena."""
    _sincronizar(job_id)
    try:
        if hay_trabajo_activo(ignorar=job_id):
            for clave in claves:
                _marcar(
                    job_id,
                    clave,
                    "omitido",
                    "Ya hay un reentrenamiento en curso.",
                )
            return
    except Exception:
        logger.warning("No se pudo comprobar el bloqueo; se continúa con el trabajo")
    ejecutar(job_id, claves)


def iniciar(
    modelos: list[str] | None = None,
    *,
    background: Any = None,
) -> dict[str, Any]:
    claves = validar_modelos(modelos)
    if _hay_trabajo_en_memoria():
        raise ValueError("Ya hay un reentrenamiento en curso. Espera a que termine.")
    job_id = uuid.uuid4().hex[:12]
    trabajo = {
        "job_id": job_id,
        "estado": "en curso",
        "iniciado_en": _ahora(),
        "actualizado_en": _ahora(),
        "finalizado_en": None,
        "modelos": claves,
        "pasos": [
            {
                "clave": clave,
                "estado": "pendiente",
                "detalle": "En cola",
                "progreso": 0,
                "epoca": None,
                "total_epocas": None,
                "perdida": None,
            }
            for clave in claves
        ],
        "progreso": 0,
        "etapa": "En cola",
        "detalle": "Preparando el reentrenamiento…",
        "resultado": None,
        "error": None,
        "cancelado": False,
        "aviso_bloqueo": False,
    }
    with _CANDADO:
        _TRABAJOS[job_id] = trabajo
        _CANCELADOS.discard(job_id)
    # La tabla se escribe desde el trabajo en segundo plano: si Neon tarda,
    # el POST debe responder enseguida con el job_id para que la interfaz
    # pueda empezar a sondear el progreso.
    if background is not None:
        background.add_task(_preparar, job_id, claves)
    else:
        threading.Thread(
            target=_preparar, args=(job_id, claves), daemon=True
        ).start()
    return estado(job_id)


__all__ = [
    "MODELOS",
    "CanceladoEntrenamiento",
    "cancelar",
    "ejecutar",
    "entrenar_todos",
    "estado",
    "hay_trabajo_activo",
    "iniciar",
    "progreso_actual",
    "validar_modelos",
]
