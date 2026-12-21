"""API du module Plans & Calage V18.7."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict

from api.auth import get_current_user
from app.services.atelier_spatial import (
    annuler_operation_repere,
    catalogue,
    creer_repere,
    modifier_repere,
    retablir_operation_repere,
    supprimer_repere,
)
from app.services.atelier_plans import (
    AtelierError,
    affichage,
    ajouter_calque,
    chemin_source,
    comptages_historiques,
    creer_affaire,
    creer_libre,
    creer_plan,
    definir_niveau_sources,
    definir_representation,
    enregistrer_sous,
    enregistrer_vue,
    exporter_projet,
    fixer,
    importer_projet,
    importer_source,
    importer_source_plan_affaire,
    lire,
    lire_publication,
    liste,
    presentation_reference,
    previsualiser_restauration,
    previsualiser_revision_generale,
    publier,
    recadrer,
    recuperer_general,
    changer_revision_generale,
    preparer_association_revision_generale,
    valider_association_preparee,
    analyser_plan_specifique,
    archiver_plan_specifique,
    reactiver_plan_specifique,
    supprimer_plan_specifique,
    reinitialiser_transformation,
    restaurer_brouillon,
    restaurer_publication,
    definir_utilisateur,
    reinitialiser_utilisateur,
    renommer_calque,
    renommer_espace_libre,
    renommer_source,
    supprimer_calage,
    supprimer_espace_libre,
    transformer,
    valider_calage,
)

router = APIRouter()


class NomBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    nom: str


class AffaireEspaceBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    affaire_rst_id: int
    nom: str = ""


class CalqueBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    source_id: int
    nom: str


class CropBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    crop: dict | None = None


class TransformBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    key: str
    value: float


class AffichageBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    visible: bool | None = None
    opacity: float | None = None


class RestoreBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    referentiel_fixe: bool = False
    layers: list[dict]
    calages: list[dict] = []


class CalageBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    mobile_id: int
    reference_id: int | None = None
    pairs: list[dict]


class PublishBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    description: str = ""


class RecoverBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    confirm: bool = False


class ViewBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    zoom: float
    cx: float
    cy: float
    rotation: float


class ReferenceBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    visible: bool
    opacite: float


class ImportBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    document: dict
    renames: dict = {}


class PlanSourceBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    stored_path: str
    nom: str = ""


class RepresentationBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    niveau: int


class RepresentationBatchBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    source_ids: list[int]
    niveau: int


class RestorePublicationBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    confirm: bool = False
    write_version: int | None = None


class RevisionGeneraleBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    revision_id: int
    confirm: bool = False
    write_version: int | None = None
    calques: list[dict] = []
    calages: list[dict] | None = None


class CalqueIdBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    calque_id: int


class WriteVersionBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    write_version: int
    plan_id: int | None = None


class RepereCreateBody(WriteVersionBody):
    nom: str
    x: float
    y: float
    style: dict | None = None


class RepereUpdateBody(WriteVersionBody):
    plan_id: int | None = None
    nom: str | None = None
    x: float | None = None
    y: float | None = None
    style: dict | None = None


class RepereUndoBody(WriteVersionBody):
    operation: dict


def _actor(user: dict) -> str:
    return str(user.get("sub") or "session")


def _call(work, user):
    jeton = definir_utilisateur(_actor(user))
    try:
        return work()
    except AtelierError as exc:
        raise HTTPException(status_code=exc.status, detail={"message": exc.message, "code": exc.code}) from exc
    finally:
        reinitialiser_utilisateur(jeton)


@router.get("/espaces")
def espaces(_user: dict = Depends(get_current_user)):
    return _call(liste, _user)


@router.post("/espaces")
def nouvel_espace(body: NomBody, user: dict = Depends(get_current_user)):
    return _call(lambda: creer_libre(body.nom, _actor(user)), user)


@router.post("/espaces/affaire")
def nouvel_espace_affaire(body: AffaireEspaceBody, user: dict = Depends(get_current_user)):
    return _call(lambda: creer_affaire(body.affaire_rst_id, body.nom, _actor(user)), user)


@router.get("/espaces/{espace_id}")
def ouvrir(espace_id: int, _user: dict = Depends(get_current_user)):
    return _call(lambda: lire(espace_id), _user)


@router.post("/espaces/{espace_id}/enregistrer-sous")
def copie(espace_id: int, body: NomBody, user: dict = Depends(get_current_user)):
    return _call(lambda: enregistrer_sous(espace_id, body.nom, _actor(user)), user)


@router.post("/espaces/{espace_id}/sources")
async def source(
    espace_id: int,
    nom: str = Form(...),
    largeur: int = Form(...),
    hauteur: int = Form(...),
    media: str = Form(...),
    file: UploadFile = File(...),
    _user: dict = Depends(get_current_user),
):
    data = await file.read()
    return _call(lambda: importer_source(espace_id, nom, data, media, largeur, hauteur), _user)


@router.post("/espaces/{espace_id}/sources/from-plan")
def source_from_plan(espace_id: int, body: PlanSourceBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: importer_source_plan_affaire(espace_id, body.stored_path, body.nom), _user)


@router.post("/espaces/{espace_id}/plans")
def plan(espace_id: int, body: NomBody, user: dict = Depends(get_current_user)):
    return _call(lambda: creer_plan(espace_id, body.nom, _actor(user)), user)


@router.post("/plans/{plan_id}/calques")
def calque(plan_id: int, body: CalqueBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: ajouter_calque(plan_id, body.source_id, body.nom), _user)


@router.post("/sources/{source_id}/renommer")
def source_nom(source_id: int, body: NomBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: renommer_source(source_id, body.nom), _user)


@router.post("/calques/{calque_id}/renommer")
def calque_nom(calque_id: int, body: NomBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: renommer_calque(calque_id, body.nom), _user)


@router.post("/calques/{calque_id}/recadrage")
def crop(calque_id: int, body: CropBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: recadrer(calque_id, body.crop), _user)


@router.post("/calques/{calque_id}/affichage")
def display(calque_id: int, body: AffichageBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: affichage(calque_id, body.visible, body.opacity), _user)


@router.post("/calques/{calque_id}/transformation")
def transform(calque_id: int, body: TransformBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: transformer(calque_id, body.key, body.value), _user)


@router.post("/plans/{plan_id}/restaurer")
def restore(plan_id: int, body: RestoreBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: restaurer_brouillon(plan_id, body.referentiel_fixe, body.layers, body.calages), _user)


@router.post("/plans/{plan_id}/calage")
def calage(plan_id: int, body: CalageBody, user: dict = Depends(get_current_user)):
    return _call(lambda: valider_calage(plan_id, body.mobile_id, body.reference_id, body.pairs, _actor(user)), user)


@router.post("/plans/{plan_id}/fixer")
def fix(plan_id: int, user: dict = Depends(get_current_user)):
    return _call(lambda: fixer(plan_id, _actor(user)), user)


@router.post("/plans/{plan_id}/publier")
def publish(plan_id: int, body: PublishBody, user: dict = Depends(get_current_user)):
    return _call(lambda: publier(plan_id, body.description, _actor(user)), user)


@router.post("/plans/{plan_id}/recuperer")
def recover(plan_id: int, body: RecoverBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: recuperer_general(plan_id, body.confirm), _user)


@router.put("/plans/{plan_id}/vue")
def view(plan_id: int, body: ViewBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: enregistrer_vue(plan_id, body.zoom, body.cx, body.cy, body.rotation), _user)


@router.put("/plans/{plan_id}/reference")
def reference(plan_id: int, body: ReferenceBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: presentation_reference(plan_id, body.visible, body.opacite), _user)


@router.post("/importer")
def project(body: ImportBody, user: dict = Depends(get_current_user)):
    return _call(lambda: importer_projet(body.document, body.renames, _actor(user)), user)


@router.get("/sources/{source_id}/fichier")
def fichier(
    source_id: int,
    niveau: int | None = Query(default=None),
    _user: dict = Depends(get_current_user),
):
    path = _call(lambda: chemin_source(source_id, niveau), _user)
    return FileResponse(path)


@router.post("/sources/{source_id}/representation")
def representation(source_id: int, body: RepresentationBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: definir_representation(source_id, body.niveau), _user)


@router.post("/calques/{calque_id}/reinitialiser-transformation")
def reset_transform(calque_id: int, _user: dict = Depends(get_current_user)):
    return _call(lambda: reinitialiser_transformation(calque_id), _user)


@router.post("/plans/{plan_id}/supprimer-calage")
def drop_calage(plan_id: int, body: CalqueIdBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: supprimer_calage(plan_id, body.calque_id), _user)


@router.get("/historique")
def historique(_user: dict = Depends(get_current_user)):
    return _call(comptages_historiques, _user)


@router.post("/sources/representation-batch")
def representation_batch(body: RepresentationBatchBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: definir_niveau_sources(body.source_ids, body.niveau), _user)


@router.get("/plans/{plan_id}/publications/{revision_id}")
def publication_read(plan_id: int, revision_id: int, _user: dict = Depends(get_current_user)):
    return _call(lambda: lire_publication(plan_id, revision_id), _user)


@router.get("/plans/{plan_id}/publications/{revision_id}/restaurer")
def publication_restore_preview(
    plan_id: int,
    revision_id: int,
    write_version: int | None = Query(None),
    _user: dict = Depends(get_current_user),
):
    return _call(lambda: previsualiser_restauration(plan_id, revision_id, write_version), _user)


@router.post("/plans/{plan_id}/publications/{revision_id}/restaurer")
def publication_restore(plan_id: int, revision_id: int, body: RestorePublicationBody, user: dict = Depends(get_current_user)):
    return _call(
        lambda: restaurer_publication(plan_id, revision_id, body.confirm, _actor(user), body.write_version),
        user,
    )


@router.get("/plans/{plan_id}/etat")
def plan_state(plan_id: int, _user: dict = Depends(get_current_user)):
    return _call(lambda: analyser_plan_specifique(plan_id), _user)


@router.post("/plans/{plan_id}/supprimer")
def plan_delete(plan_id: int, body: RestorePublicationBody, user: dict = Depends(get_current_user)):
    return _call(lambda: supprimer_plan_specifique(plan_id, body.confirm, _actor(user)), user)


@router.post("/plans/{plan_id}/archiver")
def plan_archive(plan_id: int, body: RestorePublicationBody, user: dict = Depends(get_current_user)):
    return _call(lambda: archiver_plan_specifique(plan_id, body.confirm, _actor(user)), user)


@router.post("/plans/{plan_id}/reactiver")
def plan_reactivate(plan_id: int, body: RestorePublicationBody, user: dict = Depends(get_current_user)):
    return _call(lambda: reactiver_plan_specifique(plan_id, body.confirm, _actor(user)), user)


@router.get("/plans/{plan_id}/revision-generale/{revision_id}")
def general_revision_preview(plan_id: int, revision_id: int, _user: dict = Depends(get_current_user)):
    return _call(lambda: previsualiser_revision_generale(plan_id, revision_id), _user)


@router.post("/plans/{plan_id}/revision-generale")
def general_revision_change(plan_id: int, body: RevisionGeneraleBody, _user: dict = Depends(get_current_user)):
    return _call(
        lambda: changer_revision_generale(plan_id, body.revision_id, body.confirm, body.write_version),
        _user,
    )


@router.post("/plans/{plan_id}/revision-generale/preparer")
def general_revision_prepare(plan_id: int, body: RevisionGeneraleBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: preparer_association_revision_generale(plan_id, body.revision_id), _user)


@router.post("/plans/{plan_id}/revision-generale/valider")
def general_revision_validate(plan_id: int, body: RevisionGeneraleBody, user: dict = Depends(get_current_user)):
    return _call(
        lambda: valider_association_preparee(
            plan_id,
            body.revision_id,
            body.confirm,
            body.write_version,
            body.calques,
            body.calages,
            _actor(user),
        ),
        user,
    )


@router.get("/espaces/{espace_id}/export")
def export_espace(espace_id: int, _user: dict = Depends(get_current_user)):
    import json as json_lib

    payload = _call(lambda: exporter_projet(espace_id), _user)
    body = json_lib.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return Response(content=body.encode("utf-8"), media_type="application/json")


@router.post("/espaces/{espace_id}/renommer")
def rename_espace(espace_id: int, body: NomBody, user: dict = Depends(get_current_user)):
    return _call(lambda: renommer_espace_libre(espace_id, body.nom), user)


@router.post("/espaces/{espace_id}/supprimer")
def delete_espace(espace_id: int, body: RestorePublicationBody, user: dict = Depends(get_current_user)):
    return _call(lambda: supprimer_espace_libre(espace_id, body.confirm, _actor(user)), user)


@router.get("/symboles")
def symboles(_user: dict = Depends(get_current_user)):
    return _call(catalogue, _user)


@router.post("/plans/{plan_id}/reperes")
def repere_create(plan_id: int, body: RepereCreateBody, user: dict = Depends(get_current_user)):
    return _call(
        lambda: creer_repere(plan_id, body.nom, body.x, body.y, body.style, _actor(user), body.write_version),
        user,
    )


@router.post("/reperes/{repere_id}")
def repere_update(repere_id: int, body: RepereUpdateBody, user: dict = Depends(get_current_user)):
    return _call(
        lambda: modifier_repere(repere_id, body.model_dump(), _actor(user), body.write_version),
        user,
    )


@router.post("/reperes/{repere_id}/supprimer")
def repere_delete(repere_id: int, body: WriteVersionBody, _user: dict = Depends(get_current_user)):
    if body.plan_id is None:
        raise HTTPException(status_code=422, detail="Identité du plan de l'opération absente.")
    return _call(lambda: supprimer_repere(repere_id, body.write_version, body.plan_id), _user)


@router.post("/espaces/{espace_id}/reperes/annuler")
def repere_undo(espace_id: int, body: RepereUndoBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: annuler_operation_repere(espace_id, body.operation, body.write_version), _user)


@router.post("/espaces/{espace_id}/reperes/retablir")
def repere_redo(espace_id: int, body: RepereUndoBody, _user: dict = Depends(get_current_user)):
    return _call(lambda: retablir_operation_repere(espace_id, body.operation, body.write_version), _user)
