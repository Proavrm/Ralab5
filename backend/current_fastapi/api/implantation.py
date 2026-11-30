"""Assemblages d'implantation.

Le module laboratoire autorise la lecture et l'écriture. L'acteur est le
sujet du jeton. Les identifiants d'affaire, de laboratoire ou d'utilisateur
présents dans le corps sont ignorés.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from api.auth import get_current_user
from app.services.implantation_store import ImplantationError, create_assemblage, list_affaire_disponibilite, list_assemblages, open_assemblage, publish_assemblage, rename_assemblage, save_assemblage, save_assemblage_as

router = APIRouter()


class AssemblagePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    nom: str = ""
    write_version: int | None = None
    origine: str = "manuel"
    referentiel_libelle: str = ""
    layers: list[dict] = []
    groups: list[dict] = []
    calages: list[dict] = []
    calibration: dict | None = None


class RenamePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    nom: str = ""
    write_version: int | None = None


def _actor(current: dict) -> str:
    actor = str(current.get("sub") or "").strip().lower()
    if not actor:
        raise HTTPException(status_code=401, detail="Session expirée.")
    return actor


def _call(action):
    try:
        return action()
    except ImplantationError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc


@router.get("/disponibilite-affaires")
def get_affaire_disponibilite(_current=Depends(get_current_user)):
    return _call(list_affaire_disponibilite)


@router.get("/affaires/{affaire_id}/assemblages")
def get_assemblages(affaire_id: int, _current=Depends(get_current_user)):
    return _call(lambda: list_assemblages(affaire_id))


@router.post("/affaires/{affaire_id}/assemblages", status_code=201)
def post_assemblage(affaire_id: int, body: AssemblagePayload, current=Depends(get_current_user)):
    return _call(lambda: create_assemblage(affaire_id, body.model_dump(), _actor(current)))


@router.get("/assemblages/{assemblage_id}")
def get_assemblage(assemblage_id: int, _current=Depends(get_current_user)):
    return _call(lambda: open_assemblage(assemblage_id))


@router.put("/assemblages/{assemblage_id}")
def put_assemblage(assemblage_id: int, body: AssemblagePayload, current=Depends(get_current_user)):
    return _call(lambda: save_assemblage(assemblage_id, body.model_dump(), _actor(current)))


@router.post("/assemblages/{assemblage_id}/publier")
def post_publish(assemblage_id: int, current=Depends(get_current_user)):
    return _call(lambda: publish_assemblage(assemblage_id, _actor(current)))


@router.post("/assemblages/{assemblage_id}/enregistrer-sous", status_code=201)
def post_save_as(assemblage_id: int, body: AssemblagePayload, current=Depends(get_current_user)):
    return _call(lambda: save_assemblage_as(assemblage_id, body.model_dump(), _actor(current)))


@router.patch("/assemblages/{assemblage_id}")
def patch_assemblage(assemblage_id: int, body: RenamePayload, current=Depends(get_current_user)):
    return _call(lambda: rename_assemblage(assemblage_id, body.model_dump(), _actor(current)))
