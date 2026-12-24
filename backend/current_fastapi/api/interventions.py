"""
api/interventions.py — RaLab4
GET    /api/interventions?demande_id=X&annee=YYYY&labo_code=SP
GET    /api/interventions/{uid}
POST   /api/interventions
PUT    /api/interventions/{uid}
DELETE /api/interventions/{uid}
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import date, datetime
from typing import Optional

from app.core.database import ensure_ralab4_schema, get_db_path
from app.repositories.intervention_type_catalog_repository import InterventionTypeCatalogRepository
from app.services.work_assignment_service import sync_intervention_assignment
from app.services.affaire_contact_service import AffaireContactService
from app.services.essai_lifecycle import record_preparation_change
from app.services.fiche_consultation import (
    intervention_counters,
    present_laboratoire_essai,
    present_terrain_feuille,
)
from app.services.temporal_coherence import coherence_ecarts
from api.auth import get_current_user
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

router = APIRouter()
DB_PATH = get_db_path()
_intervention_type_repo = InterventionTypeCatalogRepository()


_contacts = AffaireContactService()


def _sync_affaire_contact_from_intervention(conn: sqlite3.Connection, intervention_id: int) -> None:
    row = conn.execute(
        """
        SELECT i.reference, i.observations, d.affaire_rst_id
        FROM interventions i
        LEFT JOIN demandes d ON d.id = i.demande_id
        WHERE i.id = ?
        """,
        (int(intervention_id),),
    ).fetchone()
    if not row or not row["affaire_rst_id"]:
        return
    _contacts.record_from_intervention(
        conn,
        affaire_rst_id=int(row["affaire_rst_id"]),
        observations_raw=row["observations"],
        intervention_id=int(intervention_id),
        intervention_reference=str(row["reference"] or ""),
    )


class InterventionTypeCatalogCreate(BaseModel):
    label: str = Field(..., min_length=2, max_length=160)
    code: str = Field("", max_length=32)
    description: str = Field("")
    category: str = Field("")


TYPES = [
    "Visite de contrôle", "Auscultation", "Levé topographique", "Prélèvement",
    "Inspection géotechnique", "Essai in situ", "Réunion de chantier", "Autre",
]
STATUTS = ["Planifiée", "En cours", "Réalisée", "Annulée"]
NOTE_TECHNIQUE_STATUTS = [
    "Planifiée",
    "En rédaction",
    "En validation",
    "Envoyée",
    "Clôturée",
    "Annulée",
]
ALERTES = ["Aucun", "Faible", "Moyen", "Élevé", "Critique"]
DEFAULT_NATURE_REELLE = "Intervention"
NOTE_TECHNIQUE_NATURE = "Note technique"
NOTE_TECHNIQUE_TYPE = "Note technique"


def _normalized_status(value: str | None) -> str:
    return (
        str(value or "")
        .strip()
        .lower()
        .replace("é", "e")
        .replace("è", "e")
        .replace("ê", "e")
        .replace("à", "a")
    )


def _requires_technicien(status_value: str | None) -> bool:
    normalized = _normalized_status(status_value)
    return normalized in {"en cours", "realisee"}


class InterventionCreate(BaseModel):
    demande_id: int
    campaign_id: Optional[int] = Field(None)
    campagne_id: Optional[int] = Field(None)
    type_intervention: str = Field("Visite de contrôle")
    sujet: str = Field("")
    date_intervention: date = Field(default_factory=date.today)
    date_fin: Optional[date] = Field(None)
    date_envoi: Optional[date] = Field(None)
    duree_heures: Optional[float] = Field(None)
    geotechnicien: str = Field("")
    technicien: str = Field("")
    observations: str = Field("")
    anomalie_detectee: bool = Field(False)
    niveau_alerte: str = Field("Aucun")
    pv_ref: str = Field("")
    rapport_ref: str = Field("")
    photos_dossier: str = Field("")
    statut: str = Field("Planifiée")
    finalite: str = Field("")
    zone: str = Field("")
    heure_debut: str = Field("")
    heure_fin: str = Field("")
    labo_code: str = Field("")


class InterventionUpdate(BaseModel):
    campaign_id: Optional[int] = None
    campagne_id: Optional[int] = None
    type_intervention: Optional[str] = None
    sujet: Optional[str] = None
    date_intervention: Optional[date] = None
    date_fin: Optional[date] = None
    date_envoi: Optional[date] = None
    duree_heures: Optional[float] = None
    geotechnicien: Optional[str] = None
    technicien: Optional[str] = None
    observations: Optional[str] = None
    anomalie_detectee: Optional[bool] = None
    niveau_alerte: Optional[str] = None
    pv_ref: Optional[str] = None
    rapport_ref: Optional[str] = None
    photos_dossier: Optional[str] = None
    statut: Optional[str] = None
    finalite: Optional[str] = None
    zone: Optional[str] = None
    heure_debut: Optional[str] = None
    heure_fin: Optional[str] = None
    date_debut_reelle: Optional[date] = None
    heure_debut_reelle: Optional[str] = None
    date_fin_reelle: Optional[date] = None
    heure_fin_reelle: Optional[str] = None
    motif: Optional[str] = None

    @field_validator("date_debut_reelle", "date_fin_reelle", "date_intervention", "date_fin", mode="before")
    @classmethod
    def _blank_date(cls, value):
        if value == "":
            return None
        return value


def _fmt_optional_date(value: date | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    text = str(value or "").strip()
    return text or None


def _apply_date_fields(fields: dict) -> None:
    for key in ("date_intervention", "date_fin", "date_envoi", "date_debut_reelle", "date_fin_reelle"):
        if key not in fields:
            continue
        value = fields[key]
        if value is None or value == "":
            fields[key] = None if key != "date_envoi" else ""
        elif isinstance(value, date):
            fields[key] = value.isoformat()
    for key in ("heure_debut", "heure_fin", "heure_debut_reelle", "heure_fin_reelle"):
        if key in fields and not str(fields.get(key) or "").strip():
            fields[key] = None


def _conn():
    from app.core.database import connect_domain

    ensure_ralab4_schema()
    return connect_domain("core")


def _resolve_campaign_id(conn: sqlite3.Connection, campaign_id: Optional[int], demande_id: int) -> Optional[int]:
    if not campaign_id:
        return None
    row = conn.execute("SELECT id, demande_id FROM campagnes WHERE id = ?", (campaign_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"Campagne #{campaign_id} introuvable")
    if int(row["demande_id"] or 0) != int(demande_id):
        raise HTTPException(400, "La campagne sélectionnée n'appartient pas à cette demande")
    return int(row["id"])


def _enabled_module_codes(conn: sqlite3.Connection, demande_id: int) -> set[str]:
    rows = conn.execute(
        "SELECT module_code FROM demande_enabled_modules WHERE demande_id = ? AND is_enabled = 1",
        (demande_id,),
    ).fetchall()
    return {str(row["module_code"]) for row in rows}


def _is_note_technique_type(type_intervention: str | None) -> bool:
    normalized = _normalized_status(type_intervention).replace("_", " ")
    return normalized == "note technique" or "note technique" in normalized


def _interventions_enabled(conn: sqlite3.Connection, demande_id: int) -> bool:
    return "interventions" in _enabled_module_codes(conn, demande_id)


def _note_technique_modules_enabled(conn: sqlite3.Connection, demande_id: int) -> bool:
    codes = _enabled_module_codes(conn, demande_id)
    return bool(codes & {"g3", "etude_technique", "interventions"})


def _is_note_technique_record(type_intervention: str | None, nature_reelle: str | None = None) -> bool:
    if _is_note_technique_type(type_intervention):
        return True
    return "note technique" in str(nature_reelle or "").lower()


def _ensure_note_technique_module(conn: sqlite3.Connection, demande_id: int) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        """
        INSERT INTO demande_enabled_modules
        (demande_id, module_code, is_enabled, created_at, updated_at)
        VALUES (?, 'etude_technique', 0, ?, ?)
        ON CONFLICT DO NOTHING
        """,
        (demande_id, now, now),
    )
    conn.execute(
        """
        UPDATE demande_enabled_modules
        SET is_enabled = 1, updated_at = ?
        WHERE demande_id = ? AND module_code = 'etude_technique'
        """,
        (now, demande_id),
    )


def _require_interventions_enabled(conn: sqlite3.Connection, demande_id: int):
    if not _interventions_enabled(conn, demande_id):
        raise HTTPException(403, "Le module Interventions terrain n'est pas activé sur cette demande")


def _require_intervention_create(conn: sqlite3.Connection, demande_id: int, type_intervention: str | None):
    if _is_note_technique_type(type_intervention):
        if _note_technique_modules_enabled(conn, demande_id):
            return
        _ensure_note_technique_module(conn, demande_id)
        return


def _require_intervention_access(conn: sqlite3.Connection, row: sqlite3.Row):
    return


def _demande_id_for_intervention(conn: sqlite3.Connection, uid: int) -> Optional[int]:
    row = conn.execute("SELECT demande_id FROM interventions WHERE id = ?", (uid,)).fetchone()
    return int(row["demande_id"]) if row else None


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    from app.core.domain_connection import table_columns

    return table_columns(conn, table_name)


def _demande_ref_context(conn: sqlite3.Connection, demande_id: int) -> tuple[int, str, str]:
    row = conn.execute(
        """
        SELECT d.annee, d.labo_code, a.region, a.reference AS affaire_reference
        FROM demandes d
        LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
        WHERE d.id = ?
        """,
        (demande_id,),
    ).fetchone()
    annee = int(row["annee"]) if row and row["annee"] else datetime.now().year
    labo = str(row["labo_code"] or "").strip().upper() if row else ""
    region = str(row["region"] or "").strip().upper() if row else ""
    if not region and row and row["affaire_reference"]:
        match = re.match(r"^\d+-([A-Z0-9]+)-", str(row["affaire_reference"]))
        if match:
            region = match.group(1).upper()
    if not region:
        region = "RA"
    return annee, region, labo


def _next_ref(conn, demande_id: int, labo_code: str) -> tuple[str, int, str, int]:
    from app.services.intervention_reference_service import next_intervention_reference

    annee, _, _ = _demande_ref_context(conn, demande_id)
    return next_intervention_reference(conn, annee, labo_code)


def _next_nt_ref(conn, demande_id: int) -> tuple[str, int, str, int]:
    annee, region, labo = _demande_ref_context(conn, demande_id)
    prefix = f"{annee}-{region}-NT"
    rows = conn.execute("SELECT reference FROM interventions WHERE reference LIKE ?", (f"{prefix}%",)).fetchall()
    nums = []
    for row in rows:
        match = re.match(rf"^{re.escape(prefix)}(\d+)$", row[0])
        if match:
            nums.append(int(match.group(1)))
    number = max(nums, default=0) + 1
    return f"{prefix}{number:04d}", annee, labo, number


def _extract_obs_metadata(observations: str) -> tuple[str, str]:
    if not isinstance(observations, str):
        return "", ""
    raw = observations.strip()
    if not raw or not raw.startswith("{"):
        return "", ""
    try:
        payload = json.loads(raw)
    except Exception:
        return "", ""
    essai_code = str(payload.get("essai_code") or payload.get("code_essai") or payload.get("source_essai_code") or "").strip()
    essai_label = str(payload.get("essai_label") or payload.get("label") or payload.get("libelle") or "").strip()
    return essai_code, essai_label


def _row_to_dict(row) -> dict:
    data = dict(row)
    data["uid"] = data.pop("id")
    if "date_debut_prevue" in data:
        data["date_intervention"] = data.get("date_debut_prevue") or ""
        data["date_fin"] = data.get("date_fin_prevue") or ""
        data["heure_debut"] = data.get("heure_debut_prevue") or ""
        data["heure_fin"] = data.get("heure_fin_prevue") or ""
        data["date_debut_reelle"] = data.get("date_debut_reelle") or ""
        data["heure_debut_reelle"] = data.get("heure_debut_reelle") or ""
        data["date_fin_reelle"] = data.get("date_fin_reelle") or ""
        data["heure_fin_reelle"] = data.get("heure_fin_reelle") or ""
    essai_code, essai_label = _extract_obs_metadata(data.get("observations") or "")
    data["essai_code"] = essai_code
    data["code_essai"] = essai_code
    data["essai_label"] = essai_label
    data["campaign_id"] = data.get("campagne_id")
    data["intervention_reelle_id"] = data["uid"]
    data["intervention_reelle_reference"] = data.get("reference") or ""
    data["is_demande_scope"] = (
        data.get("campagne_id") in (None, "")
        and (
            _is_note_technique_type(data.get("type_intervention"))
            or str(data.get("nature_reelle") or "").strip().lower() == "note technique"
        )
    )
    return data


def _base_select() -> str:
    return """
        SELECT
            i.*,
            COALESCE(c.code, '') AS campaign_code,
            COALESCE(c.reference, '') AS campaign_ref,
            COALESCE(c.label, '') AS campaign_label,
            COALESCE(c.designation, '') AS campaign_designation,
            COALESCE(c.zone_scope, '') AS campaign_zone,
            COALESCE(c.criteres_controle, '') AS campaign_criteres,
            COALESCE(c.types_essais_prevus, '') AS campaign_essais,
            d.id AS demande_id,
            d.reference AS demande_ref,
            d.reference AS demande_reference,
            d.affaire_rst_id AS affaire_rst_id,
            a.reference AS affaire_ref,
            a.reference AS affaire_reference,
            a.client AS client,
            a.chantier AS chantier,
            a.site AS site
        FROM interventions i
        LEFT JOIN campagnes c ON c.id = i.campagne_id
        JOIN demandes d ON d.id = i.demande_id
        LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
    """


@router.get("")
def list_interventions(
    demande_id: Optional[int] = Query(None),
    campagne_id: Optional[int] = Query(None),
    campaign_id: Optional[int] = Query(None),
    annee: Optional[int] = Query(None),
    labo_code: Optional[str] = Query(None),
    statut: Optional[str] = Query(None),
    user: dict = Depends(get_current_user),
):
    with _conn() as conn:
        sql = _base_select() + " WHERE 1=1"
        params = []
        if demande_id:
            sql += " AND i.demande_id = ?"
            params.append(demande_id)
        resolved_campaign_id = campagne_id if campagne_id is not None else campaign_id
        if resolved_campaign_id is not None:
            sql += " AND i.campagne_id = ?"
            params.append(resolved_campaign_id)
        if annee is not None:
            sql += " AND COALESCE(NULLIF(substr(COALESCE(i.date_intervention, ''), 1, 4), ''), CAST(i.annee AS TEXT)) = ?"
            params.append(str(annee))
        if labo_code:
            sql += " AND i.labo_code = ?"
            params.append(labo_code)
        if statut:
            sql += " AND i.statut = ?"
            params.append(statut)
        sql += " ORDER BY i.date_intervention DESC, i.id DESC"
        rows = conn.execute(sql, params).fetchall()
    from app.services.operational_access import filter_rows_by_lab

    return filter_rows_by_lab(user, [_row_to_dict(row) for row in rows])


@router.get("/catalog/types")
def list_intervention_type_catalog():
    return _intervention_type_repo.list_active()


@router.post("/catalog/types", status_code=201)
def create_intervention_type_catalog(body: InterventionTypeCatalogCreate):
    try:
        return _intervention_type_repo.create(
            label=body.label,
            code=body.code,
            description=body.description,
            category=body.category,
        )
    except ValueError as exc:
        message = str(exc)
        status = 409 if "existe déjà" in message else 400
        raise HTTPException(status, message) from exc


@router.get("/meta")
def meta():
    return {
        "types": TYPES,
        "statuts": STATUTS,
        "note_technique_statuts": NOTE_TECHNIQUE_STATUTS,
        "alertes": ALERTES,
    }


@router.get("/{uid}")
def get_intervention(uid: int, user: dict = Depends(get_current_user)):
    with _conn() as conn:
        row = conn.execute(_base_select() + " WHERE i.id = ?", (uid,)).fetchone()
        if not row:
            raise HTTPException(404, f"Intervention #{uid} introuvable")
        _require_intervention_access(conn, row)
    from app.services.operational_access import require_operational_action

    payload = _row_to_dict(row)
    if isinstance(user, dict):
        require_operational_action(user, "view", labo_code=payload.get("labo_code"))
    return payload


def _linked_prelevements(
    conn: sqlite3.Connection,
    intervention_uid: int,
    direct_prelevement_id: Optional[int],
    *,
    point_ids: list[int],
    couche_ids: list[int],
) -> list[dict]:
    prelevement_ids: set[int] = set()
    if direct_prelevement_id:
        prelevement_ids.add(int(direct_prelevement_id))

    rows_by_intervention = conn.execute(
        "SELECT id FROM prelevements WHERE intervention_id = ?",
        (intervention_uid,),
    ).fetchall()
    for row in rows_by_intervention:
        prelevement_ids.add(int(row["id"]))

    prelevements_cols = _table_columns(conn, "prelevements")
    if "point_terrain_id" in prelevements_cols and point_ids:
        placeholders = ",".join("?" for _ in point_ids)
        point_rows = conn.execute(
            f"SELECT id FROM prelevements WHERE point_terrain_id IN ({placeholders})",
            tuple(point_ids),
        ).fetchall()
        for row in point_rows:
            prelevement_ids.add(int(row["id"]))

    if "sondage_couche_id" in prelevements_cols and couche_ids:
        placeholders = ",".join("?" for _ in couche_ids)
        couche_rows = conn.execute(
            f"SELECT id FROM prelevements WHERE sondage_couche_id IN ({placeholders})",
            tuple(couche_ids),
        ).fetchall()
        for row in couche_rows:
            prelevement_ids.add(int(row["id"]))

    if not prelevement_ids:
        return []

    placeholders = ",".join("?" for _ in prelevement_ids)
    prelevements_cols = _table_columns(conn, "prelevements")
    point_col_sql = "p.point_terrain_id" if "point_terrain_id" in prelevements_cols else "NULL"
    couche_col_sql = "p.sondage_couche_id" if "sondage_couche_id" in prelevements_cols else "NULL"

    rows = conn.execute(
        f"""
        SELECT
            p.id,
            p.reference,
            p.description,
            p.quantite,
            p.zone,
            p.materiau,
            p.statut,
            p.intervention_id,
            {point_col_sql} AS point_terrain_id,
            {couche_col_sql} AS sondage_couche_id,
            COALESCE(ec.echantillon_count, 0) AS echantillon_count,
            COALESCE(es.essai_count, 0) AS essai_count
        FROM prelevements p
        LEFT JOIN (
            SELECT prelevement_id, COUNT(*) AS echantillon_count
            FROM echantillons
            WHERE prelevement_id IS NOT NULL
            GROUP BY prelevement_id
        ) ec ON ec.prelevement_id = p.id
        LEFT JOIN (
            SELECT ech.prelevement_id AS prelevement_id, COUNT(e.id) AS essai_count
            FROM echantillons ech
            LEFT JOIN essais e ON e.echantillon_id = ech.id
            WHERE ech.prelevement_id IS NOT NULL
            GROUP BY ech.prelevement_id
        ) es ON es.prelevement_id = p.id
        WHERE p.id IN ({placeholders})
        ORDER BY p.id DESC
        """,
        tuple(prelevement_ids),
    ).fetchall()

    return [
        {
            "uid": int(row["id"]),
            "reference": row["reference"] or "",
            "description": row["description"] or "",
            "quantite": row["quantite"] or "",
            "zone": row["zone"] or "",
            "materiau": row["materiau"] or "",
            "statut": row["statut"] or "",
            "intervention_id": row["intervention_id"],
            "intervention_reelle_id": row["intervention_id"],
            "point_terrain_id": row["point_terrain_id"],
            "sondage_couche_id": row["sondage_couche_id"],
            "echantillon_count": int(row["echantillon_count"] or 0),
            "essai_count": int(row["essai_count"] or 0),
        }
        for row in rows
    ]


def _linked_echantillons(conn: sqlite3.Connection, intervention_uid: int, prelevements: list[dict]) -> list[dict]:
    prelevement_ids = [int(item["uid"]) for item in prelevements if item.get("uid") is not None]
    params: list[object] = [intervention_uid]
    where = "ech.intervention_id = ?"
    if prelevement_ids:
        placeholders = ",".join("?" for _ in prelevement_ids)
        where += f" OR ech.prelevement_id IN ({placeholders})"
        params.extend(prelevement_ids)

    rows = conn.execute(
        f"""
        SELECT
            ech.id,
            ech.reference,
            ech.designation,
            ech.localisation,
            ech.statut,
            ech.prelevement_id,
            ech.intervention_id,
            COALESCE((SELECT COUNT(*) FROM essais es WHERE es.echantillon_id = ech.id), 0) AS essai_count
        FROM echantillons ech
        WHERE {where}
        ORDER BY ech.id DESC
        """,
        tuple(params),
    ).fetchall()

    return [
        {
            "uid": int(row["id"]),
            "reference": row["reference"] or "",
            "designation": row["designation"] or "",
            "localisation": row["localisation"] or "",
            "statut": row["statut"] or "",
            "prelevement_id": row["prelevement_id"],
            "intervention_id": row["intervention_id"],
            "intervention_reelle_id": row["intervention_id"],
            "essai_count": int(row["essai_count"] or 0),
        }
        for row in rows
    ]


def _linked_essais(conn: sqlite3.Connection, intervention_uid: int, echantillons: list[dict]) -> list[dict]:
    echantillon_ids = [int(item["uid"]) for item in echantillons if item.get("uid") is not None]
    params: list[object] = [intervention_uid]
    where = "e.intervention_id = ?"
    if echantillon_ids:
        placeholders = ",".join("?" for _ in echantillon_ids)
        where += f" OR e.echantillon_id IN ({placeholders})"
        params.extend(echantillon_ids)

    rows = conn.execute(
        f"""
        SELECT
            e.id,
            COALESCE(NULLIF(e.source_label, ''), NULLIF(e.type_essai, ''), NULLIF(e.essai_code, ''), '') AS reference,
            e.essai_code,
            e.type_essai,
            e.statut,
            e.intervention_id,
            e.echantillon_id,
            e.source_label,
            e.date_debut,
            e.date_fin,
            e.created_at,
            e.updated_at,
            e.operateur,
            e.resultats,
            e.resultat_principal,
            e.resultat_unite,
            e.resultat_label
        FROM essais e
        WHERE ({where})
        ORDER BY e.id DESC
        """,
        tuple(params),
    ).fetchall()

    built = [
        {
            "uid": int(row["id"]),
            "reference": row["reference"] or "",
            "essai_code": row["essai_code"] or "",
            "code_essai": row["essai_code"] or "",
            "type_essai": row["type_essai"] or "",
            "statut": row["statut"] or "",
            "intervention_id": row["intervention_id"],
            "intervention_reelle_id": row["intervention_id"],
            "echantillon_id": row["echantillon_id"],
            "source_label": row["source_label"] or "",
            "resultat_principal": row["resultat_principal"],
            "resultat_unite": row["resultat_unite"] or "",
            "resultat_label": row["resultat_label"] or "",
            "date_debut": row["date_debut"] or "",
            "date_fin": row["date_fin"] or "",
            "created_at": row["created_at"] or "",
            "updated_at": row["updated_at"] or "",
            "operateur": row["operateur"] or "",
            "resultats": row["resultats"] or "",
        }
        for row in rows
    ]
    return [present_laboratoire_essai(item) for item in built]


def _linked_feuilles_terrain(conn: sqlite3.Connection, intervention_uid: int) -> list[dict]:
    rows = conn.execute(
        """
        SELECT
            f.id,
            f.serie_id,
            f.reference,
            f.code_feuille,
            f.label,
            f.date_feuille,
            f.created_at,
            f.updated_at,
            f.statut,
            f.operateur,
            f.resultats_json,
            f.resultat_principal,
            f.resultat_unite,
            f.resultat_label,
            f.intervention_id,
            COALESCE((
                SELECT COUNT(*)
                FROM points_terrain pt
                WHERE pt.serie_id = f.serie_id
            ), 0) AS points_count
        FROM feuilles_terrain f
        WHERE f.intervention_id = ?
        ORDER BY f.id DESC
        """,
        (intervention_uid,),
    ).fetchall()

    built = [
        {
            "uid": int(row["id"]),
            "serie_id": row["serie_id"],
            "reference": row["reference"] or "",
            "code_feuille": row["code_feuille"] or "",
            "label": row["label"] or "",
            "date_feuille": row["date_feuille"] or "",
            "created_at": row["created_at"] or "",
            "updated_at": row["updated_at"] or "",
            "statut": row["statut"] or "",
            "operateur": row["operateur"] or "",
            "resultats_json": row["resultats_json"] or "",
            "resultat_principal": row["resultat_principal"],
            "resultat_unite": row["resultat_unite"] or "",
            "resultat_label": row["resultat_label"] or "",
            "intervention_id": row["intervention_id"],
            "intervention_reelle_id": row["intervention_id"],
            "points_count": int(row["points_count"] or 0),
        }
        for row in rows
    ]
    from app.services.pmt_relational import hydrate_feuille_rows

    return [present_terrain_feuille(item) for item in hydrate_feuille_rows(conn, built)]


def _support_scope(campagne_id: Optional[int], intervention_id: Optional[int]) -> str:
    if intervention_id:
        return 'intervention'
    if campagne_id:
        return 'campagne'
    return 'demande'


def _support_origin_label(scope: str, reference: str, uid: Optional[int]) -> str:
    fallback = f'#{uid}' if uid else ''
    if scope == 'intervention':
        return f'Intervention {reference or fallback}'.strip()
    if scope == 'campagne':
        return f'Campagne {reference or fallback}'.strip()
    return f'Demande {reference or fallback}'.strip()


def _support_scope_for_current(
    current_intervention_uid: int,
    current_campagne_id: Optional[int],
    item_campagne_id: Optional[int],
    item_intervention_id: Optional[int],
) -> str:
    if item_intervention_id and int(item_intervention_id) == int(current_intervention_uid):
        return 'intervention'
    if current_campagne_id and item_campagne_id and int(item_campagne_id) == int(current_campagne_id):
        return 'campagne'
    return _support_scope(item_campagne_id, item_intervention_id)


def _linked_plans_implantation(
    conn: sqlite3.Connection,
    intervention_uid: int,
    demande_id: int,
    campagne_id: Optional[int],
) -> list[dict]:
    rows = conn.execute(
        '''
        SELECT
            p.id,
            p.reference,
            p.titre,
            p.date_plan,
            p.statut,
            p.demande_id,
            p.campagne_id,
            p.intervention_id,
            d.reference AS demande_reference,
            c.reference AS campagne_reference,
            owner.reference AS owner_intervention_reference,
            COALESCE((
                SELECT COUNT(*)
                FROM plan_implantation_points pip
                WHERE pip.plan_implantation_id = p.id
            ), 0) AS points_count
        FROM plans_implantation p
        LEFT JOIN demandes d ON d.id = p.demande_id
        LEFT JOIN campagnes c ON c.id = p.campagne_id
        LEFT JOIN interventions owner ON owner.id = p.intervention_id
        WHERE p.demande_id = ?
        AND p.intervention_id = ?
        ORDER BY
            p.id DESC
        ''',
        (
            demande_id,
            intervention_uid,
        ),
    ).fetchall()

    result: list[dict] = []
    for row in rows:
        scope = _support_scope_for_current(intervention_uid, campagne_id, row['campagne_id'], row['intervention_id'])
        origin_ref = row['owner_intervention_reference'] if scope == 'intervention' else (
            row['campagne_reference'] if scope == 'campagne' else row['demande_reference']
        )
        origin_uid = row['intervention_id'] if scope == 'intervention' else (row['campagne_id'] if scope == 'campagne' else row['demande_id'])
        result.append({
            'uid': int(row['id']),
            'reference': row['reference'] or '',
            'titre': row['titre'] or '',
            'date_plan': row['date_plan'] or '',
            'statut': row['statut'] or '',
            'demande_id': row['demande_id'],
            'campagne_id': row['campagne_id'],
            'intervention_id': row['intervention_id'],
            'ownership_scope': scope,
            'ownership_origin_label': _support_origin_label(scope, origin_ref or '', origin_uid),
            'is_owner_intervention': int(row['intervention_id'] or 0) == int(intervention_uid),
            'points_count': int(row['points_count'] or 0),
        })
    return result


def _linked_nivellements(
    conn: sqlite3.Connection,
    intervention_uid: int,
    demande_id: int,
    campagne_id: Optional[int],
) -> list[dict]:
    rows = conn.execute(
        '''
        SELECT
            n.id,
            n.reference,
            n.titre,
            n.date_releve,
            n.statut,
            n.demande_id,
            n.campagne_id,
            n.intervention_id,
            d.reference AS demande_reference,
            c.reference AS campagne_reference,
            owner.reference AS owner_intervention_reference,
            COALESCE((
                SELECT COUNT(DISTINCT pt.id)
                FROM points_terrain pt
                LEFT JOIN series_essais_terrain st ON st.id = pt.serie_id
                LEFT JOIN feuilles_terrain ft ON ft.serie_id = st.id
                WHERE COALESCE(pt.intervention_id, st.intervention_id, ft.intervention_id) = n.intervention_id
            ), 0) AS points_count
        FROM nivellements n
        LEFT JOIN demandes d ON d.id = n.demande_id
        LEFT JOIN campagnes c ON c.id = n.campagne_id
        LEFT JOIN interventions owner ON owner.id = n.intervention_id
        WHERE n.demande_id = ?
        AND n.intervention_id = ?
        ORDER BY
            n.id DESC
        ''',
        (
            demande_id,
            intervention_uid,
        ),
    ).fetchall()

    result: list[dict] = []
    for row in rows:
        scope = _support_scope_for_current(intervention_uid, campagne_id, row['campagne_id'], row['intervention_id'])
        origin_ref = row['owner_intervention_reference'] if scope == 'intervention' else (
            row['campagne_reference'] if scope == 'campagne' else row['demande_reference']
        )
        origin_uid = row['intervention_id'] if scope == 'intervention' else (row['campagne_id'] if scope == 'campagne' else row['demande_id'])
        result.append({
            'uid': int(row['id']),
            'reference': row['reference'] or '',
            'titre': row['titre'] or '',
            'date_releve': row['date_releve'] or '',
            'statut': row['statut'] or '',
            'demande_id': row['demande_id'],
            'campagne_id': row['campagne_id'],
            'intervention_id': row['intervention_id'],
            'ownership_scope': scope,
            'ownership_origin_label': _support_origin_label(scope, origin_ref or '', origin_uid),
            'is_owner_intervention': int(row['intervention_id'] or 0) == int(intervention_uid),
            'points_count': int(row['points_count'] or 0),
        })
    return result


def _linked_points_terrain(conn: sqlite3.Connection, feuilles_terrain: list[dict]) -> list[dict]:
    serie_ids = [int(item["serie_id"]) for item in feuilles_terrain if item.get("serie_id") is not None]
    if not serie_ids:
        return []

    placeholders = ",".join("?" for _ in serie_ids)
    rows = conn.execute(
        f"""
        SELECT
            pt.id,
            pt.serie_id,
            pt.point_code,
            pt.point_type,
            pt.ordre,
            pt.profondeur_bas,
            COALESCE((
                SELECT COUNT(*)
                FROM sondage_couches sc
                WHERE sc.point_terrain_id = pt.id
            ), 0) AS couches_count
        FROM points_terrain pt
        WHERE pt.serie_id IN ({placeholders})
        ORDER BY pt.id DESC
        """,
        tuple(serie_ids),
    ).fetchall()

    return [
        {
            "uid": int(row["id"]),
            "serie_id": row["serie_id"],
            "point_code": row["point_code"] or "",
            "point_type": row["point_type"] or "",
            "ordre": int(row["ordre"] or 0),
            "profondeur_bas": row["profondeur_bas"],
            "couches_count": int(row["couches_count"] or 0),
        }
        for row in rows
    ]


def _linked_couches(conn: sqlite3.Connection, points_terrain: list[dict]) -> list[dict]:
    point_ids = [int(item["uid"]) for item in points_terrain if item.get("uid") is not None]
    if not point_ids:
        return []

    placeholders = ",".join("?" for _ in point_ids)
    rows = conn.execute(
        f"""
        SELECT
            sc.id,
            sc.point_terrain_id,
            sc.ordre,
            sc.description_libre,
            sc.z_haut,
            sc.z_bas
        FROM sondage_couches sc
        WHERE sc.point_terrain_id IN ({placeholders})
        ORDER BY sc.id DESC
        """,
        tuple(point_ids),
    ).fetchall()

    return [
        {
            "uid": int(row["id"]),
            "point_terrain_id": row["point_terrain_id"],
            "ordre": int(row["ordre"] or 0),
            "description_libre": row["description_libre"] or "",
            "z_haut": row["z_haut"],
            "z_bas": row["z_bas"],
        }
        for row in rows
    ]


@router.get("/{uid}/linked-chain")
def get_intervention_linked_chain(uid: int):
    with _conn() as conn:
        row = conn.execute(_base_select() + " WHERE i.id = ?", (uid,)).fetchone()
        if not row:
            raise HTTPException(404, f"Intervention #{uid} introuvable")
        _require_intervention_access(conn, row)

        direct_prelevement_id = row["prelevement_id"] if "prelevement_id" in row.keys() else None
        plans_implantation = _linked_plans_implantation(conn, uid, int(row['demande_id']), row['campagne_id'])
        nivellements = _linked_nivellements(conn, uid, int(row['demande_id']), row['campagne_id'])
        feuilles_terrain = _linked_feuilles_terrain(conn, uid)
        points_terrain = _linked_points_terrain(conn, feuilles_terrain)
        couches_terrain = _linked_couches(conn, points_terrain)

        prelevements = _linked_prelevements(
            conn,
            uid,
            direct_prelevement_id,
            point_ids=[int(item["uid"]) for item in points_terrain],
            couche_ids=[int(item["uid"]) for item in couches_terrain],
        )
        echantillons = _linked_echantillons(conn, uid, prelevements)
        essais = _linked_essais(conn, uid, echantillons)
        from app.services.implantation_points import count_implantation_usage
        affaire_id = row["affaire_rst_id"] if "affaire_rst_id" in row.keys() else None
        if affaire_id is None and row["demande_id"]:
            demande = conn.execute(
                "SELECT affaire_rst_id FROM demandes WHERE id = ?",
                (int(row["demande_id"]),),
            ).fetchone()
            affaire_id = None if demande is None else demande["affaire_rst_id"]
        implantation = count_implantation_usage(
            conn,
            None if affaire_id is None else int(affaire_id),
            [int(item["uid"]) for item in feuilles_terrain if item.get("uid") is not None],
        )
        for feuille in feuilles_terrain:
            feuille["points_implantes"] = int(implantation["par_feuille"].get(int(feuille["uid"]), 0))
        compteurs = intervention_counters(
            feuilles_terrain,
            essais,
            points_terrain,
            couches_terrain,
            prelevements,
            echantillons,
            implantation,
        )

    return {
        "intervention_uid": uid,
        "plans_implantation": plans_implantation,
        "nivellements": nivellements,
        "feuilles_terrain": feuilles_terrain,
        "points_terrain": points_terrain,
        "couches_terrain": couches_terrain,
        "prelevements": prelevements,
        "echantillons": echantillons,
        "essais": essais,
        "compteurs": compteurs,
    }


@router.post("", status_code=201)
def create_intervention(body: InterventionCreate, user: dict = Depends(get_current_user)):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if _requires_technicien(body.statut) and not str(body.technicien or "").strip():
        raise HTTPException(
            status_code=400,
            detail="Impossible de passer l'intervention à ce statut sans technicien assigné.",
        )
    with _conn() as conn:
        _require_intervention_create(conn, body.demande_id, body.type_intervention)
        is_note_technique = _is_note_technique_type(body.type_intervention)
        if is_note_technique:
            existing = conn.execute(
                """
                SELECT id FROM interventions
                WHERE demande_id = ?
                  AND campagne_id IS NULL
                  AND (
                    LOWER(COALESCE(type_intervention, '')) LIKE '%note technique%'
                    OR LOWER(COALESCE(nature_reelle, '')) LIKE '%note technique%'
                  )
                LIMIT 1
                """,
                (body.demande_id,),
            ).fetchone()
            if existing:
                return get_intervention(int(existing["id"]))
            campagne_id = None
            ref, annee, labo, numero = _next_nt_ref(conn, body.demande_id)
            nature_reelle = NOTE_TECHNIQUE_NATURE
        else:
            from app.services.actor_identity import identification_http_error, load_actor
            from app.services.identification_codes import IdentificationError, executing_lab_for_user

            requested_campaign_id = body.campagne_id or body.campaign_id
            campagne_id = _resolve_campaign_id(conn, requested_campaign_id, body.demande_id)
            _annee, _region, demande_lab = _demande_ref_context(conn, body.demande_id)
            try:
                labo = executing_lab_for_user(
                    conn,
                    load_actor(user),
                    body.labo_code,
                    demande_lab=demande_lab,
                    action_code="intervention_create",
                )
            except IdentificationError as exc:
                raise identification_http_error(exc) from exc
            ref, annee, labo, numero = _next_ref(conn, body.demande_id, labo)
            nature_reelle = DEFAULT_NATURE_REELLE
        conn.execute(
            """
            INSERT INTO interventions (
                reference, annee, labo_code, numero, demande_id, campagne_id,
                type_intervention, sujet, date_intervention, date_fin, date_envoi, duree_heures,
                geotechnicien, technicien, observations, anomalie_detectee,
                niveau_alerte, pv_ref, rapport_ref, photos_dossier, statut,
                nature_reelle, finalite, zone, heure_debut, heure_fin,
                tri_updated_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ref, annee, labo, numero, body.demande_id, campagne_id,
                body.type_intervention, body.sujet,
                body.date_intervention.isoformat(),
                _fmt_optional_date(body.date_fin),
                body.date_envoi.isoformat() if body.date_envoi else "",
                body.duree_heures,
                body.geotechnicien, body.technicien, body.observations,
                1 if body.anomalie_detectee else 0, body.niveau_alerte,
                body.pv_ref, body.rapport_ref, body.photos_dossier, body.statut,
                nature_reelle, body.finalite, body.zone, body.heure_debut, body.heure_fin,
                now, now, now,
            ),
        )
        uid = conn.execute("SELECT lastval()").fetchone()[0]
        assignment_row = conn.execute(
            """
            SELECT i.id, i.reference, i.technicien, i.date_intervention, i.demande_id, d.affaire_rst_id
            FROM interventions i
            LEFT JOIN demandes d ON d.id = i.demande_id
            WHERE i.id = ?
            """,
            (uid,),
        ).fetchone()
        if assignment_row and not is_note_technique:
            sync_intervention_assignment(conn, assignment_row)
            _sync_affaire_contact_from_intervention(conn, int(uid))
    return get_intervention(int(uid))


def _json_dict(raw: object) -> dict:
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(str(raw or "").strip() or "{}")
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _intervention_date_ecarts(conn: sqlite3.Connection, intervention_id: int, slot: dict) -> list[dict]:
    found: list[dict] = []
    feuilles = conn.execute(
        """
        SELECT id, reference, code_feuille, resultats_json, date_feuille
        FROM feuilles_terrain
        WHERE intervention_id = ?
        """,
        (intervention_id,),
    ).fetchall()
    from app.services.pmt_relational import load_pmt_operational_payload

    for row in feuilles:
        payload = _json_dict(row["resultats_json"])
        if str(row["code_feuille"] or "").strip().upper() == "PMT":
            payload = load_pmt_operational_payload(conn, int(row["id"]), payload, "PMT")
        found.extend(coherence_ecarts(
            chrono=str(row["reference"] or row["id"]),
            intervention=slot,
            payload=payload,
            sheet_date=row["date_feuille"],
        ))
    essais = conn.execute(
        """
        SELECT id, essai_code, resultats, date_debut, date_fin
        FROM essais
        WHERE intervention_id = ?
        """,
        (intervention_id,),
    ).fetchall()
    for row in essais:
        found.extend(coherence_ecarts(
            chrono=f"{row['essai_code'] or 'Essai'} {row['id']}",
            intervention=slot,
            payload=_json_dict(row["resultats"]),
            date_debut=row["date_debut"],
            date_fin=row["date_fin"],
        ))
    return found


@router.put("/{uid}")
def update_intervention(uid: int, body: InterventionUpdate, actor=Depends(get_current_user)):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    fields = {key: value for key, value in body.model_dump(exclude_unset=True).items()}
    motif = str(fields.pop("motif", "") or "").strip()
    _apply_date_fields(fields)
    if "anomalie_detectee" in fields:
        fields["anomalie_detectee"] = 1 if fields["anomalie_detectee"] else 0
    requested_campaign_id = fields.pop("campagne_id", None) or fields.pop("campaign_id", None)
    fields["updated_at"] = now
    with _conn() as conn:
        current = conn.execute(
            """
            SELECT demande_id, statut, technicien, type_intervention, nature_reelle,
                   date_intervention, date_fin, heure_debut, heure_fin, labo_code
            FROM interventions WHERE id = ?
            """,
            (uid,),
        ).fetchone()
        if current is None:
            raise HTTPException(404, f"Intervention #{uid} introuvable")
        demande_id = int(current["demande_id"])
        _require_intervention_access(conn, current)
        from app.services.operational_access import require_operational_action

        require_operational_action(actor, "update", labo_code=current["labo_code"])
        date_keys = ("date_intervention", "date_fin", "heure_debut", "heure_fin")
        date_changes = [
            {"champ": key, "ancienne": str(current[key] or ""), "nouvelle": str(fields.get(key) or "")}
            for key in date_keys
            if key in fields and str(fields.get(key) or "") != str(current[key] or "")
        ]
        if date_changes:
            from app.services.temporal_socle import assert_program_change, assert_period

            assert_program_change(current["statut"], {item["champ"]: item["nouvelle"] for item in date_changes})
            assert_period(
                fields.get("date_intervention", current["date_intervention"]),
                fields.get("date_fin", current["date_fin"]),
                fields.get("heure_debut", current["heure_debut"]),
                fields.get("heure_fin", current["heure_fin"]),
            )
        ecarts: list[dict] = []
        if date_changes:
            slot = {
                key: fields.get(key, current[key])
                for key in date_keys
            }
            ecarts = _intervention_date_ecarts(conn, int(uid), slot)
            if ecarts and not motif:
                raise HTTPException(
                    status_code=409,
                    detail={"message": "Cette période crée un écart avec des fiches rattachées.", "ecarts": ecarts},
                )

        next_status = fields.get("statut", current["statut"])
        next_technicien = fields.get("technicien", current["technicien"])
        status_changed = "statut" in fields and str(next_status or "") != str(current["statut"] or "")
        technicien_changed = "technicien" in fields

        if _requires_technicien(next_status) and (status_changed or technicien_changed):
            if not str(next_technicien or "").strip():
                raise HTTPException(
                    status_code=400,
                    detail="Impossible de passer l'intervention à ce statut sans technicien assigné.",
                )

        current_type = conn.execute(
            "SELECT type_intervention, nature_reelle FROM interventions WHERE id = ?",
            (uid,),
        ).fetchone()
        if current_type and _is_note_technique_type(current_type["type_intervention"]):
            if requested_campaign_id is not None:
                raise HTTPException(
                    status_code=400,
                    detail="Une note technique reste rattachée à la demande (sans campagne).",
                )
            fields.pop("campagne_id", None)
        elif requested_campaign_id is not None:
            fields["campagne_id"] = _resolve_campaign_id(conn, requested_campaign_id, demande_id)
        real_fields = {
            key: fields.pop(key)
            for key in ("date_debut_reelle", "heure_debut_reelle", "date_fin_reelle", "heure_fin_reelle")
            if key in fields
        }
        if real_fields:
            from app.services.temporal_socle import assert_real_write_allowed, persist_intervention_real

            assert_real_write_allowed(status=current["statut"])
            persist_intervention_real(conn, int(uid), real_fields)
        clause = ", ".join(f"{key} = ?" for key in fields)
        if clause:
            conn.execute(f"UPDATE interventions SET {clause} WHERE id = ?", list(fields.values()) + [uid])
        conn.execute(
            """
            UPDATE interventions
            SET nature_reelle = ?, tri_updated_at = ?
            WHERE id = ? AND COALESCE(NULLIF(nature_reelle, ''), '') = ''
              AND LOWER(COALESCE(type_intervention, '')) NOT LIKE '%note technique%'
            """,
            (DEFAULT_NATURE_REELLE, now, uid),
        )
        assignment_row = conn.execute(
            """
            SELECT i.id, i.reference, i.technicien, i.date_intervention, i.demande_id, d.affaire_rst_id
            FROM interventions i
            LEFT JOIN demandes d ON d.id = i.demande_id
            WHERE i.id = ?
            """,
            (uid,),
        ).fetchone()
        if assignment_row and not (
            current_type and _is_note_technique_type(current_type["type_intervention"])
        ):
            sync_intervention_assignment(conn, assignment_row)
        _sync_affaire_contact_from_intervention(conn, int(uid))
        if ecarts and motif:
            email = str(actor.get("sub") or actor.get("email") or "").strip()
            label = str(actor.get("display_name") or actor.get("name") or email).strip()
            record_preparation_change(
                conn,
                kind="intervention",
                subject_id=int(uid),
                status=str(current["statut"] or ""),
                actor_email=email,
                actor_label=label,
                changes=date_changes,
                motif=motif,
                event_type="coherence_confirmee",
                ecarts=ecarts,
            )
    return get_intervention(uid)


@router.delete("/{uid}", status_code=204)
def delete_intervention(uid: int, user: dict = Depends(get_current_user)):
    with _conn() as conn:
        row = conn.execute(
            "SELECT demande_id, type_intervention, nature_reelle, reference, annee, labo_code, numero FROM interventions WHERE id = ?",
            (uid,),
        ).fetchone()
        if row is None:
            raise HTTPException(404, f"Intervention #{uid} introuvable")
        demande_id = int(row["demande_id"])
        _require_intervention_access(conn, row)
        from app.services.operational_access import require_operational_action

        require_operational_action(user, "delete", labo_code=row["labo_code"])
        from app.services.intervention_reference_service import parse_intervention_reference, remember_intervention_number

        parsed = parse_intervention_reference(row["reference"])
        if parsed:
            remember_intervention_number(conn, parsed[0], parsed[1], parsed[2])
        elif row["annee"] and row["labo_code"] and row["numero"]:
            remember_intervention_number(conn, int(row["annee"]), str(row["labo_code"]), int(row["numero"]))
        cur = conn.execute("DELETE FROM interventions WHERE id = ?", (uid,))
    if not cur.rowcount:
        raise HTTPException(404, f"Intervention #{uid} introuvable")
