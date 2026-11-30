"""Points d'implantation dans le référentiel de l'affaire.

Un point n'appartient pas à une révision graphique. L'association désigne
une ligne PMT déjà enregistrée et n'en crée pas une autre.
"""
from __future__ import annotations

import json

from app.services.feuille_rapport_validation_service import is_feuille_rapport_locked
from app.core.domain_connection import DatabaseIntegrityError
from app.services.implantation_store import (
    ImplantationError,
    _read,
    _session,
    _atomic,
)

_SYMBOLS = {"cercle", "carre", "triangle", "croix"}
_STATES = {"previsionnel", "realise"}


def list_published(affaire_id: int) -> list[dict]:
    with _session() as conn:
        rows = conn.execute(
            """
            SELECT representation.id AS representation_id, representation.nom,
                   representation.referentiel_id, revision.id AS revision_id, revision.numero
            FROM implantation.representation
            JOIN implantation.revision ON revision.representation_id = representation.id
            WHERE representation.affaire_rst_id = ? AND revision.etat = 'publiee'
            ORDER BY representation.nom, revision.numero
            """,
            (int(affaire_id),),
        ).fetchall()
    return [_published_row(row) for row in rows]


def list_points(representation_id: int) -> list[dict]:
    with _session() as conn:
        referentiel_id = _referentiel_of(conn, representation_id)
        return _points(conn, referentiel_id)


def create_point(representation_id: int, payload: dict, actor: str) -> dict:
    def work(conn):
        referentiel_id, affaire_id = _published_referentiel(conn, representation_id)
        point_id = conn.execute(
            """
            INSERT INTO implantation.point (
                referentiel_id, affaire_rst_id, client_key, identification, symbole,
                couleur, etat, x, y, created_by, updated_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            RETURNING id
            """,
            (
                referentiel_id,
                affaire_id,
                _next_key(conn, referentiel_id),
                _label(payload.get("identification")),
                _symbol(payload.get("symbole")),
                _color(payload.get("couleur")),
                _state(payload.get("etat")),
                _coordinate(payload.get("x")),
                _coordinate(payload.get("y")),
                actor,
                actor,
            ),
        ).fetchone()[0]
        return _one(conn, int(point_id))

    return _atomic(work)


def update_point(point_id: int, payload: dict, actor: str) -> dict:
    def work(conn):
        current = _owned(conn, point_id)
        conn.execute(
            """
            UPDATE implantation.point
            SET identification = ?, symbole = ?, couleur = ?, etat = ?, x = ?, y = ?,
                updated_at = now(), updated_by = ?
            WHERE id = ?
            """,
            (
                _label(payload.get("identification", current["identification"])),
                _symbol(payload.get("symbole", current["symbole"])),
                _color(payload.get("couleur", current["couleur"])),
                _state(payload.get("etat", current["etat"])),
                _coordinate(payload.get("x", current["x"])),
                _coordinate(payload.get("y", current["y"])),
                actor,
                int(point_id),
            ),
        )
        return _one(conn, int(point_id))

    return _atomic(work)


def delete_point(point_id: int) -> dict:
    def work(conn):
        current = _owned(conn, point_id)
        if current["objet_kind"]:
            raise ImplantationError(409, "Ce point est associé à un sondage.")
        conn.execute("DELETE FROM implantation.point WHERE id = ?", (int(point_id),))
        return {"id": int(point_id), "deleted": True}

    return _atomic(work)


def pmt_context(feuille_id: int) -> dict:
    with _session() as conn:
        feuille = _feuille(conn, feuille_id)
        rows = conn.execute(
            """
            SELECT representation.id AS representation_id, representation.nom,
                   representation.referentiel_id, revision.id AS revision_id, revision.numero
            FROM implantation.representation
            JOIN implantation.revision ON revision.representation_id = representation.id
            WHERE representation.affaire_rst_id = ? AND revision.etat = 'publiee'
            ORDER BY representation.nom, revision.numero
            """,
            (feuille["affaire_id"],),
        ).fetchall()
        return {
            "feuille_id": feuille["id"],
            "affaire_id": feuille["affaire_id"],
            "feuille_reference": feuille["reference"],
            "intervention_reference": feuille["intervention_reference"],
            "sondages": feuille["sondages"],
            "publications": [_published_row(row) for row in rows],
        }


def associate_point(point_id: int, payload: dict, actor: str) -> dict:
    def work(conn):
        current = _owned(conn, point_id)
        cle = str(payload.get("objet_cle") or "").strip()
        if not cle:
            conn.execute(
                """
                UPDATE implantation.point
                SET objet_kind = '', feuille_id = NULL, objet_cle = '',
                    updated_at = now(), updated_by = ?
                WHERE id = ?
                """,
                (actor, int(point_id)),
            )
            return _one(conn, int(point_id))
        feuille = _feuille(conn, int(payload.get("feuille_id") or 0))
        if feuille["affaire_id"] != current["affaire_id"]:
            raise ImplantationError(422, "Le sondage n'appartient pas à l'affaire du plan.")
        row = next((item for item in feuille["sondages"] if item["cle"] == cle), None)
        if row is None:
            raise ImplantationError(422, "Sondage introuvable.")
        try:
            conn.execute(
                """
                UPDATE implantation.point
                SET objet_kind = 'pmt_ligne', feuille_id = ?, objet_cle = ?,
                    identification = ?, updated_at = now(), updated_by = ?
                WHERE id = ?
                """,
                (feuille["id"], cle, row["identification"], actor, int(point_id)),
            )
        except DatabaseIntegrityError as exc:
            raise ImplantationError(409, "Ce sondage est déjà associé.") from exc
        return _one(conn, int(point_id))

    return _atomic(work)


def prepare_restitution(feuille_id: int, revision_id: int, actor: str) -> dict:
    with _session() as conn:
        preview = _feuille(conn, feuille_id)
        locked = is_feuille_rapport_locked(preview["payload"])
    if locked:
        def freeze(conn):
            conn.execute(
                "UPDATE implantation.restitution SET figee = true WHERE feuille_id = ?",
                (int(feuille_id),),
            )
        _atomic(freeze)
        raise ImplantationError(409, "La restitution du rapport émis est figée.")

    def work(conn):
        feuille = _feuille(conn, feuille_id)
        if is_feuille_rapport_locked(feuille["payload"]):
            raise ImplantationError(409, "La restitution du rapport émis est figée.")
        document = _read(conn, 0, revision_id=int(revision_id))
        if int(document["affaire_id"]) != feuille["affaire_id"]:
            raise ImplantationError(422, "La révision publiée n'appartient pas à l'affaire.")
        points = [
            point for point in _points(conn, int(document["referentiel_id"]))
            if point["feuille_id"] == feuille["id"]
        ]
        if not points:
            raise ImplantationError(422, "Aucun sondage n'est positionné sur ce plan.")
        existing = conn.execute(
            "SELECT id FROM implantation.restitution WHERE feuille_id = ?",
            (feuille["id"],),
        ).fetchone()
        if existing is None:
            restitution_id = conn.execute(
                """
                INSERT INTO implantation.restitution (
                    feuille_id, revision_id, representation_id, created_by
                ) VALUES (?, ?, ?, ?)
                RETURNING id
                """,
                (feuille["id"], int(document["revision_id"]), int(document["id"]), actor),
            ).fetchone()[0]
        else:
            restitution_id = int(existing["id"])
            conn.execute(
                """
                UPDATE implantation.restitution
                SET revision_id = ?, representation_id = ?, figee = false
                WHERE id = ?
                """,
                (int(document["revision_id"]), int(document["id"]), restitution_id),
            )
            conn.execute(
                "DELETE FROM implantation.restitution_point WHERE restitution_id = ?",
                (restitution_id,),
            )
        for point in points:
            conn.execute(
                """
                INSERT INTO implantation.restitution_point (
                    restitution_id, point_id, identification, symbole, couleur, etat, x, y
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    restitution_id, point["id"], point["identification"], point["symbole"],
                    point["couleur"], point["etat"], point["x"], point["y"],
                ),
            )
        return int(feuille["id"])

    return read_restitution(_atomic(work))


def read_restitution(feuille_id: int) -> dict:
    with _session() as conn:
        head = conn.execute(
            """
            SELECT id, revision_id, figee
            FROM implantation.restitution WHERE feuille_id = ?
            """,
            (int(feuille_id),),
        ).fetchone()
        if head is None:
            raise ImplantationError(404, "Aucune restitution d'implantation.")
        document = _read(conn, 0, revision_id=int(head["revision_id"]))
        rows = conn.execute(
            """
            SELECT point_id, identification, symbole, couleur, etat, x, y
            FROM implantation.restitution_point
            WHERE restitution_id = ?
            ORDER BY id
            """,
            (int(head["id"]),),
        ).fetchall()
        document["calages"] = []
        document["restitution"] = {
            "figee": bool(head["figee"]),
            "points": [
                {
                    "id": None if row["point_id"] is None else int(row["point_id"]),
                    "identification": row["identification"],
                    "symbole": row["symbole"],
                    "couleur": row["couleur"],
                    "etat": row["etat"],
                    "x": row["x"],
                    "y": row["y"],
                }
                for row in rows
            ],
        }
        return document


def _published_referentiel(conn, representation_id: int) -> tuple[int, int]:
    row = conn.execute(
        """
        SELECT representation.referentiel_id, representation.affaire_rst_id
        FROM implantation.representation
        WHERE representation.id = ?
          AND EXISTS (
            SELECT 1 FROM implantation.revision
            WHERE representation_id = representation.id AND etat = 'publiee'
          )
        """,
        (int(representation_id),),
    ).fetchone()
    if row is None:
        raise ImplantationError(422, "Publiez le plan avant d'implanter un point.")
    return int(row["referentiel_id"]), int(row["affaire_rst_id"])


def _referentiel_of(conn, representation_id: int) -> int:
    row = conn.execute(
        "SELECT referentiel_id FROM implantation.representation WHERE id = ?",
        (int(representation_id),),
    ).fetchone()
    if row is None:
        raise ImplantationError(404, "Assemblage introuvable.")
    return int(row["referentiel_id"])


def _points(conn, referentiel_id: int) -> list[dict]:
    rows = conn.execute(
        """
        SELECT id, client_key, identification, symbole, couleur, etat, x, y,
               objet_kind, feuille_id, objet_cle, affaire_rst_id
        FROM implantation.point
        WHERE referentiel_id = ?
        ORDER BY id
        """,
        (int(referentiel_id),),
    ).fetchall()
    result = []
    for row in rows:
        item = _public(row)
        if item["objet_kind"] == "pmt_ligne" and item["feuille_id"] is not None:
            label = _live_label(conn, item["feuille_id"], item["objet_cle"])
            if label:
                item["identification"] = label
        result.append(item)
    return result


def _one(conn, point_id: int) -> dict:
    row = conn.execute(
        """
        SELECT id, client_key, identification, symbole, couleur, etat, x, y,
               objet_kind, feuille_id, objet_cle, affaire_rst_id, referentiel_id
        FROM implantation.point WHERE id = ?
        """,
        (int(point_id),),
    ).fetchone()
    if row is None:
        raise ImplantationError(404, "Point introuvable.")
    return _public(row)


def _owned(conn, point_id: int) -> dict:
    return _one(conn, point_id)


def _public(row) -> dict:
    return {
        "id": int(row["id"]),
        "client_key": row["client_key"],
        "identification": row["identification"] or "",
        "symbole": row["symbole"],
        "couleur": row["couleur"],
        "etat": row["etat"],
        "x": row["x"],
        "y": row["y"],
        "objet_kind": row["objet_kind"] or "",
        "feuille_id": None if row["feuille_id"] is None else int(row["feuille_id"]),
        "objet_cle": row["objet_cle"] or "",
        "affaire_id": int(row["affaire_rst_id"]),
    }


def _live_label(conn, feuille_id: int, cle: str) -> str:
    try:
        feuille = _feuille(conn, feuille_id)
    except ImplantationError:
        return ""
    row = next((item for item in feuille["sondages"] if item["cle"] == cle), None)
    return "" if row is None else row["identification"]


def _feuille(conn, feuille_id: int) -> dict:
    row = conn.execute(
        """
        SELECT feuilles_terrain.id, feuilles_terrain.reference, feuilles_terrain.code_feuille,
               feuilles_terrain.resultats_json, interventions.reference AS intervention_reference,
               COALESCE(demande_feuille.affaire_rst_id, demande_intervention.affaire_rst_id) AS affaire_id
        FROM feuilles_terrain
        LEFT JOIN demandes AS demande_feuille ON demande_feuille.id = feuilles_terrain.demande_id
        LEFT JOIN interventions ON interventions.id = feuilles_terrain.intervention_id
        LEFT JOIN demandes AS demande_intervention ON demande_intervention.id = interventions.demande_id
        WHERE feuilles_terrain.id = ?
        """,
        (int(feuille_id),),
    ).fetchone()
    if row is None or str(row["code_feuille"] or "").upper() != "PMT":
        raise ImplantationError(404, "Fiche PMT introuvable.")
    payload = _json_object(row["resultats_json"])
    affaire_id = None if row["affaire_id"] is None else int(row["affaire_id"])
    if affaire_id is None:
        raise ImplantationError(422, "La fiche PMT n'est pas rattachée à une affaire.")
    return {
        "id": int(row["id"]),
        "reference": row["reference"] or "",
        "intervention_reference": row["intervention_reference"] or "",
        "affaire_id": affaire_id,
        "payload": payload,
        "sondages": _sondages(payload),
    }


def _sondages(payload: dict) -> list[dict]:
    rows = payload.get("points_rows")
    if not isinstance(rows, list):
        return []
    result = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        cle = str(row.get("id") or "").strip()
        if not cle:
            continue
        result.append({
            "cle": cle,
            "identification": str(row.get("point") or cle).strip() or cle,
            "previsionnel": bool(row.get("previsionnel")),
        })
    return result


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


def _next_key(conn, referentiel_id: int) -> str:
    rows = conn.execute(
        "SELECT client_key FROM implantation.point WHERE referentiel_id = ?",
        (int(referentiel_id),),
    ).fetchall()
    highest = 0
    for row in rows:
        tail = str(row["client_key"] or "").rsplit("-", 1)[-1]
        if tail.isdigit():
            highest = max(highest, int(tail))
    return f"point-{highest + 1}"


def _published_row(row) -> dict:
    return {
        "representation_id": int(row["representation_id"]),
        "nom": row["nom"],
        "referentiel_id": int(row["referentiel_id"]),
        "revision_id": int(row["revision_id"]),
        "numero": int(row["numero"]),
    }


def _label(value) -> str:
    return str(value or "").strip()[:80]


def _symbol(value) -> str:
    symbol = str(value or "cercle").strip().lower()
    if symbol not in _SYMBOLS:
        raise ImplantationError(422, "Symbole de point inconnu.")
    return symbol


def _color(value) -> str:
    color = str(value or "#003170").strip().lower()
    if len(color) != 7 or color[0] != "#" or any(char not in "0123456789abcdef" for char in color[1:]):
        raise ImplantationError(422, "Couleur de point invalide.")
    return color


def _state(value) -> str:
    state = str(value or "previsionnel").strip().lower()
    if state not in _STATES:
        raise ImplantationError(422, "État d'implantation inconnu.")
    return state


def _coordinate(value) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ImplantationError(422, "Coordonnée de point invalide.") from None
    if number != number or abs(number) > 1e12:
        raise ImplantationError(422, "Coordonnée de point invalide.")
    return number
