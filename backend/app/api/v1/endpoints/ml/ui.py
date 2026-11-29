"""Endpoints delgados que alimentan las pantallas de ML.

Los modelos y los endpoints funcionales existentes se reutilizan. Acá solo
se añaden vistas por rol, paginación, auditoría de revisiones humanas,
exportación y reentrenamiento en segundo plano.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.v1.deps import (
    Actor,
    get_actor,
    get_db,
    requiere_admin,
    requiere_empresa,
    requiere_empresa_o_admin,
)
from app.models.catalogo import SectorEmpresa
from app.models.facturacion import Factura
from app.services import ml_entrenamiento, ml_ui
from app.services.auth import registrar_auditoria

router = APIRouter(tags=["ML para la interfaz"])

SECTORES = {miembro.value for miembro in SectorEmpresa}
ESTADOS_REVISION = {"pendiente", "revisada_legitima", "escalada"}


class ConsultaPortal(BaseModel):
    pregunta: str = Field(min_length=1, max_length=500)


class ConsultaGuiada(BaseModel):
    intencion: str = Field(min_length=1, max_length=80)
    parametros: dict[str, Any] = Field(default_factory=dict)


class RevisionBody(BaseModel):
    accion: Literal["revisada_legitima", "escalada"]
    nota: str | None = Field(default=None, max_length=500)


class ReentrenarBody(BaseModel):
    modelos: list[str] | None = None


def _ids_del_carrito(producto_ids: str) -> list[int]:
    return [
        int(parte.strip())
        for parte in (producto_ids or "").split(",")
        if parte.strip().isdigit()
    ]


def _sin_permiso(mensaje: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=mensaje)


# ---------- Estado common a ambos portales ----------
@router.get("/ml/estado")
def estado_de_modelos(
    _actor: Actor = Depends(requiere_empresa_o_admin),
) -> dict:
    return ml_ui.estado_de_modelos()


@router.get("/ml/opciones")
def opciones_ml(
    db: Session = Depends(get_db),
    actor: Actor = Depends(requiere_empresa_o_admin),
) -> dict:
    """Opciones de los selectores, con el alcance ya filtrado por rol."""
    return ml_ui.opciones_ml(db, cliente_id=actor.cliente_id)


@router.post("/ml/asistente/consultar-guiada")
def asistente_guiado(
    datos: ConsultaGuiada,
    db: Session = Depends(get_db),
    actor: Actor = Depends(requiere_empresa_o_admin),
) -> dict:
    """Consulta del catálogo: nunca interpreta texto libre ni genera SQL."""
    try:
        return ml_ui.asistente_guiado(
            db,
            intencion=datos.intencion,
            parametros=datos.parametros,
            cliente_id=actor.cliente_id,
        )
    except LookupError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


# ---------- Portal de empresas ----------
@router.get("/portal/ml/pronostico")
def pronostico_del_portal(
    meses: int = Query(default=6, ge=1, le=24),
    db: Session = Depends(get_db),
    actor: Actor = Depends(requiere_empresa),
) -> dict:
    if actor.cliente_id is None:
        raise _sin_permiso("No hay una empresa asociada a tu cuenta.")
    return ml_ui.pronostico_para_empresa(db, actor.cliente_id, meses)


@router.post("/portal/ml/asistente/consultar")
def asistente_del_portal(
    datos: ConsultaPortal,
    db: Session = Depends(get_db),
    actor: Actor = Depends(requiere_empresa),
) -> dict:
    if actor.cliente_id is None:
        raise _sin_permiso("No hay una empresa asociada a tu cuenta.")
    pregunta = datos.pregunta.strip()
    if not pregunta:
        raise HTTPException(
            status_code=422,
            detail="La pregunta no puede estar vacía.",
        )
    return ml_ui.asistente_para_empresa(db, actor.cliente_id, pregunta)


@router.get("/portal/ml/recomendaciones")
def recomendaciones_del_portal(
    producto_ids: str = Query(default=""),
    n: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
    actor: Actor = Depends(requiere_empresa),
) -> dict:
    if actor.cliente_id is None:
        raise _sin_permiso("No hay una empresa asociada a tu cuenta.")
    return ml_ui.recomendaciones_para_portal(
        db,
        cliente_id=actor.cliente_id,
        sector=actor.sector,
        producto_ids=_ids_del_carrito(producto_ids),
        n=n,
    )


# ---------- Administración ----------
@router.get("/admin/ml/anomalias")
def bandeja_de_anomalias(
    limite: int = Query(default=20, ge=1, le=100),
    desplazamiento: int = Query(default=0, ge=0),
    estado_revision: Literal["pendiente", "revisada_legitima", "escalada"] | None = None,
    solo_sugerencias: bool = Query(default=True),
    db: Session = Depends(get_db),
    _actor: Actor = Depends(requiere_admin),
) -> dict:
    return ml_ui.listar_anomalias(
        db,
        limite=limite,
        desplazamiento=desplazamiento,
        estado_revision=estado_revision,
        solo_sugerencias=solo_sugerencias,
    )


def _filas_para_exportar(
    db: Session, estado_revision: str | None, solo_sugerencias: bool
) -> list[dict]:
    return ml_ui.listar_anomalias(
        db,
        limite=5000,
        desplazamiento=0,
        estado_revision=estado_revision,
        solo_sugerencias=solo_sugerencias,
    )["items"]


@router.get("/admin/ml/anomalias/exportar")
def exportar_anomalias(
    formato: Literal["csv", "pdf"] = Query(default="csv"),
    estado_revision: Literal["pendiente", "revisada_legitima", "escalada"] | None = None,
    solo_sugerencias: bool = Query(default=True),
    db: Session = Depends(get_db),
    _actor: Actor = Depends(requiere_admin),
) -> Response:
    filas = _filas_para_exportar(db, estado_revision, solo_sugerencias)
    fecha = datetime.now(timezone.utc).strftime("%Y%m%d")
    if formato == "csv":
        buffer = io.StringIO()
        escritor = csv.writer(buffer)
        escritor.writerow(
            [
                "factura_id", "numero_serie", "fecha", "cliente",
                "total", "puntaje_anomalia", "motivo", "estado_contable",
                "revision", "revisado_por", "revisado_en", "nota",
            ]
        )
        for fila in filas:
            revision = fila.get("revision") or {}
            escritor.writerow(
                [
                    fila["factura_id"], fila["numero_serie"], fila["fecha"],
                    fila["cliente_nombre"], fila["total"],
                    fila["puntaje_anomalia"] if fila["puntaje_anomalia"] is not None else "",
                    fila["motivo_anomalia"] or "", fila["estado_contable"],
                    revision.get("estado") or "pendiente",
                    revision.get("nombre_usuario") or "", revision.get("fecha") or "",
                    revision.get("nota") or "",
                ]
            )
        return Response(
            content="\ufeff" + buffer.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="anomalias-ml-{fecha}.csv"'
            },
        )

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Spacer, Table, TableStyle

    buffer_pdf = io.BytesIO()
    documento = SimpleDocTemplate(
        buffer_pdf,
        pagesize=A4,
        leftMargin=28,
        rightMargin=28,
        topMargin=32,
        bottomMargin=32,
        title="Sugerencias de anomalías",
    )
    encabezado = [
        "Factura", "Fecha", "Cliente", "Puntaje", "Revisión", "Revisado por"
    ]
    datos = [encabezado]
    for fila in filas:
        revision = fila.get("revision") or {}
        datos.append(
            [
                str(fila["factura_id"]),
                fila["fecha"],
                fila["cliente_nombre"][:34],
                (
                    f'{fila["puntaje_anomalia"]:.2f}'
                    if fila["puntaje_anomalia"] is not None
                    else "-"
                ),
                (revision.get("estado") or "pendiente").replace("_", " "),
                (revision.get("nombre_usuario") or "-")[:24],
            ]
        )
    if not filas:
        datos.append(["-", "-", "Sin sugerencias para el filtro actual", "-", "-", "-"])
    tabla = Table(datos, colWidths=[42, 60, 165, 45, 78, 90], repeatRows=1)
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#3C0088")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 7),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D9D6E0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F2FA")]),
            ]
        )
    )
    documento.build([tabla, Spacer(1, 8)])
    return Response(
        content=buffer_pdf.getvalue(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="anomalias-ml-{fecha}.pdf"'
        },
    )


@router.post("/admin/ml/anomalias/{factura_id}/revision")
def revisar_anomalia(
    factura_id: int,
    datos: RevisionBody,
    request: Request,
    db: Session = Depends(get_db),
    actor: Actor = Depends(requiere_admin),
) -> dict:
    factura = db.get(Factura, factura_id)
    if factura is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Factura no encontrada."
        )
    item = ml_ui.registrar_revision(
        db,
        factura,
        accion=datos.accion,
        nota=datos.nota,
        cuenta_id=actor.cuenta_id,
        nombre_usuario=actor.nombre_usuario or ("sistema" if actor.es_sistema else None),
    )
    registrar_auditoria(
        db,
        f"ml_anomalia_{datos.accion}",
        cuenta_id=actor.cuenta_id,
        detalle=(
            f"Factura {factura.numero_serie} (id {factura.id}): "
            f"{datos.accion}. Estado contable sin cambios."
        ),
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return item


@router.get("/admin/ml/pronostico")
def pronostico_del_admin(
    meses: int = Query(default=6, ge=1, le=24),
    producto_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    _actor: Actor = Depends(requiere_admin),
) -> dict:
    return ml_ui.pronostico_para_admin(db, meses, producto_id)


@router.get("/admin/ml/recomendaciones")
def recomendaciones_del_admin(
    empresa_id: int | None = Query(default=None, ge=1),
    sector: str | None = Query(default=None),
    producto_ids: str = Query(default=""),
    n: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
    _actor: Actor = Depends(requiere_admin),
) -> dict:
    if sector is not None and sector not in SECTORES:
        raise HTTPException(
            status_code=422,
            detail=f"Sector desconocido: {sector}",
        )
    try:
        return ml_ui.recomendaciones_para_admin(
            db,
            empresa_id=empresa_id,
            sector=sector,
            producto_ids=_ids_del_carrito(producto_ids),
            n=n,
        )
    except LookupError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error


@router.post("/admin/ml/reentrenar")
def reentrenar(
    datos: ReentrenarBody,
    background: BackgroundTasks,
    _actor: Actor = Depends(requiere_admin),
) -> dict:
    try:
        return ml_entrenamiento.iniciar(datos.modelos, background=background)
    except ValueError as error:
        raise HTTPException(
            status_code=422, detail=str(error)
        ) from error


@router.get("/admin/ml/reentrenar/{job_id}")
def estado_reentrenamiento(
    job_id: str,
    _actor: Actor = Depends(requiere_admin),
) -> dict:
    try:
        return ml_entrenamiento.estado(job_id)
    except LookupError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error


# ---------- Progreso consultable del reentrenamiento ----------
@router.get("/ml/entrenamiento/{job_id}")
def progreso_entrenamiento(
    job_id: str,
    _actor: Actor = Depends(requiere_admin),
) -> dict:
    try:
        return ml_entrenamiento.estado(job_id)
    except LookupError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error


@router.post("/ml/entrenamiento/{job_id}/cancelar")
def cancelar_entrenamiento(
    job_id: str,
    _actor: Actor = Depends(requiere_admin),
) -> dict:
    try:
        return ml_entrenamiento.cancelar(job_id)
    except LookupError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error


ml_ui_api = router
