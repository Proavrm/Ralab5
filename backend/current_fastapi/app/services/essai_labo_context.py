"""Laboratoire responsable d'un essai — toujours résolu côté serveur."""
from __future__ import annotations

from typing import Any

from app.services.feuille_rapport_validation_service import parse_resultats_payload
from app.services.lab_geo_catalog import normalize_labo_code


class EquipmentLabMismatch(ValueError):
    """Association de matériel refusée : laboratoire incompatible ou absent."""


def _positive_int(value: Any) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _cell(row: Any, key: str) -> Any:
    if row is None:
        return None
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return None


def resolve_essai_labo_code(
    conn,
    essai_uid=None,
    echantillon_id=None,
    intervention_id=None,
    demande_id=None,
) -> str:
    """Code laboratoire de l'essai, jamais celui de la session utilisateur.

    Priorité :
    - essai existant : contexte lu via essai_uid (échantillon / intervention)
    - essai labo : echantillon.labo_code, sinon demande
    - essai / feuille terrain : intervention.labo_code, sinon demande
    """
    essai_id = _positive_int(essai_uid)
    ech_id = _positive_int(echantillon_id)
    int_id = _positive_int(intervention_id)
    dem_id = _positive_int(demande_id)

    if essai_id is not None:
        row = conn.execute(
            "SELECT echantillon_id, intervention_id FROM essais WHERE id = ?",
            (essai_id,),
        ).fetchone()
        if row is None:
            return ""
        ech_id = _positive_int(_cell(row, "echantillon_id"))
        int_id = _positive_int(_cell(row, "intervention_id"))
        dem_id = None

    ech_labo = ""
    int_labo = ""
    dem_labo = ""

    if ech_id is not None:
        row = conn.execute(
            """
            SELECT ech.labo_code AS ech_labo, d.labo_code AS dem_labo
            FROM echantillons ech
            JOIN demandes d ON d.id = ech.demande_id
            WHERE ech.id = ?
            """,
            (ech_id,),
        ).fetchone()
        if row is not None:
            ech_labo = str(_cell(row, "ech_labo") or "").strip()
            dem_labo = str(_cell(row, "dem_labo") or "").strip()

    if int_id is not None:
        row = conn.execute(
            """
            SELECT i.labo_code AS int_labo, d.labo_code AS dem_labo
            FROM interventions i
            JOIN demandes d ON d.id = i.demande_id
            WHERE i.id = ?
            """,
            (int_id,),
        ).fetchone()
        if row is not None:
            int_labo = str(_cell(row, "int_labo") or "").strip()
            if not dem_labo:
                dem_labo = str(_cell(row, "dem_labo") or "").strip()

    if dem_id is not None and not dem_labo:
        row = conn.execute(
            "SELECT labo_code FROM demandes WHERE id = ?",
            (dem_id,),
        ).fetchone()
        if row is not None:
            dem_labo = str(_cell(row, "labo_code") or "").strip()

    if ech_id is not None:
        chosen = ech_labo or dem_labo
    elif int_id is not None:
        chosen = int_labo or dem_labo
    else:
        chosen = dem_labo
    return normalize_labo_code(chosen)


def collect_equipment_ids(payload: Any) -> set[int]:
    """Tous les equipment_id présents dans un JSON d'essai / feuille."""
    found: set[int] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            equipment_id = _positive_int(node.get("equipment_id"))
            if equipment_id is not None:
                found.add(equipment_id)
            for value in node.values():
                walk(value)
            return
        if isinstance(node, list):
            for item in node:
                walk(item)

    if isinstance(payload, str):
        walk(parse_resultats_payload(payload))
    else:
        walk(payload if isinstance(payload, (dict, list)) else parse_resultats_payload(payload))
    return found


def assert_trial_equipment_lab(
    conn,
    payload: Any,
    *,
    previous_payload: Any = None,
    essai_uid=None,
    echantillon_id=None,
    intervention_id=None,
    demande_id=None,
) -> None:
    """Refuse les nouveaux equipment_id d'un autre laboratoire (politique A)."""
    incoming = collect_equipment_ids(payload) - collect_equipment_ids(previous_payload)
    if not incoming:
        return
    labo = resolve_essai_labo_code(
        conn,
        essai_uid=essai_uid,
        echantillon_id=echantillon_id,
        intervention_id=intervention_id,
        demande_id=demande_id,
    )
    if not labo:
        raise EquipmentLabMismatch("Laboratoire de l'essai introuvable.")
    for equipment_id in sorted(incoming):
        row = conn.execute(
            "SELECT labo_code FROM qualite_equipment WHERE id = ?",
            (equipment_id,),
        ).fetchone()
        if row is None:
            raise EquipmentLabMismatch("Équipement introuvable.")
        equipment_labo = normalize_labo_code(_cell(row, "labo_code"))
        if not equipment_labo or equipment_labo != labo:
            raise EquipmentLabMismatch(
                "Impossible d'associer un matériel d'un autre laboratoire."
            )
