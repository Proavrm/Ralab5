"""Routes API — Calculs de dimensionnement."""

from __future__ import annotations

from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from app.core.api_security import current_request_user_label
from app.models.calculs import (
    AlizeFromReferenceSchema,
    AlizePayloadUpdateSchema,
    CalculationCreateSchema,
    CalculationUpdateSchema,
    SpecialLoadMatrixSchema,
)
from app.services.alize_special_load_presets import GRID_SUGGESTIONS, special_load_presets
from app.repositories.calculs_repository import CalculsRepository

router = APIRouter()
_repo = CalculsRepository()


def _user() -> str:
    return current_request_user_label()


@router.get("/summary")
def get_summary(affaire_rst_id: Optional[int] = None):
    return _repo.summary(affaire_rst_id=affaire_rst_id)


@router.get("/calculations")
def list_calculations(
    type_calcul: Optional[str] = None,
    affaire_rst_id: Optional[int] = None,
    demande_id: Optional[int] = None,
    mission_id: Optional[int] = None,
    statut: Optional[str] = None,
    search: Optional[str] = None,
    sans_demande: bool = False,
):
    return _repo.list_calculations(
        type_calcul=type_calcul,
        affaire_rst_id=affaire_rst_id,
        demande_id=demande_id,
        mission_id=mission_id,
        statut=statut,
        search=search,
        sans_demande=sans_demande,
    )


@router.post("/calculations", status_code=201)
def create_calculation(body: CalculationCreateSchema):
    try:
        return _repo.create(body, user_name=_user())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/calculations/{calculation_id}")
def get_calculation(calculation_id: int):
    row = _repo.get(calculation_id)
    if not row:
        raise HTTPException(404, f"Calcul #{calculation_id} introuvable")
    return row


@router.patch("/calculations/{calculation_id}")
def update_calculation(calculation_id: int, body: CalculationUpdateSchema):
    try:
        row = _repo.update(calculation_id, body, user_name=_user())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not row:
        raise HTTPException(404, f"Calcul #{calculation_id} introuvable")
    return row


@router.delete("/calculations/{calculation_id}", status_code=204)
def delete_calculation(calculation_id: int):
    if not _repo.delete(calculation_id):
        raise HTTPException(404, f"Calcul #{calculation_id} introuvable")
    return Response(status_code=204)


@router.post("/calculations/{calculation_id}/duplicate", status_code=201)
def duplicate_calculation(calculation_id: int):
    try:
        row = _repo.duplicate(calculation_id, user_name=_user())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not row:
        raise HTTPException(404, f"Calcul #{calculation_id} introuvable")
    return row


@router.patch("/calculations/{calculation_id}/alize")
def update_alize(calculation_id: int, body: AlizePayloadUpdateSchema):
    row = _repo.update_alize(calculation_id, body, user_name=_user())
    if not row:
        raise HTTPException(404, f"Calcul Alizé #{calculation_id} introuvable")
    return row


@router.post("/calculations/{calculation_id}/alize/run-reglementaire")
def run_alize_reglementaire(calculation_id: int):
    """Etape 1 : NE + valeurs admissibles εt/εz (NF P98-086)."""
    try:
        row = _repo.run_reglementaire(calculation_id, user_name=_user())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not row:
        raise HTTPException(404, f"Calcul Alizé #{calculation_id} introuvable")
    return row


@router.post("/calculations/{calculation_id}/alize/run-mecanique")
def run_alize_mecanique(calculation_id: int):
    """Etape 2 : sollicitations mécaniques εt/εz (multicouche)."""
    try:
        row = _repo.run_mecanique(calculation_id, user_name=_user())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not row:
        raise HTTPException(404, f"Calcul Alizé #{calculation_id} introuvable")
    return row


@router.get("/special-load-presets")
def get_special_load_presets():
    """Scénarios de saisie. Ce ne sont pas des constantes du solveur."""
    return {"presets": special_load_presets(), "grid": GRID_SUGGESTIONS}


@router.post("/calculations/{calculation_id}/alize/run-special-load")
def run_alize_special_load(calculation_id: int):
    """Sollicitations mécaniques d'une charge spéciale multiroues. Pas d'admissible routier."""
    try:
        row = _repo.run_special_load(calculation_id, user_name=_user())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not row:
        raise HTTPException(404, f"Calcul Alizé #{calculation_id} introuvable")
    return row


@router.post("/calculations/{calculation_id}/alize/run-special-damage")
def run_alize_special_damage(calculation_id: int):
    """Dommage spatial de Miner. Pas de critère εz routier, pas de verdict de conformité."""
    try:
        row = _repo.run_special_damage(calculation_id, user_name=_user())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not row:
        raise HTTPException(404, f"Calcul Alizé #{calculation_id} introuvable")
    return row


@router.post("/calculations/{calculation_id}/alize/run-special-fatigue-matrix")
def run_alize_special_fatigue_matrix(calculation_id: int, body: SpecialLoadMatrixSchema):
    """Matrice d'épaisseurs avec dommage. La mécanique n'est pas relancée pour chaque f."""
    try:
        row = _repo.run_special_fatigue_matrix(
            calculation_id,
            gb_cm=body.gb_cm,
            gnt_cm=body.gnt_cm,
            variants=body.variants,
            user_name=_user(),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not row:
        raise HTTPException(404, f"Calcul Alizé #{calculation_id} introuvable")
    return row


@router.post("/calculations/{calculation_id}/alize/run-special-matrix")
def run_alize_special_matrix(calculation_id: int, body: SpecialLoadMatrixSchema):
    """Matrice d'épaisseurs. Résultat mécanique uniquement."""
    try:
        row = _repo.run_special_matrix(
            calculation_id,
            gb_cm=body.gb_cm,
            gnt_cm=body.gnt_cm,
            variants=body.variants,
            user_name=_user(),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not row:
        raise HTTPException(404, f"Calcul Alizé #{calculation_id} introuvable")
    return row


@router.post("/calculations/{calculation_id}/alize/run-gel")
def run_alize_gel(calculation_id: int):
    """Gel seul. Le calcul mécanique n'est pas relancé."""
    try:
        row = _repo.run_gel(calculation_id, user_name=_user())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not row:
        raise HTTPException(404, f"Calcul Alizé #{calculation_id} introuvable")
    return row


@router.post("/calculations/{calculation_id}/alize/run-complet")
def run_alize_complet(calculation_id: int):
    """Etape 1 + 2 : VA réglementaires puis sollicitations mécaniques."""
    try:
        row = _repo.run_complet(calculation_id, user_name=_user())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not row:
        raise HTTPException(404, f"Calcul Alizé #{calculation_id} introuvable")
    return row


@router.post("/calculations/{calculation_id}/apply-reference")
def apply_reference(calculation_id: int, body: AlizeFromReferenceSchema):
    row = _repo.apply_reference(
        calculation_id,
        body.ref_etude_id,
        user_name=_user(),
        replace_existing=body.replace_existing,
    )
    if not row:
        raise HTTPException(404, "Calcul ou référence introuvable")
    return row


def _alize_fiche_response(calculation_id: int, *, inline: bool) -> Response:
    detail = _repo.get(calculation_id)
    if not detail:
        raise HTTPException(404, f"Calcul #{calculation_id} introuvable")
    if (detail.type_calcul or "") not in {"", "alize"}:
        raise HTTPException(400, f"Le calcul #{calculation_id} n'est pas une fiche Alizé")
    pdf = _repo.build_fiche_pdf(calculation_id)
    if not pdf:
        raise HTTPException(404, f"Calcul #{calculation_id} introuvable")
    from app.services.alize_fiche_export import build_fiche_export_basename

    basename = build_fiche_export_basename(detail)
    filename = f"{basename}.pdf"
    ascii_name = "".join(
        ch if 32 <= ord(ch) < 127 and ch not in '\\/"' else "-" for ch in basename
    ).strip("-.") or f"calcul_{calculation_id}"
    disposition = "inline" if inline else "attachment"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'{disposition}; filename="{ascii_name}.pdf"; '
                f"filename*=UTF-8''{quote(filename)}"
            )
        },
    )


@router.get("/calculations/{calculation_id}/fiche")
def get_fiche(calculation_id: int):
    """Visualisation : le même PDF NGE que l'export, sans réécrire le calcul."""
    return _alize_fiche_response(calculation_id, inline=True)


@router.get("/calculations/{calculation_id}/fiche.pdf")
def get_fiche_pdf(calculation_id: int, inline: int = 0):
    return _alize_fiche_response(calculation_id, inline=bool(inline))


@router.get("/fiches.pdf")
def get_fiches_pdf(ids: str = Query(..., description="Identifiants séparés par des virgules")):
    """Export groupé en lecture seule. Indépendant du statut et de l'indicateur retenu."""
    parsed: list[int] = []
    for part in str(ids or "").split(","):
        part = part.strip()
        if not part:
            continue
        if not part.isdigit():
            raise HTTPException(400, f"Identifiant invalide : {part}")
        parsed.append(int(part))
    if not parsed:
        raise HTTPException(400, "Aucun calcul sélectionné")
    if len(parsed) > 40:
        raise HTTPException(400, "Sélection trop longue")
    details = []
    for calculation_id in parsed:
        detail = _repo.get(calculation_id)
        if not detail:
            raise HTTPException(404, f"Calcul #{calculation_id} introuvable")
        if (detail.type_calcul or "") not in {"", "alize"}:
            raise HTTPException(400, f"Le calcul #{calculation_id} n'est pas une fiche Alizé")
        details.append(detail)
    from app.services.alize_fiche_export import build_fiches_pdf_bytes

    pdf = build_fiches_pdf_bytes(details)
    filename = "fiches-alize.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/catalogs/alize")
def get_alize_catalogs():
    return _repo.alize_catalogs()


@router.get("/references/alize")
def search_alize_references(search: Optional[str] = None, limit: int = 50):
    return _repo.search_ref_etudes(search=search or "", limit=min(limit, 200))


@router.get("/references/alize/{ref_etude_id}")
def get_alize_reference(ref_etude_id: int):
    row = _repo.get_ref_etude(ref_etude_id)
    if not row:
        raise HTTPException(404, f"Référence Alizé #{ref_etude_id} introuvable")
    return row


@router.post("/references/alize/{ref_etude_id}/create-calculation", status_code=201)
def create_calculation_from_reference(
    ref_etude_id: int,
    nom_calcul: Optional[str] = None,
    affaire_rst_id: Optional[int] = None,
    demande_id: Optional[int] = None,
):
    try:
        row = _repo.create_from_reference(
            ref_etude_id,
            nom_calcul=nom_calcul or "",
            affaire_rst_id=affaire_rst_id,
            demande_id=demande_id,
            user_name=_user(),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not row:
        raise HTTPException(404, f"Référence Alizé #{ref_etude_id} introuvable")
    return row
