"""Associations entre une intervention et les représentations de son affaire.

La consultation ne crée rien. L'association explicite initialise un seul
support de nivellement pour l'intervention, quel que soit le nombre de
représentations.
"""
from __future__ import annotations

import json

from api.nivellements import ensure_nivellement_for_intervention
from app.services.implantation_store import ImplantationError, _atomic, _session


def list_intervention_representations(intervention_id: int) -> dict:
    with _session() as conn:
        if not _ready(conn):
            return {"ready": False, "representations": []}
        affaire_id = _intervention_affaire(conn, intervention_id)
        direct = _direct(conn, intervention_id)
        feuilles = _feuilles(conn, intervention_id)
        cited = _cited_by_feuilles(feuilles)
        identifiers = list(dict.fromkeys([*direct, *cited]))
        rows = []
        for representation_id in identifiers:
            published = _latest_published(conn, representation_id, affaire_id)
            if published is None and representation_id not in direct:
                continue
            users = [
                {"id": item["id"], "reference": item["reference"], "code": item["code"]}
                for item in feuilles
                if representation_id in item["representations"]
            ]
            rows.append({
                "representation_id": representation_id,
                "nom": published["nom"] if published else _nom(conn, representation_id),
                "revision_id": None if published is None else published["revision_id"],
                "revision_numero": None if published is None else published["numero"],
                "publication_nom": "" if published is None else published["publication_nom"],
                "publication_description": "" if published is None else published["description"],
                "saved_at": None if published is None else published["saved_at"],
                "etat": "publiee" if published else "sans révision publiée",
                "liee": representation_id in direct,
                "feuilles": users,
                "protegee": _protegee(conn, representation_id),
            })
        return {"ready": True, "affaire_id": affaire_id, "representations": rows}


def associate_representation(intervention_id: int, representation_id: int, actor: str) -> dict:
    def work(conn):
        if not _ready(conn):
            raise ImplantationError(503, "La relation intervention–représentation n'est pas installée.")
        affaire_id = _intervention_affaire(conn, intervention_id)
        published = _latest_published(conn, representation_id, affaire_id)
        if published is None:
            raise ImplantationError(422, "La représentation publiée n'appartient pas à l'affaire de l'intervention.")
        existing = conn.execute(
            """
            SELECT id FROM implantation.intervention_representation
            WHERE intervention_id = ? AND representation_id = ?
            """,
            (int(intervention_id), int(representation_id)),
        ).fetchone()
        if existing is None:
            conn.execute(
                """
                INSERT INTO implantation.intervention_representation (
                    intervention_id, representation_id, created_by
                ) VALUES (?, ?, ?)
                """,
                (int(intervention_id), int(representation_id), actor),
            )
        ensure_nivellement_for_intervention(conn, int(intervention_id))
        return int(intervention_id)

    _atomic(work)
    return list_intervention_representations(intervention_id)


def dissociate_representation(intervention_id: int, representation_id: int) -> dict:
    def work(conn):
        if not _ready(conn):
            raise ImplantationError(503, "La relation intervention–représentation n'est pas installée.")
        _intervention_affaire(conn, intervention_id)
        conn.execute(
            """
            DELETE FROM implantation.intervention_representation
            WHERE intervention_id = ? AND representation_id = ?
            """,
            (int(intervention_id), int(representation_id)),
        )
        return int(intervention_id)

    _atomic(work)
    return list_intervention_representations(intervention_id)


def _ready(conn) -> bool:
    row = conn.execute(
        """
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'implantation' AND table_name = 'intervention_representation'
        """
    ).fetchone()
    return row is not None


def _intervention_affaire(conn, intervention_id: int) -> int:
    row = conn.execute(
        """
        SELECT demandes.affaire_rst_id
        FROM interventions
        JOIN demandes ON demandes.id = interventions.demande_id
        WHERE interventions.id = ?
        """,
        (int(intervention_id),),
    ).fetchone()
    if row is None or row["affaire_rst_id"] is None:
        raise ImplantationError(404, "Intervention introuvable.")
    return int(row["affaire_rst_id"])


def _direct(conn, intervention_id: int) -> list[int]:
    rows = conn.execute(
        """
        SELECT representation_id
        FROM implantation.intervention_representation
        WHERE intervention_id = ?
        ORDER BY id
        """,
        (int(intervention_id),),
    ).fetchall()
    return [int(row["representation_id"]) for row in rows]


def _latest_published(conn, representation_id: int, affaire_id: int) -> dict | None:
    row = conn.execute(
        """
        SELECT representation.nom, revision.id AS revision_id, revision.numero,
               revision.nom AS publication_nom, revision.description, revision.saved_at
        FROM implantation.representation
        JOIN implantation.revision ON revision.representation_id = representation.id
        WHERE representation.id = ? AND representation.affaire_rst_id = ? AND revision.etat = 'publiee'
        ORDER BY revision.numero DESC
        LIMIT 1
        """,
        (int(representation_id), int(affaire_id)),
    ).fetchone()
    if row is None:
        return None
    return {
        "nom": row["nom"],
        "revision_id": int(row["revision_id"]),
        "numero": int(row["numero"]),
        "publication_nom": row["publication_nom"] or "",
        "description": row["description"] or "",
        "saved_at": None if row["saved_at"] is None else row["saved_at"].isoformat(),
    }


def _nom(conn, representation_id: int) -> str:
    row = conn.execute(
        "SELECT nom FROM implantation.representation WHERE id = ?",
        (int(representation_id),),
    ).fetchone()
    return "" if row is None else row["nom"]


def _feuilles(conn, intervention_id: int) -> list[dict]:
    rows = conn.execute(
        """
        SELECT id, reference, code_feuille, resultats_json
        FROM feuilles_terrain
        WHERE intervention_id = ?
        ORDER BY id
        """,
        (int(intervention_id),),
    ).fetchall()
    result = []
    for row in rows:
        result.append({
            "id": int(row["id"]),
            "reference": row["reference"] or "",
            "code": row["code_feuille"] or "",
            "representations": _representation_ids(_json_object(row["resultats_json"])),
        })
    return result


def _cited_by_feuilles(feuilles: list[dict]) -> list[int]:
    found = []
    for feuille in feuilles:
        for representation_id in feuille["representations"]:
            if representation_id not in found:
                found.append(representation_id)
    return found


def _representation_ids(payload: dict) -> list[int]:
    found = []
    preparation = payload.get("preparation") if isinstance(payload.get("preparation"), dict) else {}
    holders = []
    for key in ("surfaces", "zones"):
        items = preparation.get(key)
        if isinstance(items, list):
            holders.extend(items)
    methodes = preparation.get("methodes") if isinstance(preparation.get("methodes"), dict) else {}
    for method in methodes.values():
        if not isinstance(method, dict):
            continue
        for key in ("surfaces", "zones"):
            items = method.get(key)
            if isinstance(items, list):
                holders.extend(items)
    for item in holders:
        if not isinstance(item, dict):
            continue
        raw = str(item.get("representation_id") or "").strip()
        if raw.isdigit():
            value = int(raw)
            if value not in found:
                found.append(value)
    return found


def _protegee(conn, representation_id: int) -> bool:
    if _restitution_figee(conn, representation_id):
        return True
    if _table(conn, "core", "essai_revisions"):
        marker = f'"representation_id": {int(representation_id)}'
        compact = f'"representation_id":{int(representation_id)}'
        row = conn.execute(
            """
            SELECT 1 FROM essai_revisions
            WHERE position(? in payload::text) > 0 OR position(? in payload::text) > 0
            LIMIT 1
            """,
            (marker, compact),
        ).fetchone()
        if row is not None:
            return True
    feuilles = conn.execute(
        "SELECT resultats_json FROM feuilles_terrain WHERE resultats_json IS NOT NULL"
    ).fetchall()
    for feuille in feuilles:
        if int(representation_id) in _representation_ids(_json_object(feuille["resultats_json"])):
            return True
    return False


def _table(conn, schema: str, name: str) -> bool:
    row = conn.execute(
        """
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = ? AND table_name = ?
        """,
        (schema, name),
    ).fetchone()
    return row is not None


def _restitution_figee(conn, representation_id: int) -> bool:
    if not _table(conn, "implantation", "restitution"):
        return False
    row = conn.execute(
        """
        SELECT 1 FROM implantation.restitution
        WHERE representation_id = ? AND figee = true
        LIMIT 1
        """,
        (int(representation_id),),
    ).fetchone()
    return row is not None


def _json_object(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}
