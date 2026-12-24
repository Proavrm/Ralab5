"""
api/intervention_campaigns.py
Compatibilité API pour la création / mise à jour des campagnes.
La persistance cible est la table unique `campagnes`.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from api.auth import get_current_user
from pydantic import BaseModel, Field

from app.core.database import ensure_ralab4_schema, get_db_path
from app.repositories.campaign_type_catalog_repository import CampaignTypeCatalogRepository
from app.services.intervention_campaign_service import (
    archive_campaign,
    delete_campaign,
    list_campaigns_for_demande,
)

router = APIRouter()
DB_PATH = get_db_path()
_catalog_repo = CampaignTypeCatalogRepository()


class CampaignTypeCatalogCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=32)
    label: str = Field(..., min_length=2, max_length=120)
    description: str = Field("")
    category: str = Field("")


class InterventionCampaignCreate(BaseModel):
    demande_id: int
    code: str = Field("")
    label: str = Field("Campagne")
    designation: str = Field("")
    zone_scope: str = Field("")
    temporalite: str = Field("")
    programme_specifique: str = Field("")
    nb_points_prevus: str = Field("")
    types_essais_prevus: str = Field("")
    notes: str = Field("")
    statut: str = Field("À cadrer")
    date_debut_prevue: str = Field("")
    date_fin_prevue: str = Field("")
    priorite: str = Field("Normale")
    responsable_technique: str = Field("")
    labo_code: str = Field("")
    attribue_a: str = Field("")
    criteres_controle: str = Field("")
    livrables_attendus: str = Field("")
    zone_type: str = Field("")
    comparison_group: str = Field("")
    pk_debut: str = Field("")
    pk_fin: str = Field("")
    voie: str = Field("")
    sens: str = Field("")
    cote: str = Field("")
    planche: str = Field("")
    longueur_ml: str = Field("")
    zone_transition: str = Field("")
    responsable_innovation: str = Field("")
    responsable_travaux: str = Field("")
    responsable_controle: str = Field("")
    responsable_suivi: str = Field("")
    intervention_plan: str = Field("")


class InterventionCampaignUpdate(BaseModel):
    code: Optional[str] = None
    label: Optional[str] = None
    designation: Optional[str] = None
    zone_scope: Optional[str] = None
    temporalite: Optional[str] = None
    programme_specifique: Optional[str] = None
    nb_points_prevus: Optional[str] = None
    types_essais_prevus: Optional[str] = None
    notes: Optional[str] = None
    statut: Optional[str] = None
    date_debut_prevue: Optional[str] = None
    date_fin_prevue: Optional[str] = None
    priorite: Optional[str] = None
    responsable_technique: Optional[str] = None
    attribue_a: Optional[str] = None
    criteres_controle: Optional[str] = None
    livrables_attendus: Optional[str] = None
    zone_type: Optional[str] = None
    comparison_group: Optional[str] = None
    pk_debut: Optional[str] = None
    pk_fin: Optional[str] = None
    voie: Optional[str] = None
    sens: Optional[str] = None
    cote: Optional[str] = None
    planche: Optional[str] = None
    longueur_ml: Optional[str] = None
    zone_transition: Optional[str] = None
    responsable_innovation: Optional[str] = None
    responsable_travaux: Optional[str] = None
    responsable_controle: Optional[str] = None
    responsable_suivi: Optional[str] = None
    intervention_plan: Optional[str] = None


def _conn():
    from app.core.database import connect_domain

    ensure_ralab4_schema()
    return connect_domain("core")


def _next_reference(conn: sqlite3.Connection, demande_id: int, labo_code: str) -> str:
    row = conn.execute("SELECT annee, labo_code FROM demandes WHERE id = ?", (demande_id,)).fetchone()
    annee = row["annee"] if row else datetime.now().year
    labo = str(labo_code or "").strip().upper()
    if not labo:
        raise HTTPException(400, "Laboratoire d'exécution manquant pour la campagne")
    prefix = f"{annee}-{labo}-C"
    rows = conn.execute("SELECT reference FROM campagnes WHERE reference LIKE ?", (f"{prefix}%",)).fetchall()
    numbers = []
    for row in rows:
        match = re.match(rf"^{re.escape(prefix)}(\d+)$", str(row["reference"] or ""))
        if match:
            numbers.append(int(match.group(1)))
    return f"{prefix}{max(numbers, default=0) + 1:03d}"


def _to_dict(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["uid"] = int(data.pop("id"))
    return data


def _default_date_debut_prevue(conn: sqlite3.Connection, demande_id: int, provided: str = "") -> str:
    if str(provided or "").strip():
        return str(provided).strip()[:10]
    row = conn.execute(
        """
        SELECT a.date_debut_travaux_prevue, dp.date_prevue
        FROM demandes d
        LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
        LEFT JOIN demande_preparations dp ON dp.demande_id = d.id
        WHERE d.id = ?
        LIMIT 1
        """,
        (demande_id,),
    ).fetchone()
    if not row:
        return ""
    for key in ("date_debut_travaux_prevue", "date_prevue"):
        value = str(row[key] or "").strip()[:10]
        if value:
            return value
    return ""


@router.post("", status_code=201)
def create_intervention_campaign(body: InterventionCampaignCreate, user: dict = Depends(get_current_user)):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _conn() as conn:
        demande = conn.execute("SELECT id FROM demandes WHERE id = ?", (body.demande_id,)).fetchone()
        if not demande:
            raise HTTPException(404, f"Demande #{body.demande_id} introuvable")
        from app.services.actor_identity import identification_http_error, load_actor
        from app.services.identification_codes import IdentificationError, executing_lab_for_user

        demande_lab_row = conn.execute(
            "SELECT labo_code FROM demandes WHERE id = ?",
            (body.demande_id,),
        ).fetchone()
        demande_lab = str((demande_lab_row["labo_code"] if demande_lab_row else "") or "")
        try:
            labo_code = executing_lab_for_user(
                conn,
                load_actor(user),
                body.labo_code,
                demande_lab=demande_lab,
                action_code="campaign_create",
            )
        except IdentificationError as exc:
            raise identification_http_error(exc) from exc
        reference = _next_reference(conn, body.demande_id, labo_code)
        date_debut_prevue = _default_date_debut_prevue(conn, body.demande_id, body.date_debut_prevue)
        conn.execute(
            """
            INSERT INTO campagnes (
                demande_id, reference, label, type_campagne, code, designation,
                zone_scope, temporalite, programme_specifique, nb_points_prevus,
                types_essais_prevus, date_debut_prevue, date_fin_prevue, priorite,
                responsable_technique, attribue_a, criteres_controle,
                livrables_attendus, zone_type, comparison_group, pk_debut, pk_fin,
                voie, sens, cote, planche, longueur_ml, zone_transition,
                responsable_innovation, responsable_travaux, responsable_controle,
                responsable_suivi, workflow_label, statut, notes, intervention_plan, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                body.demande_id,
                reference,
                body.label,
                body.code,
                body.code,
                body.designation,
                body.zone_scope,
                body.temporalite,
                body.programme_specifique,
                body.nb_points_prevus,
                body.types_essais_prevus,
                date_debut_prevue,
                body.date_fin_prevue,
                body.priorite,
                body.responsable_technique,
                body.attribue_a,
                body.criteres_controle,
                body.livrables_attendus,
                body.zone_type,
                body.comparison_group,
                body.pk_debut,
                body.pk_fin,
                body.voie,
                body.sens,
                body.cote,
                body.planche,
                body.longueur_ml,
                body.zone_transition,
                body.responsable_innovation,
                body.responsable_travaux,
                body.responsable_controle,
                body.responsable_suivi,
                'Affaire -> Demande -> Campagne -> Intervention',
                body.statut,
                body.notes,
                body.intervention_plan,
                now,
            ),
        )
        uid = conn.execute("SELECT lastval()").fetchone()[0]
        row = conn.execute("SELECT * FROM campagnes WHERE id = ?", (uid,)).fetchone()
    return _to_dict(row)


@router.get("")
def list_intervention_campaigns(demande_id: Optional[int] = Query(None)):
    if demande_id is not None:
        try:
            return list_campaigns_for_demande(int(demande_id))
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc

    with _conn() as conn:
        rows = conn.execute(
            """
            SELECT
                c.id,
                c.reference,
                c.label,
                c.code,
                c.designation,
                c.statut,
                c.demande_id,
                d.reference AS demande_reference,
                (
                    SELECT COUNT(*)
                    FROM interventions i
                    WHERE i.campagne_id = c.id
                ) AS intervention_count
            FROM campagnes c
            LEFT JOIN demandes d ON d.id = c.demande_id
            ORDER BY COALESCE(c.reference, ''), c.id DESC
            """
        ).fetchall()

    return [
        {
            "uid": int(row["id"]),
            "reference": row["reference"] or "",
            "label": row["label"] or "",
            "code": row["code"] or "",
            "designation": row["designation"] or "",
            "statut": row["statut"] or "",
            "demande_id": row["demande_id"],
            "demande_reference": row["demande_reference"] or "",
            "demande_uid": row["demande_id"],
            "intervention_count": int(row["intervention_count"] or 0),
        }
        for row in rows
    ]


@router.get("/catalog/types")
def list_campaign_type_catalog():
    return _catalog_repo.list_active()


@router.post("/catalog/types", status_code=201)
def create_campaign_type_catalog(body: CampaignTypeCatalogCreate):
    try:
        return _catalog_repo.create(
            code=body.code,
            label=body.label,
            description=body.description,
            category=body.category,
        )
    except ValueError as exc:
        message = str(exc)
        status = 409 if "existe déjà" in message else 400
        raise HTTPException(status, message) from exc


@router.get("/{uid}")
def get_intervention_campaign(uid: int):
    with _conn() as conn:
        row = conn.execute(
            """
            SELECT
                c.*,
                d.reference AS demande_reference
            FROM campagnes c
            LEFT JOIN demandes d ON d.id = c.demande_id
            WHERE c.id = ?
            """,
            (uid,),
        ).fetchone()
        if not row:
            raise HTTPException(404, f"Campagne #{uid} introuvable")

        interventions_rows = conn.execute(
            """
            SELECT
                i.id AS uid,
                i.reference,
                i.type_intervention,
                i.sujet,
                i.date_intervention,
                i.geotechnicien,
                i.technicien,
                i.statut,
                i.nature_reelle,
                i.zone
            FROM interventions i
            WHERE i.campagne_id = ?
            ORDER BY i.date_intervention DESC, i.id DESC
            """,
            (uid,),
        ).fetchall()

    payload = _to_dict(row)
    payload["interventions"] = [dict(item) for item in interventions_rows]
    payload["intervention_count"] = len(payload["interventions"])
    return payload


@router.delete("/{uid}")
def delete_intervention_campaign(uid: int):
    try:
        return delete_campaign(uid)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/{uid}/archive")
def archive_intervention_campaign(uid: int):
    try:
        return archive_campaign(uid)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.patch("/{uid}")
def patch_intervention_campaign(uid: int, body: InterventionCampaignUpdate):
    fields = {key: value for key, value in body.model_dump(exclude_unset=True).items() if value is not None}
    if "code" in fields:
        fields["type_campagne"] = fields["code"]
    if not fields:
        with _conn() as conn:
            row = conn.execute("SELECT * FROM campagnes WHERE id = ?", (uid,)).fetchone()
            if not row:
                raise HTTPException(404, f"Campagne #{uid} introuvable")
            return _to_dict(row)

    fields["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    clause = ", ".join(f"{key} = ?" for key in fields)
    with _conn() as conn:
        cur = conn.execute(f"UPDATE campagnes SET {clause} WHERE id = ?", list(fields.values()) + [uid])
        if not cur.rowcount:
            raise HTTPException(404, f"Campagne #{uid} introuvable")
        row = conn.execute("SELECT * FROM campagnes WHERE id = ?", (uid,)).fetchone()
    return _to_dict(row)
