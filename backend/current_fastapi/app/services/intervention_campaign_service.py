"""
app/services/intervention_campaign_service.py
Service campagnes base sur la table `campagnes`.
"""
from __future__ import annotations

import re
import sqlite3
import unicodedata
from datetime import datetime
from typing import Any

from app.core.database import ensure_ralab4_schema, get_db_path
from app.core.essai_reference import build_essai_reference_from_row

DB_PATH = get_db_path()
GENERIC_WORKFLOW_LABEL = "Campagne -> Preparation -> Intervention -> Essai / Prelevement -> Restitution"


def _conn():
    from app.core.database import connect_domain

    ensure_ralab4_schema()
    return connect_domain("core")


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _str(value: object) -> str:
    return str(value).strip() if value is not None else ""


def _normalize_code(code: object, fallback_label: object = "") -> str:
    raw = _str(code)
    if raw:
        ascii_code = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode("ascii")
        normalized = re.sub(r"[^A-Za-z0-9-]+", "-", ascii_code.upper())
        normalized = re.sub(r"-{2,}", "-", normalized).strip("-")
        return normalized[:16] or "CMP"

    raw_label = _str(fallback_label)
    ascii_label = unicodedata.normalize("NFKD", raw_label).encode("ascii", "ignore").decode("ascii")
    words = [word for word in re.split(r"[^A-Za-z0-9]+", ascii_label) if word]
    if not words:
        return "CMP"
    if len(words) == 1:
        return words[0][:6].upper()
    return "".join(word[0] for word in words)[:6].upper() or "CMP"


def _table_exists(conn, table: str) -> bool:
    from app.core.domain_connection import relation_exists

    return relation_exists(conn, table)


def _load_demande(conn, demande_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT id, reference, annee, labo_code FROM demandes WHERE id=?", (demande_id,)).fetchone()


def _load_campagne(conn, campagne_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM campagnes WHERE id=?", (campagne_id,)).fetchone()


def _next_reference(conn, demande: sqlite3.Row, labo_code: object = None) -> str:
    annee = int(demande["annee"]) if demande["annee"] is not None else datetime.now().year
    labo = _str(labo_code) or _str(demande["labo_code"])
    if not labo or labo.startswith("RST"):
        raise ValueError("Laboratoire d'exécution manquant pour la campagne.")
    prefix = f"{annee}-{labo}-C"
    rows = conn.execute(
        "SELECT reference FROM campagnes WHERE reference LIKE ?",
        (f"{prefix}%",),
    ).fetchall()
    indexes: list[int] = []
    for row in rows:
        match = re.match(rf"^{re.escape(prefix)}(\d+)$", _str(row["reference"]))
        if match:
            indexes.append(int(match.group(1)))
    return f"{prefix}{max(indexes, default=0) + 1:03d}"


def _is_note_technique_row(row: sqlite3.Row) -> bool:
    type_val = _str(row["type_intervention"]).lower()
    nature = _str(row["nature_reelle"]).lower() if "nature_reelle" in row.keys() else ""
    return "note technique" in type_val or nature == "note technique"


def _load_demande_scope_interventions(conn: sqlite3.Connection, demande_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT id, reference, date_intervention, date_fin, date_envoi, type_intervention, sujet, statut,
               technicien, geotechnicien, nature_reelle, campagne_id
        FROM interventions
        WHERE demande_id=?
          AND campagne_id IS NULL
          AND (
            LOWER(COALESCE(type_intervention, '')) LIKE '%note technique%'
            OR LOWER(COALESCE(nature_reelle, '')) LIKE '%note technique%'
          )
        ORDER BY COALESCE(date_intervention, ''), COALESCE(reference, ''), id
        """,
        (demande_id,),
    ).fetchall()


def _load_interventions(conn, demande_id: int, campagne_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT id, reference, date_intervention, date_fin, date_envoi, type_intervention, sujet, statut,
               technicien, geotechnicien, nature_reelle, campagne_id
        FROM interventions
        WHERE demande_id=? AND campagne_id=?
        ORDER BY COALESCE(date_intervention, ''), COALESCE(reference, ''), id
        """,
        (demande_id, campagne_id),
    ).fetchall()


def _intervention_nav_item(conn: sqlite3.Connection, intervention: sqlite3.Row) -> dict[str, Any]:
    intervention_id = int(intervention["id"])
    essais = _load_essais_for_intervention(conn, intervention_id)
    count = len(essais)
    latest = essais[0] if essais else None
    campagne_id = intervention["campagne_id"] if "campagne_id" in intervention.keys() else None
    return {
        "uid": intervention_id,
        "reference": _str(intervention["reference"]),
        "date_intervention": _str(intervention["date_intervention"]),
        "date_fin": _str(intervention["date_fin"]) if "date_fin" in intervention.keys() else "",
        "date_envoi": _str(intervention["date_envoi"]) if "date_envoi" in intervention.keys() else "",
        "type_intervention": _str(intervention["type_intervention"]),
        "sujet": _str(intervention["sujet"]),
        "statut": _str(intervention["statut"]),
        "technicien": _str(intervention["technicien"]) if "technicien" in intervention.keys() else "",
        "geotechnicien": _str(intervention["geotechnicien"]) if "geotechnicien" in intervention.keys() else "",
        "campagne_id": int(campagne_id) if campagne_id is not None else None,
        "is_demande_scope": _is_note_technique_row(intervention) and campagne_id is None,
        "essai_count": count,
        "essai_uid": int(latest["id"]) if latest else None,
        "essai_reference": _str(latest["reference"]) if latest else "",
        "essai_statut": _str(latest["statut"]) if latest else "",
    }


def _load_essais_for_intervention(conn, intervention_id: int) -> list[sqlite3.Row]:
    if not _table_exists(conn, "essais"):
        return []
    rows = conn.execute(
        """
        SELECT
            e.id,
            e.essai_code,
            e.statut,
            e.date_debut,
            i.reference AS intervention_reference,
            d.reference AS demande_reference,
            ech.reference AS echantillon_reference,
            COALESCE(ech.labo_code, d.labo_code) AS labo_code
        FROM essais e
        LEFT JOIN interventions i ON i.id = e.intervention_id
        LEFT JOIN echantillons ech ON ech.id = e.echantillon_id
        LEFT JOIN demandes d ON d.id = COALESCE(ech.demande_id, i.demande_id)
        WHERE e.intervention_id=?
        ORDER BY COALESCE(e.date_debut, e.created_at) DESC, e.id DESC
        """,
        (intervention_id,),
    ).fetchall()
    enriched = []
    for row in rows:
        payload = dict(row)
        payload["reference"] = build_essai_reference_from_row(payload)
        enriched.append(payload)
    return enriched


def _campagne_to_dict(conn, demande: sqlite3.Row, campagne: sqlite3.Row) -> dict[str, Any]:
    campagne_data = dict(campagne)
    demande_data = dict(demande)
    interventions = _load_interventions(conn, int(demande_data["id"]), int(campagne_data["id"]))
    essai_count = 0
    interventions_with_essais = 0
    intervention_items = []

    for intervention in interventions:
        item = _intervention_nav_item(conn, intervention)
        count = int(item.get("essai_count") or 0)
        essai_count += count
        if count:
            interventions_with_essais += 1
        intervention_items.append(item)

    intervention_count = len(intervention_items)
    pending_count = max(intervention_count - interventions_with_essais, 0)
    if intervention_count == 0:
        next_step = "Ajouter la premiere intervention a la campagne."
    elif pending_count:
        next_step = "Completer les interventions et rattacher les essais."
    else:
        next_step = "Relire la campagne et finaliser la restitution."

    return {
        "uid": int(campagne_data["id"]),
        "reference": _str(campagne_data["reference"]),
        "label": _str(campagne_data["label"]),
        "type_campagne": _str(campagne_data.get("type_campagne", "")),
        "code": _str(campagne_data.get("code", "")),
        "designation": _str(campagne_data.get("designation", "")),
        "zone_scope": _str(campagne_data.get("zone_scope", "")),
        "temporalite": _str(campagne_data.get("temporalite", "")),
        "programme_specifique": _str(campagne_data.get("programme_specifique", "")),
        "nb_points_prevus": _str(campagne_data.get("nb_points_prevus", "")),
        "types_essais_prevus": _str(campagne_data.get("types_essais_prevus", "")),
        "date_debut_prevue": _str(campagne_data.get("date_debut_prevue", "")),
        "date_fin_prevue": _str(campagne_data.get("date_fin_prevue", "")),
        "priorite": _str(campagne_data.get("priorite", "Normale")),
        "responsable_technique": _str(campagne_data.get("responsable_technique", "")),
        "attribue_a": _str(campagne_data.get("attribue_a", "")),
        "criteres_controle": _str(campagne_data.get("criteres_controle", "")),
        "livrables_attendus": _str(campagne_data.get("livrables_attendus", "")),
        "zone_type": _str(campagne_data.get("zone_type", "")),
        "comparison_group": _str(campagne_data.get("comparison_group", "")),
        "pk_debut": _str(campagne_data.get("pk_debut", "")),
        "pk_fin": _str(campagne_data.get("pk_fin", "")),
        "voie": _str(campagne_data.get("voie", "")),
        "sens": _str(campagne_data.get("sens", "")),
        "cote": _str(campagne_data.get("cote", "")),
        "planche": _str(campagne_data.get("planche", "")),
        "longueur_ml": _str(campagne_data.get("longueur_ml", "")),
        "zone_transition": _str(campagne_data.get("zone_transition", "")),
        "responsable_innovation": _str(campagne_data.get("responsable_innovation", "")),
        "responsable_travaux": _str(campagne_data.get("responsable_travaux", "")),
        "responsable_controle": _str(campagne_data.get("responsable_controle", "")),
        "responsable_suivi": _str(campagne_data.get("responsable_suivi", "")),
        "intervention_plan": _str(campagne_data.get("intervention_plan", "")),
        "notes": _str(campagne_data.get("notes", "")),
        "statut": _str(campagne_data.get("statut", "")),
        "workflow_label": _str(campagne_data.get("workflow_label", "")),
        "intervention_count": intervention_count,
        "essai_count": essai_count,
        "pending_intervention_count": pending_count,
        "intervention_uids": [item["uid"] for item in intervention_items],
        "interventions": intervention_items,
        "next_step": next_step,
        "preparation_status": _str(campagne_data.get("statut", "\u00c0 cadrer")),
        "steps": [
            {"code": "campagne", "label": "Campagne", "status": _str(campagne_data.get("statut", "")) or "\u00c0 cadrer"},
            {"code": "intervention", "label": "Interventions", "status": f"{intervention_count} intervention(s) liee(s)"},
            {"code": "essai", "label": "Essais", "status": f"{essai_count} essai(s)" if essai_count else "Aucun essai"},
            {"code": "rapport", "label": "Restitution", "status": "A produire"},
        ],
        "demande_uid": int(demande_data["id"]),
        "demande_reference": _str(demande_data["reference"]),
    }


def list_campaigns_for_demande(demande_id: int, preparation_phase: str = "") -> list[dict[str, Any]]:
    with _conn() as conn:
        demande = _load_demande(conn, demande_id)
        if demande is None:
            raise LookupError(f"Demande #{demande_id} introuvable")
        rows = conn.execute(
            """
            SELECT * FROM campagnes
            WHERE demande_id=? AND COALESCE(statut, '') != 'Archivée'
            ORDER BY COALESCE(reference, ''), id
            """,
            (demande_id,),
        ).fetchall()
        return [_campagne_to_dict(conn, demande, row) for row in rows]


def list_demande_scope_notes_techniques(demande_id: int) -> list[dict[str, Any]]:
    """Notes techniques rattachées à la demande (sans campagne)."""
    with _conn() as conn:
        rows = _load_demande_scope_interventions(conn, demande_id)
        return [_intervention_nav_item(conn, row) for row in rows]


def create_campaign(
    demande_id: int,
    *,
    code: object = "",
    label: object = "Campagne",
    designation: object = "",
    zone_scope: object = "",
    temporalite: object = "",
    programme_specifique: object = "",
    nb_points_prevus: object = "",
    types_essais_prevus: object = "",
    notes: object = "",
    statut: object = "\u00c0 cadrer",
    date_debut_prevue: object = "",
    date_fin_prevue: object = "",
    priorite: object = "Normale",
    responsable_technique: object = "",
    attribue_a: object = "",
    criteres_controle: object = "",
    livrables_attendus: object = "",
    zone_type: object = "",
    comparison_group: object = "",
    pk_debut: object = "",
    pk_fin: object = "",
    voie: object = "",
    sens: object = "",
    cote: object = "",
    planche: object = "",
    longueur_ml: object = "",
    zone_transition: object = "",
    responsable_innovation: object = "",
    responsable_travaux: object = "",
    responsable_controle: object = "",
    responsable_suivi: object = "",
    labo_code: object = None,
) -> dict[str, Any]:
    with _conn() as conn:
        demande = _load_demande(conn, demande_id)
        if demande is None:
            raise LookupError(f"Demande #{demande_id} introuvable")

        now = _now()
        normalized_label = _str(label) or "Campagne"
        normalized_code = _normalize_code(code, normalized_label)
        cursor = conn.execute(
            """
            INSERT INTO campagnes (
                demande_id, reference, label, type_campagne, code, designation,
                zone_scope, temporalite, programme_specifique, nb_points_prevus, types_essais_prevus,
                date_debut_prevue, date_fin_prevue, priorite, responsable_technique, attribue_a,
                criteres_controle, livrables_attendus, zone_type, comparison_group, pk_debut, pk_fin,
                voie, sens, cote, planche, longueur_ml, zone_transition,
                responsable_innovation, responsable_travaux, responsable_controle, responsable_suivi,
                notes, statut, workflow_label, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                int(demande_id),
                _next_reference(conn, demande, labo_code),
                normalized_label,
                normalized_code,
                normalized_code,
                _str(designation),
                _str(zone_scope),
                _str(temporalite),
                _str(programme_specifique),
                _str(nb_points_prevus),
                _str(types_essais_prevus),
                _str(date_debut_prevue),
                _str(date_fin_prevue),
                _str(priorite) or "Normale",
                _str(responsable_technique),
                _str(attribue_a),
                _str(criteres_controle),
                _str(livrables_attendus),
                _str(zone_type),
                _str(comparison_group),
                _str(pk_debut),
                _str(pk_fin),
                _str(voie),
                _str(sens),
                _str(cote),
                _str(planche),
                _str(longueur_ml),
                _str(zone_transition),
                _str(responsable_innovation),
                _str(responsable_travaux),
                _str(responsable_controle),
                _str(responsable_suivi),
                _str(notes),
                _str(statut) or "\u00c0 cadrer",
                GENERIC_WORKFLOW_LABEL,
                now,
                now,
            ),
        )
        campagne = _load_campagne(conn, int(cursor.lastrowid))
        conn.commit()
        if campagne is None:
            raise LookupError("Campagne nouvellement creee introuvable")
        return _campagne_to_dict(conn, demande, campagne)


def update_campaign(
    campaign_id: int,
    *,
    code: object | None = None,
    label: object | None = None,
    designation: object | None = None,
    zone_scope: object | None = None,
    temporalite: object | None = None,
    programme_specifique: object | None = None,
    nb_points_prevus: object | None = None,
    types_essais_prevus: object | None = None,
    notes: object | None = None,
    statut: object | None = None,
    date_debut_prevue: object | None = None,
    date_fin_prevue: object | None = None,
    priorite: object | None = None,
    responsable_technique: object | None = None,
    attribue_a: object | None = None,
    criteres_controle: object | None = None,
    livrables_attendus: object | None = None,
    zone_type: object | None = None,
    comparison_group: object | None = None,
    pk_debut: object | None = None,
    pk_fin: object | None = None,
    voie: object | None = None,
    sens: object | None = None,
    cote: object | None = None,
    planche: object | None = None,
    longueur_ml: object | None = None,
    zone_transition: object | None = None,
    responsable_innovation: object | None = None,
    responsable_travaux: object | None = None,
    responsable_controle: object | None = None,
    responsable_suivi: object | None = None,
    intervention_plan: object | None = None,
) -> dict[str, Any]:
    with _conn() as conn:
        campagne = _load_campagne(conn, campaign_id)
        if campagne is None:
            raise LookupError(f"Campagne #{campaign_id} introuvable")
        demande = _load_demande(conn, int(campagne["demande_id"]))
        if demande is None:
            raise LookupError("Demande introuvable")

        updates: dict[str, Any] = {}
        if code is not None or label is not None:
            normalized_code = _normalize_code(
                code if code is not None else campagne["code"],
                _str(label) if label is not None else _str(campagne["label"]),
            )
            updates["code"] = normalized_code
            updates["type_campagne"] = normalized_code
        if label is not None:
            updates["label"] = _str(label) or "Campagne"
        if designation is not None:
            updates["designation"] = _str(designation)
        if zone_scope is not None:
            updates["zone_scope"] = _str(zone_scope)
        if temporalite is not None:
            updates["temporalite"] = _str(temporalite)
        if programme_specifique is not None:
            updates["programme_specifique"] = _str(programme_specifique)
        if nb_points_prevus is not None:
            updates["nb_points_prevus"] = _str(nb_points_prevus)
        if types_essais_prevus is not None:
            updates["types_essais_prevus"] = _str(types_essais_prevus)
        if notes is not None:
            updates["notes"] = _str(notes)
        if statut is not None:
            updates["statut"] = _str(statut) or "\u00c0 cadrer"
        if date_debut_prevue is not None:
            updates["date_debut_prevue"] = _str(date_debut_prevue)
        if date_fin_prevue is not None:
            updates["date_fin_prevue"] = _str(date_fin_prevue)
        if priorite is not None:
            updates["priorite"] = _str(priorite) or "Normale"
        if responsable_technique is not None:
            updates["responsable_technique"] = _str(responsable_technique)
        if attribue_a is not None:
            updates["attribue_a"] = _str(attribue_a)
        if criteres_controle is not None:
            updates["criteres_controle"] = _str(criteres_controle)
        if livrables_attendus is not None:
            updates["livrables_attendus"] = _str(livrables_attendus)
        if zone_type is not None:
            updates["zone_type"] = _str(zone_type)
        if comparison_group is not None:
            updates["comparison_group"] = _str(comparison_group)
        if pk_debut is not None:
            updates["pk_debut"] = _str(pk_debut)
        if pk_fin is not None:
            updates["pk_fin"] = _str(pk_fin)
        if voie is not None:
            updates["voie"] = _str(voie)
        if sens is not None:
            updates["sens"] = _str(sens)
        if cote is not None:
            updates["cote"] = _str(cote)
        if planche is not None:
            updates["planche"] = _str(planche)
        if longueur_ml is not None:
            updates["longueur_ml"] = _str(longueur_ml)
        if zone_transition is not None:
            updates["zone_transition"] = _str(zone_transition)
        if responsable_innovation is not None:
            updates["responsable_innovation"] = _str(responsable_innovation)
        if responsable_travaux is not None:
            updates["responsable_travaux"] = _str(responsable_travaux)
        if responsable_controle is not None:
            updates["responsable_controle"] = _str(responsable_controle)
        if responsable_suivi is not None:
            updates["responsable_suivi"] = _str(responsable_suivi)
        if intervention_plan is not None:
            updates["intervention_plan"] = _str(intervention_plan)

        if not updates:
            return _campagne_to_dict(conn, demande, campagne)

        updates["updated_at"] = _now()
        clause = ", ".join(f"{column}=?" for column in updates)
        conn.execute(
            f"UPDATE campagnes SET {clause} WHERE id=?",
            list(updates.values()) + [campaign_id],
        )
        updated = _load_campagne(conn, campaign_id)
        conn.commit()
        if updated is None:
            raise LookupError(f"Campagne #{campaign_id} introuvable apres mise a jour")
        return _campagne_to_dict(conn, demande, updated)


def attach_intervention_to_campaign(intervention_id: int, campaign_id: int) -> dict[str, int]:
    with _conn() as conn:
        intervention = conn.execute(
            "SELECT id, demande_id FROM interventions WHERE id=?",
            (intervention_id,),
        ).fetchone()
        if intervention is None:
            raise LookupError(f"Intervention #{intervention_id} introuvable")

        campagne = conn.execute(
            "SELECT id, demande_id FROM campagnes WHERE id=?",
            (campaign_id,),
        ).fetchone()
        if campagne is None:
            raise LookupError(f"Campagne #{campaign_id} introuvable")
        if int(intervention["demande_id"]) != int(campagne["demande_id"]):
            raise ValueError("La campagne n'appartient pas a la meme demande que l'intervention.")

        conn.execute(
            "UPDATE interventions SET campagne_id=?, updated_at=? WHERE id=?",
            (campaign_id, _now(), intervention_id),
        )
        conn.commit()
        return {"campaign_id": campaign_id, "intervention_id": intervention_id}


def delete_campaign(campaign_id: int) -> dict[str, Any]:
    with _conn() as conn:
        campagne = _load_campagne(conn, campaign_id)
        if campagne is None:
            raise LookupError(f"Campagne #{campaign_id} introuvable")
        linked = conn.execute(
            "SELECT COUNT(*) AS c FROM interventions WHERE campagne_id=?",
            (campaign_id,),
        ).fetchone()
        if int(linked["c"] or 0) > 0:
            raise ValueError(
                "Impossible de supprimer une campagne avec des interventions rattachees. "
                "Archivez-la ou deplacez les interventions."
            )
        conn.execute("DELETE FROM campagnes WHERE id=?", (campaign_id,))
        conn.commit()
        return {"deleted": True, "uid": campaign_id, "reference": _str(campagne["reference"])}


def archive_campaign(campaign_id: int) -> dict[str, Any]:
    with _conn() as conn:
        row = conn.execute(
            """
            SELECT d.id, d.reference, d.annee, d.labo_code
            FROM campagnes c
            JOIN demandes d ON d.id = c.demande_id
            WHERE c.id=?
            """,
            (campaign_id,),
        ).fetchone()
        campagne = _load_campagne(conn, campaign_id)
        if campagne is None or row is None:
            raise LookupError(f"Campagne #{campaign_id} introuvable")
        demande = row
        now = _now()
        conn.execute(
            "UPDATE campagnes SET statut=?, updated_at=? WHERE id=?",
            ("Archivée", now, campaign_id),
        )
        conn.commit()
        updated = _load_campagne(conn, campaign_id)
        return _campagne_to_dict(conn, demande, updated)
