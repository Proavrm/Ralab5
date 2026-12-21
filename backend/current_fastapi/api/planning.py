"""
api/planning.py
Endpoints:
    GET   /api/planning/demandes        → ancien feed demandes-only
    PATCH /api/planning/demandes/{uid}  → ancien patch demandes-only
    GET   /api/planning/items           → feed multi-objets unifie
    PATCH /api/planning/items/{kind}/{uid} → mise a jour planning multi-objets
"""
from __future__ import annotations

import json
import sqlite3
import unicodedata
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.database import ensure_ralab4_schema, get_db_path
from app.repositories.demandes_rst_repository import DemandesRstRepository
from app.services.feuille_mission_journee_service import enrich_planning_items_with_mission_status
from app.services.lab_geo_catalog import distance_to_lab

router = APIRouter()
_repo = DemandesRstRepository()
DB_PATH = get_db_path()


def _labo_label(code: Optional[str]) -> str:
    raw = str(code or "").strip().upper()
    if not raw:
        return ""
    try:
        from app.repositories.laboratoires_repository import LaboratoiresRepository

        record = LaboratoiresRepository().get_by_code(raw)
        if record and record.nom:
            return record.nom
    except Exception:
        pass
    return raw


def _distance_from_affaire_site(labo_code: Optional[str], site_lat: object, site_lon: object) -> dict | None:
    if site_lat is None or site_lon is None:
        return None
    try:
        return distance_to_lab(labo_code or "SP", float(site_lat), float(site_lon))
    except (TypeError, ValueError):
        return None


def _row_site_distance(row: sqlite3.Row, labo_code: Optional[str]) -> dict | None:
    keys = row.keys()
    if "site_lat" not in keys or "site_lon" not in keys:
        return None
    return _distance_from_affaire_site(labo_code, row["site_lat"], row["site_lon"])


def _urg(ech: Optional[date]) -> str:
    if not ech: return "done"
    diff = (ech - date.today()).days
    if diff < 0:  return "late"
    if diff <= 7: return "soon"
    return "ok"


def _conn():
    from app.core.database import connect_domain

    ensure_ralab4_schema()
    return connect_domain("core")


def _norm(value: Optional[str]) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")


def _parse_iso(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except ValueError as exc:
        raise HTTPException(400, f"Format date invalide: {value}") from exc


def _iso_from_value(value: object) -> Optional[str]:
    if isinstance(value, date):
        return value.isoformat()
    text = str(value or "").strip()
    if not text:
        return None
    try:
        datetime.strptime(text, "%Y-%m-%d")
        return text
    except ValueError:
        return None


def _urg_from_dates(start: Optional[str], ech: Optional[str], state: str) -> str:
    if state in {"Termine", "Annule"}:
        return "done"
    target = _parse_iso(ech) or _parse_iso(start)
    if not target:
        return "ok"
    diff = (target - date.today()).days
    if diff < 0:
        return "late"
    if diff <= 7:
        return "soon"
    return "ok"


def _planning_state(kind: str, raw_status: Optional[str], start: Optional[str], ech: Optional[str]) -> str:
    normalized = _norm(raw_status)
    has_start = bool(start)
    has_ech = bool(ech)
    if kind == "passation":
        target = _parse_iso(ech) or _parse_iso(start)
        if target and target < date.today():
            return "Termine"
        return "Planifie" if target else "A planifier"
    if any(token in normalized for token in ("annul", "rejete", "perdu", "abandon")):
        return "Annule"
    if any(token in normalized for token in ("term", "realis", "fini", "repondu", "envoye")):
        return "Termine"
    if any(token in normalized for token in ("cours", "recu", "attente", "bloque", "execution")):
        return "En cours"
    if any(token in normalized for token in ("qualifier", "cadrer", "lancer")) and not has_start and not has_ech:
        return "A planifier"
    if has_start or has_ech or any(token in normalized for token in ("demande", "planif", "programm", "prevu", "prepare")):
        return "Planifie"
    return "A planifier"


def _display_state(state: str) -> str:
    mapping = {
        "A planifier": "A planifier",
        "Planifie": "Planifie",
        "En cours": "En cours",
        "Termine": "Termine",
        "Annule": "Annule",
    }
    return mapping.get(state, state)


def _raw_status_for_state(kind: str, state: Optional[str], current: Optional[str]) -> Optional[str]:
    if state is None:
        return None
    normalized = _norm(state)
    aliases = {
        "a planifier": "A planifier",
        "planifie": "Planifie",
        "en cours": "En cours",
        "termine": "Termine",
        "annule": "Annule",
    }
    canonical = aliases.get(normalized)
    if not canonical:
        return current
    mapping = {
        "demande": {
            "A planifier": "A qualifier",
            "Planifie": "Demande",
            "En cours": "En Cours",
            "Termine": "Fini",
            "Annule": "Envoye - Perdu",
        },
        "campagne": {
            "A planifier": "A cadrer",
            "Planifie": "Planifiee",
            "En cours": "En cours",
            "Termine": "Terminee",
            "Annule": "Annulee",
        },
        "intervention": {
            "A planifier": "Planifiee",
            "Planifie": "Planifiee",
            "En cours": "En cours",
            "Termine": "Realisee",
            "Annule": "Annulee",
        },
        "prelevement": {
            "A planifier": "En attente",
            "Planifie": "En attente",
            "En cours": "En cours",
            "Termine": "Termine",
            "Annule": "Rejete",
        },
        "echantillon": {
            "A planifier": "En attente",
            "Planifie": "Recu",
            "En cours": "En cours",
            "Termine": "Termine",
            "Annule": "Rejete",
        },
        "essai": {
            "A planifier": "Programme",
            "Planifie": "Programme",
            "En cours": "En cours",
            "Termine": "Termine",
            "Annule": "Annule",
        },
        "reunion_fnc": {
            "A planifier": "A planifier",
            "Planifie": "Planifie",
            "En cours": "En cours",
            "Termine": "Termine",
            "Annule": "Annule",
        },
    }
    kind_map = mapping.get(kind)
    return kind_map.get(canonical) if kind_map else current


def _build_item(
    *,
    uid: int,
    kind: str,
    ref: str,
    tit: str,
    raw_stat: Optional[str],
    start: Optional[str],
    ech: Optional[str],
    labo_code: Optional[str],
    route: str,
    views: list[str],
    kind_label: str,
    editable_start: bool = True,
    editable_ech: bool = True,
    editable_stat: bool = True,
    dst: bool = False,
    subtitle: str = "",
    open_label: str = "Ouvrir",
    source_demande_id: Optional[int] = None,
    affaire_ref: Optional[str] = None,
    wbs: str = "",
    type_intervention: str = "",
    is_demande_scope: bool = False,
    date_envoi: Optional[str] = None,
    programme_terrain: str = "",
    distance_to_lab: Optional[dict] = None,
    technicien: str = "",
    geotechnicien: str = "",
    observations: str = "",
) -> dict:
    state = _display_state(_planning_state(kind, raw_stat, start, ech))
    return {
        "uid": uid,
        "kind": kind,
        "kind_label": kind_label,
        "ref": ref,
        "tit": tit,
        "subtitle": subtitle,
        "raw_stat": raw_stat or "",
        "stat": state,
        "start": start,
        "ech": ech,
        "dst": dst,
        "urg": _urg_from_dates(start, ech, state),
        "labo": _labo_label(labo_code),
        "labo_code": str(labo_code or ""),
        "route": route,
        "open_label": open_label,
        "views": views,
        "editable_start": editable_start,
        "editable_ech": editable_ech,
        "editable_stat": editable_stat,
        "source_demande_id": source_demande_id,
        "affaire_ref": str(affaire_ref or "").strip(),
        "wbs": str(wbs or "").strip(),
        "type_intervention": str(type_intervention or "").strip(),
        "is_demande_scope": bool(is_demande_scope),
        "date_envoi": str(date_envoi or "").strip() or None,
        "programme_terrain": str(programme_terrain or "").strip(),
        "distance_to_lab": distance_to_lab,
        "distance_to_lab_text": str((distance_to_lab or {}).get("distance_text") or "").strip(),
        "technicien": str(technicien or "").strip(),
        "geotechnicien": str(geotechnicien or "").strip(),
        "observations": str(observations or "").strip(),
    }


def _parse_intervention_observations(raw: Optional[str]) -> dict:
    if not raw or not isinstance(raw, str):
        return {}
    text = raw.strip()
    if not text.startswith("{"):
        return {}
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _normalize_mission_essai_entries(raw_items) -> list[dict[str, str]]:
    if not isinstance(raw_items, list):
        return []
    entries: list[dict[str, str]] = []
    for item in raw_items:
        if isinstance(item, str):
            token = item.strip()
            if token:
                entries.append({"code": token.upper(), "label": token, "norme": ""})
            continue
        if not isinstance(item, dict):
            continue
        code = str(item.get("code") or "").strip()
        label = str(item.get("label") or "").strip()
        norme = str(item.get("norme") or "").strip()
        if not code and not label:
            continue
        entries.append({"code": code, "label": label, "norme": norme})
    return entries


def _format_mission_essai_entry(entry: dict[str, str]) -> str:
    code = str(entry.get("code") or "").strip().upper()
    label = str(entry.get("label") or "").strip()
    norme = str(entry.get("norme") or "").strip()
    if code.startswith("ID:"):
        display_code = f"#{code[3:]}" if len(code) > 3 else code
    else:
        display_code = code or label
    if norme:
        return f"{display_code} ({norme})"
    if label and display_code and label.upper() != display_code:
        return f"{display_code} — {label}"
    return display_code or label


def _mission_programme_from_observations(observations_raw: Optional[str]) -> str:
    obs = _parse_intervention_observations(observations_raw)
    entries = _normalize_mission_essai_entries(obs.get("mission_essais_prevus"))
    chips = [
        formatted
        for entry in entries
        if (formatted := _format_mission_essai_entry(entry))
    ]
    prep = str(obs.get("prep_points_a_realiser") or "").strip()
    parts: list[str] = []
    if chips:
        parts.append(" · ".join(chips))
    if prep:
        parts.append(prep)
    return " · ".join(parts)


def _build_wbs(*parts: Optional[str]) -> str:
    cleaned = [str(part or "").strip() for part in parts if str(part or "").strip()]
    return " > ".join(cleaned)


# Schémas — mêmes champs que l'ancien (ref, tit, stat, start, ech, dst, urg, labo)
# → planning.html n'a pas besoin d'être modifié
class PlanningDemandeOut(BaseModel):
    uid:   int
    ref:   str           # référence demande : 2026-SP-D0003
    tit:   str           # chantier ou client (depuis affaire liée)
    stat:  str
    start: Optional[str]   # date_reception  YYYY-MM-DD
    ech:   Optional[str]   # date_echeance   YYYY-MM-DD
    dst:   bool
    urg:   str
    labo:  Optional[str]   # nom lisible du labo


class PlanningPatchIn(BaseModel):
    start: Optional[str] = None   # YYYY-MM-DD → date_reception
    ech:   Optional[str] = None   # YYYY-MM-DD → date_echeance
    stat:  Optional[str] = None   # statut demande


class PlanningItemOut(BaseModel):
    uid: int
    kind: str
    kind_label: str
    ref: str
    tit: str
    subtitle: str = ""
    raw_stat: str = ""
    stat: str
    start: Optional[str] = None
    ech: Optional[str] = None
    dst: bool = False
    urg: str
    labo: str = ""
    labo_code: str = ""
    route: str
    open_label: str = "Ouvrir"
    views: list[str] = Field(default_factory=list)
    editable_start: bool = True
    editable_ech: bool = True
    editable_stat: bool = True
    source_demande_id: Optional[int] = None
    affaire_ref: str = ""
    wbs: str = ""
    type_intervention: str = ""
    is_demande_scope: bool = False
    date_envoi: Optional[str] = None
    programme_terrain: str = ""
    technicien: str = ""
    geotechnicien: str = ""
    mission_feuille_status: str = "none"
    mission_feuille_generated_at: Optional[str] = None
    mission_feuille_printed_at: Optional[str] = None


def _is_note_technique_row(row: sqlite3.Row) -> bool:
    if row["campagne_id"] not in (None, ""):
        return False
    type_val = _norm(row["type_intervention"])
    nature = _norm(row["nature_reelle"] if "nature_reelle" in row.keys() else "")
    ref = str(row["reference"] or "").upper()
    return "note technique" in type_val or nature == "note technique" or "-NT" in ref


def _to_out(r) -> PlanningDemandeOut:
    return PlanningDemandeOut(
        uid=r.uid,
        ref=r.reference,                        # ex: 2026-SP-D0003
        tit=r.chantier or r.client or "",       # depuis la JOIN avec affaire
        stat=r.statut or "À qualifier",
        start=r.date_reception.isoformat() if r.date_reception else None,
        ech=r.date_echeance.isoformat()    if r.date_echeance   else None,
        dst=bool((r.numero_dst or "").strip()),
        urg=_urg(r.date_echeance),
        labo=_labo_label(r.labo_code) if r.labo_code else None,
    )


def _load_demande_items(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT
            d.id,
            d.reference,
            d.statut,
            d.date_reception,
            d.date_echeance,
            d.labo_code,
            d.numero_dst,
            a.reference AS affaire_ref,
            a.client,
            a.chantier,
            a.site_lat,
            a.site_lon
        FROM demandes d
        JOIN affaires_rst a ON a.id = d.affaire_rst_id
        ORDER BY COALESCE(d.date_reception, d.date_echeance) DESC NULLS LAST, d.id DESC
        """
    ).fetchall()
    items: list[dict] = []
    for row in rows:
        start = row["date_reception"]
        ech = row["date_echeance"]
        start_iso = start.isoformat() if hasattr(start, "isoformat") else _iso_from_value(start)
        ech_iso = ech.isoformat() if hasattr(ech, "isoformat") else _iso_from_value(ech)
        labo_code = row["labo_code"]
        items.append(
            _build_item(
                uid=int(row["id"]),
                kind="demande",
                kind_label="Demande",
                ref=row["reference"],
                tit=row["chantier"] or row["client"] or row["reference"],
                subtitle=row["client"] or "",
                raw_stat=row["statut"] or "A qualifier",
                start=start_iso,
                ech=ech_iso,
                labo_code=labo_code,
                route=f"/demandes/{int(row['id'])}",
                views=["organiser", "demandes", "analyser"],
                dst=bool((row["numero_dst"] or "").strip()),
                source_demande_id=int(row["id"]),
                affaire_ref=row["affaire_ref"] or "",
                wbs=_build_wbs(row["affaire_ref"], row["reference"]),
                distance_to_lab=_row_site_distance(row, labo_code),
            )
        )
    return items


def _load_campaign_items(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT
            c.id,
            c.reference,
            c.label,
            c.designation,
            c.statut,
            c.date_debut_prevue,
            c.date_fin_prevue,
            c.priorite,
            c.attribue_a,
            c.responsable_technique,
            d.id AS demande_id,
            a.reference AS affaire_reference,
            d.labo_code,
            d.reference AS demande_reference,
            a.chantier,
            a.client,
            a.site_lat,
            a.site_lon
        FROM campagnes c
        JOIN demandes d ON d.id = c.demande_id
        LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
        ORDER BY COALESCE(NULLIF(c.date_debut_prevue, ''), NULLIF(c.date_fin_prevue, '')) ASC NULLS FIRST, c.id ASC
        """
    ).fetchall()
    items: list[dict] = []
    for row in rows:
        title = row["designation"] or row["label"] or row["chantier"] or row["reference"]
        subtitle = " | ".join(part for part in [row["demande_reference"] or "", row["attribue_a"] or row["responsable_technique"] or ""] if part)
        labo_code = row["labo_code"]
        items.append(
            _build_item(
                uid=int(row["id"]),
                kind="campagne",
                kind_label="Campagne",
                ref=row["reference"] or f"Campagne #{row['id']}",
                tit=title,
                subtitle=subtitle,
                raw_stat=row["statut"] or "A cadrer",
                start=_iso_from_value(row["date_debut_prevue"]),
                ech=_iso_from_value(row["date_fin_prevue"]),
                labo_code=labo_code,
                route=f"/campagnes/{int(row['id'])}",
                open_label="Ouvrir la campagne",
                views=["organiser", "terrain", "analyser"],
                source_demande_id=int(row["demande_id"]),
                affaire_ref=row["affaire_reference"],
                wbs=_build_wbs(row["affaire_reference"], row["demande_reference"], row["reference"]),
                distance_to_lab=_row_site_distance(row, labo_code),
            )
        )
    return items


def _load_intervention_items(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT
            i.id,
            i.reference,
            i.sujet,
            i.type_intervention,
            i.nature_reelle,
            i.campagne_id,
            i.date_intervention,
            i.date_fin,
            i.date_envoi,
            i.statut,
            i.technicien,
            i.geotechnicien,
            i.observations,
            i.demande_id,
            a.reference AS affaire_reference,
            d.reference AS demande_reference,
            d.labo_code,
            a.chantier,
            a.client,
            a.site_lat,
            a.site_lon
        FROM interventions i
        JOIN demandes d ON d.id = i.demande_id
        LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
        ORDER BY COALESCE(to_char(i.date_debut_prevue, 'YYYY-MM-DD'), i.created_at) DESC, i.id DESC
        """
    ).fetchall()
    items: list[dict] = []
    for row in rows:
        is_nt = _is_note_technique_row(row)
        title = row["sujet"] or row["type_intervention"] or row["chantier"] or row["reference"]
        subtitle = " | ".join(part for part in [row["demande_reference"] or "", row["technicien"] or row["geotechnicien"] or ""] if part)
        start_iso = _iso_from_value(row["date_intervention"])
        fin_iso = _iso_from_value(row["date_fin"])
        envoi_iso = _iso_from_value(row["date_envoi"])
        ech_iso = fin_iso or envoi_iso or start_iso
        demande_id = int(row["demande_id"])
        intervention_id = int(row["id"])
        programme_terrain = "" if is_nt else _mission_programme_from_observations(row["observations"])
        if is_nt:
            route = (
                f"/g3/notes-techniques/redaction?demande_id={demande_id}"
                f"&intervention_id={intervention_id}"
                f"&return_to=/preparations/{demande_id}"
            )
            kind_label = "Note technique"
            open_label = "Ouvrir dans G3"
            editable_start = False
            editable_ech = False
            editable_stat = False
            views = ["organiser", "analyser"]
        else:
            route = f"/interventions/{intervention_id}"
            kind_label = "Intervention"
            open_label = "Ouvrir l'intervention"
            from app.services.temporal_socle import program_edit_mode

            mode = program_edit_mode(row["statut"])
            editable_start = mode == "full"
            editable_ech = mode == "end_only"
            editable_stat = True
            views = ["organiser", "terrain", "labo", "analyser"]
        labo_code = row["labo_code"]
        items.append(
            _build_item(
                uid=intervention_id,
                kind="intervention",
                kind_label=kind_label,
                ref=row["reference"] or f"Intervention #{intervention_id}",
                tit=title,
                subtitle=subtitle,
                raw_stat=row["statut"] or "Planifiee",
                start=start_iso,
                ech=ech_iso,
                labo_code=labo_code,
                route=route,
                views=views,
                editable_ech=editable_ech,
                editable_start=editable_start,
                editable_stat=editable_stat,
                open_label=open_label,
                source_demande_id=demande_id,
                affaire_ref=row["affaire_reference"],
                wbs=_build_wbs(row["affaire_reference"], row["demande_reference"], row["reference"]),
                type_intervention=str(row["type_intervention"] or ""),
                is_demande_scope=is_nt,
                date_envoi=envoi_iso,
                programme_terrain=programme_terrain,
                distance_to_lab=_row_site_distance(row, labo_code),
                technicien=str(row["technicien"] or ""),
                geotechnicien=str(row["geotechnicien"] or ""),
                observations=str(row["observations"] or ""),
            )
        )
    return items


def _load_passation_items(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT
            p.id,
            p.reference,
            p.date_passation,
            p.operation_type,
            p.chantier,
            p.client,
            p.responsable,
            p.affaire_rst_id,
            a.reference AS affaire_reference
        FROM passations p
        LEFT JOIN affaires_rst a ON a.id = p.affaire_rst_id
        ORDER BY COALESCE(NULLIF(p.date_passation, ''), p.created_at) DESC, p.id DESC
        """
    ).fetchall()
    items: list[dict] = []
    for row in rows:
        title = row["chantier"] or row["client"] or row["operation_type"] or row["reference"]
        subtitle = " | ".join(part for part in [row["client"] or "", row["responsable"] or ""] if part)
        date_iso = _iso_from_value(row["date_passation"])
        items.append(
            _build_item(
                uid=int(row["id"]),
                kind="passation",
                kind_label="Passation",
                ref=row["reference"] or f"Passation #{row['id']}",
                tit=title,
                subtitle=subtitle,
                raw_stat="",
                start=date_iso,
                ech=date_iso,
                labo_code="",
                route=f"/passations/{int(row['id'])}",
                views=["organiser", "terrain", "analyser"],
                editable_ech=False,
                editable_stat=False,
                affaire_ref=row["affaire_reference"],
                wbs=_build_wbs(row["affaire_reference"], row["reference"]),
            )
        )
    return items


def _load_prelevement_items(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT
            p.id,
            p.reference,
            p.date_prelevement,
            p.date_reception_labo,
            p.description,
            p.zone,
            p.materiau,
            p.technicien,
            p.finalite,
            p.statut,
            p.demande_id,
            a.reference AS affaire_reference,
            d.reference AS demande_reference,
            d.labo_code,
            a.chantier,
            a.client,
            a.site_lat,
            a.site_lon
        FROM prelevements p
        LEFT JOIN demandes d ON d.id = p.demande_id
        LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
        ORDER BY COALESCE(NULLIF(p.date_reception_labo, ''), NULLIF(p.date_prelevement, ''), p.created_at) DESC, p.id DESC
        """
    ).fetchall()
    items: list[dict] = []
    for row in rows:
        title = row["description"] or row["materiau"] or row["zone"] or row["reference"]
        subtitle = " | ".join(part for part in [row["demande_reference"] or "", row["technicien"] or row["finalite"] or ""] if part)
        labo_code = row["labo_code"]
        items.append(
            _build_item(
                uid=int(row["id"]),
                kind="prelevement",
                kind_label="Prelevement",
                ref=row["reference"] or f"Prelevement #{row['id']}",
                tit=title,
                subtitle=subtitle,
                raw_stat=row["statut"] or "En attente",
                start=_iso_from_value(row["date_prelevement"]),
                ech=_iso_from_value(row["date_reception_labo"]),
                labo_code=labo_code,
                route=f"/prelevements/{int(row['id'])}",
                open_label="Ouvrir le prelevement",
                views=["organiser", "terrain", "labo", "analyser"],
                source_demande_id=int(row["demande_id"]) if row["demande_id"] is not None else None,
                affaire_ref=row["affaire_reference"],
                wbs=_build_wbs(row["affaire_reference"], row["demande_reference"], row["reference"]),
                distance_to_lab=_row_site_distance(row, labo_code),
            )
        )
    return items


def _load_echantillon_items(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT
            ech.id,
            ech.reference,
            ech.designation,
            ech.localisation,
            ech.date_prelevement,
            ech.date_reception_labo,
            ech.statut,
            ech.demande_id,
            a.reference AS affaire_reference,
            d.reference AS demande_reference,
            COALESCE(ech.labo_code, d.labo_code) AS labo_code,
            a.chantier,
            a.client,
            a.site_lat,
            a.site_lon
        FROM echantillons ech
        LEFT JOIN demandes d ON d.id = ech.demande_id
        LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
        ORDER BY COALESCE(NULLIF(ech.date_reception_labo, ''), NULLIF(ech.date_prelevement, ''), ech.created_at) DESC, ech.id DESC
        """
    ).fetchall()
    items: list[dict] = []
    for row in rows:
        title = row["designation"] or row["localisation"] or row["reference"]
        subtitle = " | ".join(part for part in [row["demande_reference"] or "", row["chantier"] or row["client"] or ""] if part)
        labo_code = row["labo_code"]
        items.append(
            _build_item(
                uid=int(row["id"]),
                kind="echantillon",
                kind_label="Echantillon",
                ref=row["reference"] or f"Echantillon #{row['id']}",
                tit=title,
                subtitle=subtitle,
                raw_stat=row["statut"] or "Recu",
                start=_iso_from_value(row["date_prelevement"]),
                ech=_iso_from_value(row["date_reception_labo"]),
                labo_code=labo_code,
                route=f"/echantillons/{int(row['id'])}",
                views=["organiser", "labo", "analyser"],
                source_demande_id=int(row["demande_id"]) if row["demande_id"] is not None else None,
                affaire_ref=row["affaire_reference"],
                wbs=_build_wbs(row["affaire_reference"], row["demande_reference"], row["reference"]),
                distance_to_lab=_row_site_distance(row, labo_code),
            )
        )
    return items


def _load_essai_items(conn: sqlite3.Connection) -> list[dict]:
    from app.services.temporal_socle import program_edit_mode

    rows = conn.execute(
        """
        SELECT
            e.id,
            e.essai_code,
            e.type_essai,
            e.statut,
            e.date_debut_prevue,
            e.date_fin_prevue,
            e.date_debut_reelle,
            e.date_fin_reelle,
            e.operateur,
            ech.reference AS echantillon_reference,
            d.id AS demande_id,
            a.reference AS affaire_reference,
            d.reference AS demande_reference,
            COALESCE(ech.labo_code, d.labo_code) AS labo_code,
            a.chantier,
            a.client,
            a.site_lat,
            a.site_lon
        FROM essais e
        LEFT JOIN echantillons ech ON ech.id = e.echantillon_id
        LEFT JOIN interventions i ON i.id = e.intervention_id
        LEFT JOIN demandes d ON d.id = COALESCE(ech.demande_id, i.demande_id)
        LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
        ORDER BY COALESCE(to_char(e.date_fin_prevue, 'YYYY-MM-DD'), to_char(e.date_debut_prevue, 'YYYY-MM-DD'), to_char(e.date_fin_reelle, 'YYYY-MM-DD'), to_char(e.date_debut_reelle, 'YYYY-MM-DD'), e.created_at) DESC, e.id DESC
        """
    ).fetchall()
    items: list[dict] = []
    for row in rows:
        ref = row["essai_code"] or row["type_essai"] or f"Essai #{row['id']}"
        title = row["type_essai"] or row["echantillon_reference"] or ref
        subtitle = " | ".join(part for part in [row["demande_reference"] or "", row["operateur"] or ""] if part)
        labo_code = row["labo_code"]
        items.append(
            _build_item(
                uid=int(row["id"]),
                kind="essai",
                kind_label="Essai",
                ref=ref,
                tit=title,
                subtitle=subtitle,
                raw_stat=row["statut"] or "Programme",
                start=_iso_from_value(row["date_debut_prevue"] or row["date_debut_reelle"]),
                ech=_iso_from_value(row["date_fin_prevue"] or row["date_fin_reelle"]),
                labo_code=labo_code,
                route=f"/essais/{int(row['id'])}",
                views=["organiser", "labo", "analyser"],
                editable_start=program_edit_mode(row["statut"]) == "full",
                editable_ech=program_edit_mode(row["statut"]) in {"full", "end_only"},
                source_demande_id=int(row["demande_id"]) if row["demande_id"] is not None else None,
                affaire_ref=row["affaire_reference"],
                wbs=_build_wbs(row["affaire_reference"], row["demande_reference"], ref),
                distance_to_lab=_row_site_distance(row, labo_code),
            )
        )
    return items


def _load_reunion_fnc_items() -> list[dict]:
    """Réunions QSSE/FNC (qsse.db) → kind reunion_fnc dans le feed planning."""
    try:
        from app.core.database import connect_qsse_db, ensure_qsse_schema

        ensure_qsse_schema()
    except Exception:
        return []

    items: list[dict] = []
    try:
        with connect_qsse_db() as conn:
            rows = conn.execute(
                """
                SELECT id, reference, title, meeting_type, statut,
                       date_debut, date_fin, lieu, labo_code, organisateur,
                       ordre_du_jour, source_year
                FROM qsse_meetings
                WHERE COALESCE(statut, '') != 'Annule'
                ORDER BY date_debut ASC, id ASC
                """
            ).fetchall()
    except Exception:
        return []

    type_labels = {
        "exploitation": "Exploitation",
        "codir": "CODIR",
        "autre": "Autre",
    }
    for row in rows:
        meeting_type = str(row["meeting_type"] or "exploitation").strip().lower()
        type_label = type_labels.get(meeting_type, meeting_type or "FNC")
        organisateur = str(row["organisateur"] or "").strip()
        lieu = str(row["lieu"] or "").strip()
        subtitle_parts = [f"QSSE · {type_label}"]
        if organisateur:
            subtitle_parts.append(organisateur)
        if lieu:
            subtitle_parts.append(lieu)
        ref = str(row["reference"] or "").strip() or f"FNC-REU-{int(row['id'])}"
        title = str(row["title"] or "").strip() or "Réunion exploitation FNC"
        items.append(
            _build_item(
                uid=int(row["id"]),
                kind="reunion_fnc",
                kind_label="Réunion FNC",
                ref=ref,
                tit=title,
                subtitle=" · ".join(subtitle_parts),
                raw_stat=str(row["statut"] or "Planifie").strip() or "Planifie",
                start=_iso_from_value(row["date_debut"]),
                ech=_iso_from_value(row["date_fin"] or row["date_debut"]),
                labo_code=str(row["labo_code"] or "").strip() or None,
                route=f"/qualite/qsse/planning?meeting={int(row['id'])}",
                views=["organiser", "analyser"],
                open_label="Ouvrir réunion QSSE",
                type_intervention=meeting_type,
                observations=str(row["ordre_du_jour"] or "").strip(),
            )
        )
    return items


def _load_all_items() -> list[dict]:
    with _conn() as conn:
        items = []
        items.extend(_load_demande_items(conn))
        items.extend(_load_campaign_items(conn))
        items.extend(_load_intervention_items(conn))
        items.extend(_load_passation_items(conn))
        items.extend(_load_prelevement_items(conn))
        items.extend(_load_echantillon_items(conn))
        items.extend(_load_essai_items(conn))
        enrich_planning_items_with_mission_status(conn, items)
    items.extend(_load_reunion_fnc_items())
    items.sort(key=lambda item: (item.get("ech") or item.get("start") or "9999-12-31", item["ref"]))
    return items


def _get_item(kind: str, uid: int) -> dict:
    for item in _load_all_items():
        if item["kind"] == kind and int(item["uid"]) == uid:
            return item
    raise HTTPException(404, f"Element planning introuvable: {kind} #{uid}")


def _patch_sql_table(table: str, uid: int, fields: dict[str, object]) -> None:
    if not fields:
        return
    clause = ", ".join(f"{key} = ?" for key in fields)
    values = list(fields.values()) + [uid]
    with _conn() as conn:
        cur = conn.execute(f"UPDATE {table} SET {clause} WHERE id = ?", values)
        if not cur.rowcount:
            raise HTTPException(404, f"Element introuvable dans {table}: #{uid}")


def _patch_demande_item(uid: int, body: PlanningPatchIn) -> dict:
    current = _repo.get_by_uid(uid)
    if not current:
        raise HTTPException(404, f"Demande #{uid} introuvable")
    fields: dict[str, object] = {}
    if body.stat is not None:
        fields["statut"] = _raw_status_for_state("demande", body.stat, current.statut or "A qualifier")
    if body.start is not None:
        fields["date_reception"] = _parse_iso(body.start)
    if body.ech is not None:
        fields["date_echeance"] = _parse_iso(body.ech)
    if fields:
        _repo.update(uid, fields)
    return _get_item("demande", uid)


def _patch_campaign_item(uid: int, body: PlanningPatchIn) -> dict:
    with _conn() as conn:
        row = conn.execute("SELECT statut FROM campagnes WHERE id = ?", (uid,)).fetchone()
        if not row:
            raise HTTPException(404, f"Campagne #{uid} introuvable")
        fields: dict[str, object] = {"updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        if body.stat is not None:
            fields["statut"] = _raw_status_for_state("campagne", body.stat, row["statut"] or "A cadrer")
        if body.start is not None:
            fields["date_debut_prevue"] = body.start or ""
            _parse_iso(body.start)
        if body.ech is not None:
            fields["date_fin_prevue"] = body.ech or ""
            _parse_iso(body.ech)
        clause = ", ".join(f"{key} = ?" for key in fields)
        cur = conn.execute(f"UPDATE campagnes SET {clause} WHERE id = ?", list(fields.values()) + [uid])
        if not cur.rowcount:
            raise HTTPException(404, f"Campagne #{uid} introuvable")
    return _get_item("campagne", uid)


def _patch_intervention_item(uid: int, body: PlanningPatchIn) -> dict:
    with _conn() as conn:
        row = conn.execute("SELECT statut FROM interventions WHERE id = ?", (uid,)).fetchone()
        if not row:
            raise HTTPException(404, f"Intervention #{uid} introuvable")
        from app.services.temporal_socle import assert_program_change

        fields: dict[str, object] = {"updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        if body.stat is not None:
            fields["statut"] = _raw_status_for_state("intervention", body.stat, row["statut"] or "Planifiee")
        planned_changes = {}
        if body.start is not None:
            _parse_iso(body.start)
            fields["date_intervention"] = body.start or None
            planned_changes["date_intervention"] = body.start
        if body.ech is not None:
            _parse_iso(body.ech)
            fields["date_fin"] = body.ech or None
            planned_changes["date_fin"] = body.ech
        if planned_changes:
            assert_program_change(row["statut"], planned_changes)
        clause = ", ".join(f"{key} = ?" for key in fields)
        cur = conn.execute(f"UPDATE interventions SET {clause} WHERE id = ?", list(fields.values()) + [uid])
        if not cur.rowcount:
            raise HTTPException(404, f"Intervention #{uid} introuvable")
    return _get_item("intervention", uid)


def _patch_passation_item(uid: int, body: PlanningPatchIn) -> dict:
    fields: dict[str, object] = {}
    if body.start is not None:
        _parse_iso(body.start)
        fields["date_passation"] = body.start or ""
    elif body.ech is not None:
        _parse_iso(body.ech)
        fields["date_passation"] = body.ech or ""
    if fields:
        fields["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        _patch_sql_table("passations", uid, fields)
    return _get_item("passation", uid)


def _patch_prelevement_item(uid: int, body: PlanningPatchIn) -> dict:
    with _conn() as conn:
        row = conn.execute("SELECT statut FROM prelevements WHERE id = ?", (uid,)).fetchone()
        if not row:
            raise HTTPException(404, f"Prelevement #{uid} introuvable")
        fields: dict[str, object] = {"updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        if body.stat is not None:
            fields["statut"] = _raw_status_for_state("prelevement", body.stat, row["statut"] or "En attente")
        if body.start is not None:
            _parse_iso(body.start)
            fields["date_prelevement"] = body.start or ""
        if body.ech is not None:
            _parse_iso(body.ech)
            fields["date_reception_labo"] = body.ech or ""
        clause = ", ".join(f"{key} = ?" for key in fields)
        cur = conn.execute(f"UPDATE prelevements SET {clause} WHERE id = ?", list(fields.values()) + [uid])
        if not cur.rowcount:
            raise HTTPException(404, f"Prelevement #{uid} introuvable")
    return _get_item("prelevement", uid)


def _patch_echantillon_item(uid: int, body: PlanningPatchIn) -> dict:
    with _conn() as conn:
        row = conn.execute("SELECT statut FROM echantillons WHERE id = ?", (uid,)).fetchone()
        if not row:
            raise HTTPException(404, f"Echantillon #{uid} introuvable")
        fields: dict[str, object] = {"updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        if body.stat is not None:
            fields["statut"] = _raw_status_for_state("echantillon", body.stat, row["statut"] or "Recu")
        if body.start is not None:
            _parse_iso(body.start)
            fields["date_prelevement"] = body.start or ""
        if body.ech is not None:
            _parse_iso(body.ech)
            fields["date_reception_labo"] = body.ech or ""
        clause = ", ".join(f"{key} = ?" for key in fields)
        cur = conn.execute(f"UPDATE echantillons SET {clause} WHERE id = ?", list(fields.values()) + [uid])
        if not cur.rowcount:
            raise HTTPException(404, f"Echantillon #{uid} introuvable")
    return _get_item("echantillon", uid)


def _patch_essai_item(uid: int, body: PlanningPatchIn) -> dict:
    with _conn() as conn:
        row = conn.execute("SELECT statut FROM essais WHERE id = ?", (uid,)).fetchone()
        if not row:
            raise HTTPException(404, f"Essai #{uid} introuvable")
        from app.services.temporal_socle import assert_program_change

        fields: dict[str, object] = {"updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        if body.stat is not None:
            fields["statut"] = _raw_status_for_state("essai", body.stat, row["statut"] or "Programme")
        planned_changes = {}
        if body.start is not None:
            _parse_iso(body.start)
            fields["date_debut_prevue"] = body.start or None
            planned_changes["date_debut_prevue"] = body.start
        if body.ech is not None:
            _parse_iso(body.ech)
            fields["date_fin_prevue"] = body.ech or None
            planned_changes["date_fin_prevue"] = body.ech
        if planned_changes:
            assert_program_change(row["statut"], planned_changes)
        clause = ", ".join(f"{key} = ?" for key in fields)
        cur = conn.execute(f"UPDATE essais SET {clause} WHERE id = ?", list(fields.values()) + [uid])
        if not cur.rowcount:
            raise HTTPException(404, f"Essai #{uid} introuvable")
    return _get_item("essai", uid)


def _patch_reunion_fnc_item(uid: int, body: PlanningPatchIn) -> dict:
    from app.core.database import connect_qsse_db, ensure_qsse_schema

    ensure_qsse_schema()
    with connect_qsse_db() as conn:
        row = conn.execute(
            "SELECT statut, date_debut, date_fin FROM qsse_meetings WHERE id = ?",
            (uid,),
        ).fetchone()
        if not row:
            raise HTTPException(404, f"Réunion FNC #{uid} introuvable")
        fields: dict[str, object] = {"updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        if body.stat is not None:
            fields["statut"] = _raw_status_for_state("reunion_fnc", body.stat, row["statut"] or "Planifie")
        if body.start is not None:
            _parse_iso(body.start)
            fields["date_debut"] = body.start or ""
            if not body.ech and not row["date_fin"]:
                fields["date_fin"] = body.start or ""
        if body.ech is not None:
            _parse_iso(body.ech)
            fields["date_fin"] = body.ech or ""
        clause = ", ".join(f"{key} = ?" for key in fields)
        cur = conn.execute(
            f"UPDATE qsse_meetings SET {clause} WHERE id = ?",
            list(fields.values()) + [uid],
        )
        if not cur.rowcount:
            raise HTTPException(404, f"Réunion FNC #{uid} introuvable")
        conn.commit()
    return _get_item("reunion_fnc", uid)


@router.get("/demandes", response_model=list[PlanningDemandeOut])
def get_planning_demandes():
    return [_to_out(r) for r in _repo.all()]


@router.get("/items", response_model=list[PlanningItemOut])
def get_planning_items():
    return [PlanningItemOut(**item) for item in _load_all_items()]


@router.patch("/demandes/{uid}", response_model=PlanningDemandeOut)
def patch_planning_demande(uid: int, body: PlanningPatchIn):
    if not _repo.get_by_uid(uid):
        raise HTTPException(404, f"Demande #{uid} introuvable")
    fields: dict = {}
    if body.stat is not None:
        fields["statut"] = body.stat
    if body.start is not None:
        try:    fields["date_reception"] = datetime.strptime(body.start, "%Y-%m-%d").date()
        except: raise HTTPException(400, f"Format date invalide: {body.start}")
    if body.ech is not None:
        try:    fields["date_echeance"]  = datetime.strptime(body.ech,   "%Y-%m-%d").date()
        except: raise HTTPException(400, f"Format date invalide: {body.ech}")
    if not fields:
        return _to_out(_repo.get_by_uid(uid))
    return _to_out(_repo.update(uid, fields))


@router.patch("/items/{kind}/{uid}", response_model=PlanningItemOut)
def patch_planning_item(kind: str, uid: int, body: PlanningPatchIn):
    normalized_kind = _norm(kind)
    handlers = {
        "demande": _patch_demande_item,
        "campagne": _patch_campaign_item,
        "intervention": _patch_intervention_item,
        "passation": _patch_passation_item,
        "prelevement": _patch_prelevement_item,
        "echantillon": _patch_echantillon_item,
        "essai": _patch_essai_item,
        "reunion_fnc": _patch_reunion_fnc_item,
    }
    handler = handlers.get(normalized_kind)
    if not handler:
        raise HTTPException(400, f"Type planning non supporte: {kind}")
    return PlanningItemOut(**handler(uid, body))
