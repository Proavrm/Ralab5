"""Assemblages d'implantation.

Le module laboratoire autorise la lecture et l'écriture. L'acteur est le
sujet du jeton. Les identifiants d'affaire, de laboratoire ou d'utilisateur
présents dans le corps sont ignorés.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from api.auth import get_current_user
from app.services.implantation_points import (
    associate_point,
    attach_revision,
    create_point,
    delete_point,
    designate_plan_general,
    list_affaire_points,
    list_points,
    list_published,
    pmt_context,
    prepare_restitution,
    read_plan_general,
    read_restitution,
    update_point,
)
from app.services.implantation_store import (
    ImplantationError,
    cancel_spatial_recalage,
    create_assemblage,
    create_specific_plan,
    describe_publication,
    designate_spatial_reference,
    list_affaire_disponibilite,
    list_assemblages,
    open_assemblage,
    open_published_revision,
    publish_assemblage,
    rename_assemblage,
    save_assemblage,
    save_assemblage_as,
    validate_spatial_origin,
    validate_spatial_recalage,
)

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


class PublicationPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    nom: str = ""
    description: str = ""
    decision: str = ""


class SpecificPlanPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    nom: str = ""


class PointPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    identification: str | None = None
    symbole: str | None = None
    couleur: str | None = None
    etat: str | None = None
    x: float | None = None
    y: float | None = None
    remplissage: bool | None = None
    couleur_contour: str | None = None
    couleur_remplissage: str | None = None
    couleur_texte: str | None = None
    taille: float | None = None
    epaisseur: float | None = None
    rotation: float | None = None
    libelle_visible: bool | None = None
    taille_texte: float | None = None
    position_libelle: str | None = None
    decalage_libelle: float | None = None
    rotation_texte: float | None = None
    taille_rapport: float | None = None
    epaisseur_rapport: float | None = None
    taille_texte_rapport: float | None = None
    decalage_libelle_rapport: float | None = None
    feuille_id: int | None = None
    objet_cle: str | None = None
    revision_id: int | None = None


class AssociationPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    feuille_id: int | None = None
    objet_cle: str = ""


class CreatePointPayload(PointPayload):
    revision_id: int


class RattachementPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    revision_id: int


class PlanGeneralPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    representation_id: int
    revision_id: int


class RestitutionPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    revision_id: int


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
def post_publish(assemblage_id: int, body: PublicationPayload, current=Depends(get_current_user)):
    return _call(lambda: publish_assemblage(assemblage_id, _actor(current), body.model_dump()))


@router.post("/assemblages/{assemblage_id}/enregistrer-sous", status_code=201)
def post_save_as(assemblage_id: int, body: AssemblagePayload, current=Depends(get_current_user)):
    return _call(lambda: save_assemblage_as(assemblage_id, body.model_dump(), _actor(current)))


@router.post("/assemblages/{assemblage_id}/valider-origine")
def post_validate_origin(assemblage_id: int, current=Depends(get_current_user)):
    return _call(lambda: validate_spatial_origin(assemblage_id, _actor(current)))


@router.post("/assemblages/{assemblage_id}/valider-recalage")
def post_validate_recalage(assemblage_id: int, current=Depends(get_current_user)):
    return _call(lambda: validate_spatial_recalage(assemblage_id, _actor(current)))


@router.post("/assemblages/{assemblage_id}/annuler-recalage")
def post_cancel_recalage(assemblage_id: int, _current=Depends(get_current_user)):
    return _call(lambda: cancel_spatial_recalage(assemblage_id))


@router.post("/revisions/{revision_id}/designer-reference")
def post_designate_reference(revision_id: int, current=Depends(get_current_user)):
    return _call(lambda: designate_spatial_reference(revision_id, _actor(current)))


@router.post("/revisions/{revision_id}/plan-specifique", status_code=201)
def post_specific_plan(revision_id: int, body: SpecificPlanPayload, current=Depends(get_current_user)):
    return _call(lambda: create_specific_plan(revision_id, body.model_dump(), _actor(current)))


@router.patch("/assemblages/{assemblage_id}")
def patch_assemblage(assemblage_id: int, body: RenamePayload, current=Depends(get_current_user)):
    return _call(lambda: rename_assemblage(assemblage_id, body.model_dump(), _actor(current)))


@router.get("/affaires/{affaire_id}/publications")
def get_publications(affaire_id: int, _current=Depends(get_current_user)):
    return _call(lambda: list_published(affaire_id))


@router.get("/revisions/{revision_id}")
def get_published_revision(revision_id: int, _current=Depends(get_current_user)):
    return _call(lambda: open_published_revision(revision_id))


@router.patch("/revisions/{revision_id}")
def patch_publication(revision_id: int, body: PublicationPayload, current=Depends(get_current_user)):
    return _call(lambda: describe_publication(revision_id, body.model_dump()))


@router.get("/affaires/{affaire_id}/points")
def get_affaire_points(
    affaire_id: int,
    assemblage_id: int | None = None,
    revision_id: int | None = None,
    campagne_id: int | None = None,
    intervention_id: int | None = None,
    feuille_id: int | None = None,
    methodologie: str | None = None,
    etat: str | None = None,
    sans_association: bool = False,
    sans_revision: bool = False,
    _current=Depends(get_current_user),
):
    filters = {
        "assemblage_id": assemblage_id,
        "revision_id": revision_id,
        "campagne_id": campagne_id,
        "intervention_id": intervention_id,
        "feuille_id": feuille_id,
        "methodologie": methodologie or None,
        "etat": etat or None,
        "sans_association": sans_association,
        "sans_revision": sans_revision,
    }
    return _call(lambda: list_affaire_points(affaire_id, filters))


@router.get("/affaires/{affaire_id}/plan-general")
def get_plan_general(affaire_id: int, _current=Depends(get_current_user)):
    return _call(lambda: read_plan_general(affaire_id))


@router.put("/affaires/{affaire_id}/plan-general")
def put_plan_general(affaire_id: int, body: PlanGeneralPayload, current=Depends(get_current_user)):
    return _call(lambda: designate_plan_general(affaire_id, body.model_dump(), _actor(current)))


@router.get("/assemblages/{assemblage_id}/points")
def get_points(assemblage_id: int, revision_id: int | None = None, _current=Depends(get_current_user)):
    return _call(lambda: list_points(assemblage_id, revision_id))


@router.post("/assemblages/{assemblage_id}/points", status_code=201)
def post_point(assemblage_id: int, body: CreatePointPayload, current=Depends(get_current_user)):
    return _call(lambda: create_point(assemblage_id, body.model_dump(exclude_unset=True), _actor(current)))


@router.patch("/points/{point_id}")
def patch_point(point_id: int, body: PointPayload, current=Depends(get_current_user)):
    return _call(lambda: update_point(point_id, body.model_dump(exclude_unset=True), _actor(current)))


@router.delete("/points/{point_id}")
def remove_point(point_id: int, _current=Depends(get_current_user)):
    return _call(lambda: delete_point(point_id))


@router.post("/points/{point_id}/association")
def post_association(point_id: int, body: AssociationPayload, current=Depends(get_current_user)):
    return _call(lambda: associate_point(point_id, body.model_dump(), _actor(current)))


@router.post("/points/{point_id}/rattachement")
def post_rattachement(point_id: int, body: RattachementPayload, current=Depends(get_current_user)):
    return _call(lambda: attach_revision(point_id, body.revision_id, _actor(current)))


@router.get("/pmt/feuilles/{feuille_id}")
def get_pmt_feuille(feuille_id: int, _current=Depends(get_current_user)):
    return _call(lambda: pmt_context(feuille_id))


@router.post("/pmt/feuilles/{feuille_id}/restitution")
def post_restitution(feuille_id: int, body: RestitutionPayload, current=Depends(get_current_user)):
    return _call(lambda: prepare_restitution(feuille_id, body.revision_id, _actor(current)))


@router.get("/pmt/feuilles/{feuille_id}/restitution")
def get_restitution(feuille_id: int, _current=Depends(get_current_user)):
    return _call(lambda: read_restitution(feuille_id))
