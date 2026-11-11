# affaires_manual_correction_simple.py
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core.database import get_db_path
from app.services.affaire_regularisation_simple_service import (
    AffaireManualCorrectionSimpleService,
)

router = APIRouter()

DB_PATH = get_db_path()

service = AffaireManualCorrectionSimpleService(DB_PATH)


class AffaireUpdatePayload(BaseModel):
    affaire_nge: str
    chantier: str
    site: str


def _refuse_sqlite_correction() -> None:
    from app.core.db_engine import selected_engine

    if selected_engine() == "postgres":
        raise HTTPException(
            status_code=409,
            detail="A correção manual histórica escreve SQLite e não é executada em PostgreSQL.",
        )


@router.get("/status")
def status() -> dict[str, str]:
    _refuse_sqlite_correction()
    service.ensure_site_column()
    return {"status": "ok"}


@router.get("/list")
def list_affaires(query: str = "", only_problematic: bool = True) -> dict:
    _refuse_sqlite_correction()
    try:
        return service.list_affaires(query=query, only_problematic=only_problematic)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/update/{affaire_id}")
def update_affaire(affaire_id: int, payload: AffaireUpdatePayload) -> dict:
    _refuse_sqlite_correction()
    try:
        item = service.update_affaire(
            affaire_id=affaire_id,
            affaire_nge=payload.affaire_nge,
            chantier=payload.chantier,
            site=payload.site,
        )
        return {"status": "ok", "item": item}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
