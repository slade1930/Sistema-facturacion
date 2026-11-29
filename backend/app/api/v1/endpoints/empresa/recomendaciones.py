"""Recomendaciones para una empresa del portal, con arranque en frío."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.deps import Actor, get_actor, get_db, requiere_auth
from app.services import recomendaciones_frio

router = APIRouter(
    prefix="/empresas",
    tags=["Recomendaciones del portal"],
    dependencies=[Depends(requiere_auth)],
)


@router.get("/{empresa_id}/recomendaciones")
def recomendaciones_para_empresa(
    empresa_id: int,
    n: int = Query(default=5, ge=1, le=20),
    producto_ids: str = Query(
        default="", description="Ids del carrito separados por coma; se excluyen."
    ),
    db: Session = Depends(get_db),
    actor: Actor = Depends(get_actor),
) -> dict:
    """Una empresa solo ve las suyas; el admin puede revisar cualquier empresa."""
    if not (actor.es_admin or actor.es_empresa):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo las empresas pueden consultar sus recomendaciones.",
        )
    if not actor.es_admin and actor.cliente_id != empresa_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo puedes ver las recomendaciones de tu empresa.",
        )

    carrito = [
        int(parte.strip())
        for parte in producto_ids.split(",")
        if parte.strip().isdigit()
    ]
    try:
        return recomendaciones_frio.recomendar_para_empresa(
            db, empresa_id, n=n, producto_ids=carrito
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error


recomendaciones_empresa_api = router
